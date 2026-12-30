from __future__ import annotations

from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from tests.conftest import auth_headers, register_user


def test_switch_routing_and_merge_and_delay(client: TestClient) -> None:
    user = register_user(client)
    hdr = auth_headers(user["access_token"])

    definition = {
        "nodes": [
            {"id": "t", "type": "flowNode", "data": {"nodeType": "manual_trigger", "label": "Start", "config": {}}},
            {
                "id": "sw",
                "type": "flowNode",
                "data": {
                    "nodeType": "switch",
                    "label": "Event Switch",
                    "config": {
                        "field": "{{input.event}}",
                        "cases": [
                            {"handle": "case_0", "label": "Created", "operator": "equals", "value": "created"},
                            {"handle": "case_1", "label": "Failed", "operator": "equals", "value": "failed"},
                        ],
                    },
                },
            },
            {
                "id": "v_ok",
                "type": "flowNode",
                "data": {"nodeType": "set_variable", "label": "Set OK", "config": {"variables": [{"key": "tag", "value": "created_branch"}]}},
            },
            {
                "id": "v_fail",
                "type": "flowNode",
                "data": {"nodeType": "set_variable", "label": "Set Fail", "config": {"variables": [{"key": "tag", "value": "failed_branch"}]}},
            },
            {
                "id": "v_def",
                "type": "flowNode",
                "data": {"nodeType": "set_variable", "label": "Set Default", "config": {"variables": [{"key": "tag", "value": "default_branch"}]}},
            },
            {
                "id": "d",
                "type": "flowNode",
                "data": {"nodeType": "delay", "label": "Brief Wait", "config": {"seconds": 0.05}},
            },
            {
                "id": "m",
                "type": "flowNode",
                "data": {"nodeType": "merge", "label": "Merge", "config": {"mode": "first_available"}},
            },
        ],
        "edges": [
            {"id": "e1", "source": "t", "target": "sw", "sourceHandle": "default"},
            {"id": "e2", "source": "sw", "target": "v_ok", "sourceHandle": "case_0"},
            {"id": "e3", "source": "sw", "target": "v_fail", "sourceHandle": "case_1"},
            {"id": "e4", "source": "sw", "target": "v_def", "sourceHandle": "default"},
            {"id": "e5", "source": "v_fail", "target": "d", "sourceHandle": "default"},
            {"id": "e6", "source": "v_ok", "target": "m", "sourceHandle": "default"},
            {"id": "e7", "source": "d", "target": "m", "sourceHandle": "default"},
            {"id": "e8", "source": "v_def", "target": "m", "sourceHandle": "default"},
        ],
    }

    wf = client.post("/api/workflows", headers=hdr, json={"name": "Switch Test", "definition": definition}).json()
    ex = client.post(f"/api/workflows/{wf['id']}/execute", headers=hdr, json={"input_data": {"event": "failed"}}).json()
    assert ex["status"] == "completed"
    statuses = {nr["node_id"]: nr["status"] for nr in ex["node_results"]}
    assert statuses["v_fail"] == "completed"
    assert statuses["d"] == "completed"
    assert statuses["m"] == "completed"
    assert statuses["v_ok"] == "skipped"
    assert statuses["v_def"] == "skipped"


def test_http_request_credential_injection_and_retry(client: TestClient) -> None:
    user = register_user(client)
    hdr = auth_headers(user["access_token"])

    secret_token = "ff_live_token_should_never_leak_5555"
    cred = client.post(
        "/api/credentials",
        headers=hdr,
        json={
            "name": "External API",
            "credential_type": "bearer_token",
            "data": {"token": secret_token},
        },
    ).json()

    definition = {
        "nodes": [
            {"id": "t", "type": "flowNode", "data": {"nodeType": "manual_trigger", "label": "Start", "config": {}}},
            {
                "id": "h",
                "type": "flowNode",
                "data": {
                    "nodeType": "http_request",
                    "label": "Call API",
                    "config": {
                        "method": "GET",
                        "url": "https://api.example.com/status",
                        "credential_id": cred["id"],
                    },
                },
            },
        ],
        "edges": [{"id": "e1", "source": "t", "target": "h", "sourceHandle": "default"}],
    }
    wf = client.post("/api/workflows", headers=hdr, json={"name": "HTTP Cred Flow", "definition": definition}).json()

    captured_headers: dict[str, str] = {}

    async def _fake_safe_http_request(**kwargs):
        captured_headers.update(kwargs.get("headers") or {})
        return httpx.Response(
            status_code=200,
            headers={"content-type": "application/json", "authorization": f"Bearer {secret_token}"},
            json={"ok": True, "echo": f"token={secret_token}"},
            request=httpx.Request("GET", kwargs["url"]),
        )

    with patch("app.workflow_engine.executors.safe_http_request", side_effect=_fake_safe_http_request):
        res = client.post(f"/api/workflows/{wf['id']}/execute", headers=hdr, json={"input_data": {}})

    assert res.status_code == 201
    detail = res.json()
    assert detail["status"] == "completed"
    # Secret WAS injected on backend outbound request
    assert captured_headers.get("Authorization") == f"Bearer {secret_token}"
    # Secret MUST NOT appear in execution response or logs
    assert secret_token not in str(detail)

    # Now test failure + retry endpoint
    async def _failing_http(**kwargs):
        return httpx.Response(
            status_code=503,
            headers={"content-type": "text/plain"},
            text="upstream unavailable",
            request=httpx.Request("GET", kwargs["url"]),
        )

    with patch("app.workflow_engine.executors.safe_http_request", side_effect=_failing_http):
        failed = client.post(f"/api/workflows/{wf['id']}/execute", headers=hdr, json={"input_data": {}}).json()
    assert failed["status"] == "failed"

    with patch("app.workflow_engine.executors.safe_http_request", side_effect=_fake_safe_http_request):
        retried = client.post(f"/api/executions/{failed['id']}/retry", headers=hdr)
    assert retried.status_code == 201
    retry_body = retried.json()
    assert retry_body["status"] == "completed"
    assert retry_body["retry_of_id"] == failed["id"]
    assert retry_body["trigger_type"] == "retry"


def test_profile_and_workspace_settings_update(client: TestClient) -> None:
    user = register_user(client)
    hdr = auth_headers(user["access_token"])

    prof = client.put(
        "/api/auth/me",
        headers=hdr,
        json={"full_name": "Alice Senior", "theme_preference": "light", "compact_sidebar": True},
    )
    assert prof.status_code == 200
    assert prof.json()["full_name"] == "Alice Senior"
    assert prof.json()["theme_preference"] == "light"

    ws = client.put(
        "/api/auth/workspace",
        headers=hdr,
        json={"name": "FlowForge Prod", "timezone": "Asia/Kolkata", "default_timeout_seconds": 90},
    )
    assert ws.status_code == 200
    assert ws.json()["name"] == "FlowForge Prod"
    assert ws.json()["default_timeout_seconds"] == 90
