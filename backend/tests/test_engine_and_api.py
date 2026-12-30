from __future__ import annotations

import hashlib
import hmac

import pytest
from fastapi.testclient import TestClient

from app.core.encryption import decrypt_secret_payload
from app.core.redaction import redact_data, redact_text
from app.workflow_engine.security_http import SSRFBlockedError, validate_outbound_url
from app.workflow_engine.validator import validate_workflow_definition
from tests.conftest import auth_headers, register_user


def test_validator_catches_errors_and_cycles() -> None:
    # Empty
    assert not validate_workflow_definition({"nodes": [], "edges": []}).valid

    # Cycle
    cyclic = {
        "nodes": [
            {"id": "t", "type": "flowNode", "data": {"nodeType": "manual_trigger", "label": "Start", "config": {}}},
            {"id": "a", "type": "flowNode", "data": {"nodeType": "set_variable", "label": "A", "config": {"variables": []}}},
            {"id": "b", "type": "flowNode", "data": {"nodeType": "set_variable", "label": "B", "config": {"variables": []}}},
        ],
        "edges": [
            {"id": "e1", "source": "t", "target": "a"},
            {"id": "e2", "source": "a", "target": "b"},
            {"id": "e3", "source": "b", "target": "a"},
        ],
    }
    res = validate_workflow_definition(cyclic)
    assert not res.valid
    assert any(i.code == "CYCLE_DETECTED" for i in res.issues)

    # Missing trigger
    no_trigger = {
        "nodes": [
            {"id": "a", "type": "flowNode", "data": {"nodeType": "notification", "label": "Notify", "config": {"title": "Hi", "message": "Test"}}},
        ],
        "edges": [],
    }
    res2 = validate_workflow_definition(no_trigger)
    assert not res2.valid
    assert any(i.code == "MISSING_TRIGGER" for i in res2.issues)

    # Invalid cron
    bad_cron = {
        "nodes": [
            {"id": "t", "type": "flowNode", "data": {"nodeType": "scheduled_trigger", "label": "Cron", "config": {"cron": "not a cron"}}},
        ],
        "edges": [],
    }
    res3 = validate_workflow_definition(bad_cron)
    assert not res3.valid
    assert any(i.code == "INVALID_CRON" for i in res3.issues)


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:8000/api/health",
        "http://127.0.0.1/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/internal",
        "http://192.168.1.1/router",
        "http://metadata.google.internal/computeMetadata/v1/",
        "file:///etc/passwd",
        "ftp://example.com/file",
    ],
)
def test_ssrf_protection_blocks_internal_urls(url: str) -> None:
    with pytest.raises(SSRFBlockedError):
        validate_outbound_url(url, allow_private_override=False)


def test_secret_redaction() -> None:
    secret = "sk_live_superSecretToken1234"
    text = f"Request failed with Authorization: Bearer {secret}"
    redacted = redact_text(text, [secret])
    assert secret not in redacted
    assert "[REDACTED]" in redacted

    payload = {"user": "alice", "api_key": secret, "nested": {"password": "pw", "ok": True}}
    clean = redact_data(payload, [secret])
    assert clean["api_key"] == "[REDACTED]"
    assert clean["nested"]["password"] == "[REDACTED]"
    assert clean["user"] == "alice"
    assert clean["nested"]["ok"] is True


