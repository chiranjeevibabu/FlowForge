from __future__ import annotations

import hashlib
import hmac
import time
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketDisconnect

from app.api.webhooks import MAX_WEBHOOK_BODY_BYTES
from app.models.execution import WorkflowExecution
from app.models.user import User
from app.models.workflow import Workflow
from app.models.workspace import WorkspaceMember
from app.services.scheduler import WorkflowScheduler
from app.websocket.tickets import ws_ticket_store
from app.workflow_engine.security_http import MAX_HTTP_RESPONSE_BYTES, ResponseTooLargeError, safe_http_request
from tests.conftest import auth_headers, register_user


def _make_session_factory(db_session: Session):
    class _CtxSession:
        def __getattr__(self, name):
            return getattr(db_session, name)

        def close(self):
            pass

    return lambda: _CtxSession()


def test_ws_ticket_security_lifecycle(client: TestClient, db_session: Session) -> None:
    ws_ticket_store.clear()
    user = register_user(client, email="ws-user@flowforge.dev")
    hdr = auth_headers(user["access_token"])

    # Unauthenticated ticket request rejected
    assert client.post("/api/ws/ticket").status_code == 401

    with patch("app.api.ws.SessionLocal", side_effect=_make_session_factory(db_session)):
        # 1. Raw JWT in query string is no longer accepted
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(f"/api/ws/executions?token={user['access_token']}"):
                pass

        # 2. Missing ticket rejected
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/api/ws/executions"):
                pass

        # 3. Invalid ticket rejected
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/api/ws/executions?ticket=invalid-ticket-value-123456"):
                pass

        # 4. Valid ticket connects, receives connected + heartbeat pong
        issued = client.post("/api/ws/ticket", headers=hdr)
        assert issued.status_code == 200
        ticket = issued.json()["ticket"]
        assert issued.json()["expires_in"] == 30

        with client.websocket_connect(f"/api/ws/executions?ticket={ticket}") as ws:
            msg = ws.receive_json()
            assert msg["event"] == "connected"
            assert msg["workspace_id"] == user["workspace"]["id"]
            ws.send_text("ping")
            assert ws.receive_json()["event"] == "pong"

        # 5. Reusing consumed ticket is rejected
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(f"/api/ws/executions?ticket={ticket}"):
                pass

        # 6. Expired ticket is rejected
        expired_ticket, _ = ws_ticket_store.issue(user["user"]["id"], user["workspace"]["id"], ttl_seconds=-1.0)
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(f"/api/ws/executions?ticket={expired_ticket}"):
                pass

        # 7. Inactive/revoked user is rejected even with valid ticket
        revoked_ticket, _ = ws_ticket_store.issue(user["user"]["id"], user["workspace"]["id"])
        db_user = db_session.query(User).filter(User.id == user["user"]["id"]).first()
        assert db_user is not None
        db_user.is_active = False
        db_session.commit()
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(f"/api/ws/executions?ticket={revoked_ticket}"):
                pass
        db_user.is_active = True
        db_session.commit()

        # 8. Removed workspace membership is rejected even with valid ticket
        unauth_ws_ticket, _ = ws_ticket_store.issue(user["user"]["id"], user["workspace"]["id"])
        db_session.query(WorkspaceMember).filter(WorkspaceMember.user_id == user["user"]["id"]).delete()
        db_session.commit()
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(f"/api/ws/executions?ticket={unauth_ws_ticket}"):
                pass


def test_password_change_and_logout_revoke_refresh_tokens(client: TestClient) -> None:
    user = register_user(client, email="revocation@flowforge.dev")
    hdr = auth_headers(user["access_token"])
    old_refresh = user["refresh_token"]

    changed = client.post(
        "/api/auth/change-password",
        headers=hdr,
        json={"current_password": "StrongPass123!", "new_password": "NewStrongPassword456!"},
    )
    assert changed.status_code == 200

    # Old refresh token revoked after password change
    assert client.post("/api/auth/refresh", json={"refresh_token": old_refresh}).status_code == 401

    # Login with new password succeeds, then logout revokes the new refresh token
    login = client.post(
        "/api/auth/login",
        json={"email": "revocation@flowforge.dev", "password": "NewStrongPassword456!"},
    )
    assert login.status_code == 200
    new_refresh = login.json()["refresh_token"]
    assert client.post("/api/auth/logout", json={"refresh_token": new_refresh}).status_code == 204
    assert client.post("/api/auth/refresh", json={"refresh_token": new_refresh}).status_code == 401