def test_credential_encryption_and_no_leak(client: TestClient) -> None:
    user = register_user(client)
    hdr = auth_headers(user["access_token"])

    created = client.post(
        "/api/credentials",
        headers=hdr,
        json={
            "name": "Production API Token",
            "credential_type": "bearer_token",
            "description": "External API access",
            "data": {"token": "my_ultra_secret_bearer_token_9876"},
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert "encrypted_payload" not in body
    assert "my_ultra_secret_bearer_token_9876" not in str(body)
    assert "9876" in body["masked_preview"]

    listed = client.get("/api/credentials", headers=hdr).json()
    assert len(listed) == 1
    assert "my_ultra_secret_bearer_token_9876" not in str(listed)


def test_workflow_crud_branching_execution_and_dashboard(client: TestClient) -> None:
    user = register_user(client)
    hdr = auth_headers(user["access_token"])

    # Create conditional workflow with transform + variables + notifications + merge
    definition = {
        "nodes": [
            {
                "id": "n_trigger",
                "type": "flowNode",
                "position": {"x": 0, "y": 100},
                "data": {"nodeType": "manual_trigger", "label": "Start", "config": {}},
            },
            {
                "id": "n_transform",
                "type": "flowNode",
                "position": {"x": 250, "y": 100},
                "data": {
                    "nodeType": "transform_data",
                    "label": "Normalize",
                    "config": {
                        "source_field": "input",
                        "output_key": "clean",
                        "operations": [{"op": "uppercase", "field": "customer"}],
                    },
                },
            },
            {
                "id": "n_if",
                "type": "flowNode",
                "position": {"x": 500, "y": 100},
                "data": {
                    "nodeType": "if_else",
                    "label": "High Value?",
                    "config": {"left": "{{input.amount}}", "operator": "gte", "right": "500"},
                },
            },
            {
                "id": "n_high",
                "type": "flowNode",
                "position": {"x": 750, "y": 0},
                "data": {
                    "nodeType": "notification",
                    "label": "High Alert",
                    "config": {
                        "title": "VIP Order",
                        "message": "Order for {{nodes.n_transform.clean.customer}} (${{input.amount}})",
                        "severity": "warning",
                    },
                },
            },
            {
                "id": "n_low",
                "type": "flowNode",
                "position": {"x": 750, "y": 200},
                "data": {
                    "nodeType": "notification",
                    "label": "Standard Alert",
                    "config": {"title": "Normal Order", "message": "Standard", "severity": "info"},
                },
            },
        ],
        "edges": [
            {"id": "e1", "source": "n_trigger", "target": "n_transform", "sourceHandle": "default"},
            {"id": "e2", "source": "n_transform", "target": "n_if", "sourceHandle": "default"},
            {"id": "e3", "source": "n_if", "target": "n_high", "sourceHandle": "true"},
            {"id": "e4", "source": "n_if", "target": "n_low", "sourceHandle": "false"},
        ],
    }

    wf = client.post(
        "/api/workflows",
        headers=hdr,
        json={"name": "Order Router", "description": "Routes by amount", "tags": ["orders"], "definition": definition},
    )
    assert wf.status_code == 201
    wf_id = wf.json()["id"]

    # Activate
    act = client.post(f"/api/workflows/{wf_id}/activate", headers=hdr)
    assert act.status_code == 200
    assert act.json()["is_active"] is True

    # Execute high-value path
    ex = client.post(
        f"/api/workflows/{wf_id}/execute",
        headers=hdr,
        json={"input_data": {"customer": "acme", "amount": 950}},
    )
    assert ex.status_code == 201
    detail = ex.json()
    assert detail["status"] == "completed"
    statuses = {nr["node_id"]: nr["status"] for nr in detail["node_results"]}
    assert statuses["n_high"] == "completed"
    assert statuses["n_low"] == "skipped"
    high_out = next(nr["output_data"] for nr in detail["node_results"] if nr["node_id"] == "n_high")
    assert "ACME" in high_out["message"]
    assert "950" in high_out["message"]

    # Notifications persisted
    notifs = client.get("/api/notifications", headers=hdr).json()
    assert len(notifs) == 1
    assert notifs[0]["title"] == "VIP Order"

    # Duplicate workflow
    dup = client.post(f"/api/workflows/{wf_id}/duplicate", headers=hdr)
    assert dup.status_code == 201
    assert "(Copy)" in dup.json()["name"]

    # Dashboard reflects REAL counts
    stats = client.get("/api/dashboard/stats", headers=hdr).json()
    assert stats["total_workflows"] == 2
    assert stats["active_workflows"] == 1
    assert stats["total_executions"] == 1
    assert stats["successful_executions"] == 1
    assert stats["failed_executions"] == 0
    assert stats["unread_notifications"] == 1

    # Logs endpoint
    logs = client.get(f"/api/executions/{detail['id']}/logs", headers=hdr).json()
    assert len(logs) >= 4


def test_templates_and_webhook_hmac(client: TestClient) -> None:
    user = register_user(client)
    hdr = auth_headers(user["access_token"])

    tpls = client.get("/api/templates", headers=hdr).json()
    assert len(tpls) >= 4

    # Use Conditional Notification template (runs purely locally without external internet)
    used = client.post("/api/templates/tpl-conditional-alert/use", headers=hdr)
    assert used.status_code == 201
    wf_id = used.json()["id"]
    run_res = client.post(f"/api/workflows/{wf_id}/execute", headers=hdr, json={"input_data": {"order_id": "X1", "customer": "Beta", "amount": 100}})
    assert run_res.status_code == 201
    assert run_res.json()["status"] == "completed"

    # Create HMAC-protected webhook workflow
    wh_def = {
        "nodes": [
            {"id": "w1", "type": "flowNode", "data": {"nodeType": "webhook_trigger", "label": "WH", "config": {}}},
            {"id": "w2", "type": "flowNode", "data": {"nodeType": "notification", "label": "Note", "config": {"title": "WH Hit", "message": "{{input.msg}}", "severity": "info"}}},
        ],
        "edges": [{"id": "ew1", "source": "w1", "target": "w2", "sourceHandle": "default"}],
    }
    wh_wf = client.post("/api/workflows", headers=hdr, json={"name": "HMAC Webhook", "definition": wh_def}).json()
    wh_id = wh_wf["id"]
    wh_path = wh_wf["webhook_path"]
    assert wh_path

    # Inactive webhook returns 403
    assert client.post(f"/api/webhooks/{wh_path}", json={"msg": "hello"}).status_code == 403

    # Set webhook secret and activate
    client.put(f"/api/workflows/{wh_id}", headers=hdr, json={"webhook_secret": "my-hmac-secret"})
    client.post(f"/api/workflows/{wh_id}/activate", headers=hdr)

    # Missing signature rejected
    assert client.post(f"/api/webhooks/{wh_path}", json={"msg": "hello"}).status_code == 401

    # Valid signature succeeds
    raw = b'{"msg":"verified-payload"}'
    sig = hmac.new(b"my-hmac-secret", raw, hashlib.sha256).hexdigest()
    ok = client.post(
        f"/api/webhooks/{wh_path}",
        content=raw,
        headers={"Content-Type": "application/json", "X-FlowForge-Signature": f"sha256={sig}"},
    )
    assert ok.status_code == 200
    assert ok.json()["status"] == "completed"