def test_webhook_size_limit_and_hmac_replay_protection(client: TestClient) -> None:
    user = register_user(client, email="webhook-sec@flowforge.dev")
    hdr = auth_headers(user["access_token"])

    wh_def = {
        "nodes": [
            {"id": "w1", "type": "flowNode", "data": {"nodeType": "webhook_trigger", "label": "WH", "config": {}}},
            {"id": "w2", "type": "flowNode", "data": {"nodeType": "notification", "label": "Note", "config": {"title": "OK", "message": "{{input.msg}}", "severity": "info"}}},
        ],
        "edges": [{"id": "e1", "source": "w1", "target": "w2", "sourceHandle": "default"}],
    }
    wf = client.post("/api/workflows", headers=hdr, json={"name": "Secure WH", "definition": wh_def}).json()
    wh_path = wf["webhook_path"]
    client.put(f"/api/workflows/{wf['id']}", headers=hdr, json={"webhook_secret": "replay-secret"})
    client.post(f"/api/workflows/{wf['id']}/activate", headers=hdr)

    # Oversized body rejected (413)
    huge = b"a" * (MAX_WEBHOOK_BODY_BYTES + 10)
    assert client.post(f"/api/webhooks/{wh_path}", content=huge).status_code == 413

    # Stale timestamp rejected (401)
    raw = b'{"msg":"replay-attempt"}'
    stale_ts = str(int(time.time()) - 900)
    stale_sig = hmac.new(b"replay-secret", f"{stale_ts}.".encode() + raw, hashlib.sha256).hexdigest()
    resp_stale = client.post(
        f"/api/webhooks/{wh_path}",
        content=raw,
        headers={
            "Content-Type": "application/json",
            "X-FlowForge-Timestamp": stale_ts,
            "X-FlowForge-Signature": f"sha256={stale_sig}",
        },
    )
    assert resp_stale.status_code == 401

    # Fresh timestamped HMAC succeeds (200)
    fresh_ts = str(int(time.time()))
    fresh_sig = hmac.new(b"replay-secret", f"{fresh_ts}.".encode() + raw, hashlib.sha256).hexdigest()
    resp_ok = client.post(
        f"/api/webhooks/{wh_path}",
        content=raw,
        headers={
            "Content-Type": "application/json",
            "X-FlowForge-Timestamp": fresh_ts,
            "X-FlowForge-Signature": f"sha256={fresh_sig}",
        },
    )
    assert resp_ok.status_code == 200
    assert resp_ok.json()["status"] == "completed"


@pytest.mark.asyncio
async def test_http_response_size_cap() -> None:
    oversized = b"x" * (MAX_HTTP_RESPONSE_BYTES + 100)
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, content=oversized, headers={"content-length": str(len(oversized))})
    )
    with patch("app.workflow_engine.security_http.validate_outbound_url", side_effect=lambda u: u):
        async with httpx.AsyncClient(transport=transport) as mock_client:
            with pytest.raises(ResponseTooLargeError):
                await safe_http_request(
                    method="GET",
                    url="https://example.com/huge",
                    headers={},
                    client=mock_client,
                )


def test_email_node_mocked_smtp_and_missing_config(client: TestClient) -> None:
    user = register_user(client, email="email-test@flowforge.dev")
    hdr = auth_headers(user["access_token"])

    # 1. Missing SMTP config fails cleanly with actionable message (never fakes sending)
    wf_def = {
        "nodes": [
            {"id": "t", "type": "flowNode", "data": {"nodeType": "manual_trigger", "label": "Start", "config": {}}},
            {
                "id": "m",
                "type": "flowNode",
                "data": {
                    "nodeType": "email",
                    "label": "Send Email",
                    "config": {"to": "alerts@example.com", "subject": "Hello", "body": "World"},
                },
            },
        ],
        "edges": [{"id": "e1", "source": "t", "target": "m", "sourceHandle": "default"}],
    }
    wf = client.post("/api/workflows", headers=hdr, json={"name": "Email Flow", "definition": wf_def}).json()
    res_fail = client.post(f"/api/workflows/{wf['id']}/execute", headers=hdr, json={"input_data": {}}).json()
    assert res_fail["status"] == "failed"
    assert "SMTP is not configured" in (res_fail["error_message"] or "")

    # 2. With SMTP credential + mocked smtplib.SMTP, verifies real send path
    cred = client.post(
        "/api/credentials",
        headers=hdr,
        json={
            "name": "Test SMTP",
            "credential_type": "smtp",
            "data": {
                "host": "smtp.example.com",
                "port": 587,
                "username": "bot@example.com",
                "password": "smtp-secret-password",
                "from_email": "bot@example.com",
                "use_tls": True,
            },
        },
    ).json()

    wf_def["nodes"][1]["data"]["config"]["credential_id"] = cred["id"]
    client.put(f"/api/workflows/{wf['id']}", headers=hdr, json={"definition": wf_def})

    fake_server = MagicMock()
    fake_smtp_cm = MagicMock()
    fake_smtp_cm.__enter__.return_value = fake_server
    fake_smtp_cm.__exit__.return_value = False

    with patch("app.workflow_engine.executors.smtplib.SMTP", return_value=fake_smtp_cm):
        res_ok = client.post(f"/api/workflows/{wf['id']}/execute", headers=hdr, json={"input_data": {}}).json()

    assert res_ok["status"] == "completed"
    assert "smtp-secret-password" not in str(res_ok)
    fake_server.starttls.assert_called_once()
    fake_server.login.assert_called_once_with("bot@example.com", "smtp-secret-password")
    fake_server.send_message.assert_called_once()


@pytest.mark.asyncio
async def test_scheduler_triggers_due_workflow_and_prevents_duplicates(
    client: TestClient,
    db_session: Session,
) -> None:
    user = register_user(client, email="sched@flowforge.dev")
    hdr = auth_headers(user["access_token"])

    sched_def = {
        "nodes": [
            {
                "id": "s1",
                "type": "flowNode",
                "data": {"nodeType": "scheduled_trigger", "label": "Every Min", "config": {"cron": "* * * * *", "payload": {"src": "cron"}}},
            },
            {
                "id": "n1",
                "type": "flowNode",
                "data": {"nodeType": "notification", "label": "Ping", "config": {"title": "Cron Run", "message": "{{input.src}}", "severity": "info"}},
            },
        ],
        "edges": [{"id": "e1", "source": "s1", "target": "n1", "sourceHandle": "default"}],
    }
    wf = client.post("/api/workflows", headers=hdr, json={"name": "Cron Flow", "definition": sched_def}).json()
    wf_id = wf["id"]
    client.post(f"/api/workflows/{wf_id}/activate", headers=hdr)

    # Set last_scheduled_run_at 2 minutes in the past so cron "* * * * *" is due
    db_wf = db_session.query(Workflow).filter(Workflow.id == wf_id).first()
    assert db_wf is not None
    db_wf.last_scheduled_run_at = datetime.now(timezone.utc) - timedelta(minutes=2)
    db_session.commit()

    sched = WorkflowScheduler()
    mock_run = AsyncMock()
    with (
        patch("app.services.scheduler.SessionLocal", side_effect=_make_session_factory(db_session)),
        patch("app.services.scheduler.run_workflow_execution", mock_run),
    ):
        await sched._check_due_workflows()
        # Immediate second poll must NOT create duplicate execution
        await sched._check_due_workflows()

    execs = db_session.query(WorkflowExecution).filter(WorkflowExecution.workflow_id == wf_id).all()
    assert len(execs) == 1
    assert execs[0].trigger_type == "schedule"
    assert mock_run.call_count == 1
