"""Opt-in non-destructive PostgreSQL integration verification suite.

Loads DATABASE_URL from backend/.env, verifies live PostgreSQL connectivity,
schema completeness, /api/health, and runs full API/engine CRUD inside an outer
transaction using SAVEPOINTs so zero test rows are persisted and no tables are
ever dropped or reset.

Run from backend/:
    .venv\\Scripts\\python.exe tests\\verify_postgres_integration.py
"""
from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

# Ensure scheduler does not spawn background tasks during verification
os.environ["SCHEDULER_ENABLED"] = "false"

from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import engine, get_db
from app.main import app

EXPECTED_TABLES = sorted(
    [
        "users",
        "refresh_tokens",
        "workspaces",
        "workspace_members",
        "credentials",
        "workflows",
        "workflow_versions",
        "workflow_executions",
        "node_execution_results",
        "execution_logs",
        "notifications",
    ]
)


def main() -> int:
    settings = get_settings()
    assert settings.database_url.startswith("postgresql+psycopg://"), (
        "DATABASE_URL must use postgresql+psycopg:// for PostgreSQL verification."
    )

    passed: list[str] = []

    def check(name: str, fn) -> None:
        fn()
        passed.append(name)
        print(f"PASS: {name}")

    # 1. Verify raw connectivity & dialect
    def _test_connectivity():
        with engine.connect() as conn:
            row = conn.execute(text("SELECT 1, current_database(), current_user")).fetchone()
            assert row is not None and row[0] == 1
            assert row[1] == "flowforge"
            assert row[2] == "flowforge_app"
            assert engine.dialect.name == "postgresql"
            assert engine.dialect.driver == "psycopg"

    check("postgresql_select_1_and_identity", _test_connectivity)

    # 2. Verify all 11 application tables + alembic revision
    def _test_schema_and_alembic():
        insp = inspect(engine)
        tables = sorted(insp.get_table_names(schema="public"))
        missing = sorted(set(EXPECTED_TABLES) - set(tables))
        assert not missing, f"Missing tables: {missing}"
        assert "alembic_version" in tables
        with engine.connect() as conn:
            rev = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            assert rev == "0001_initial_schema", f"Unexpected revision: {rev}"

    check("postgresql_tables_and_alembic_head", _test_schema_and_alembic)

    # 3. Verify /api/health hits real PostgreSQL
    def _test_health():
        with TestClient(app) as client:
            resp = client.get("/api/health")
            assert resp.status_code == 200, resp.text
            data = resp.json()
            assert data["status"] == "ok", data
            assert data["database"] == "ok", data

    check("fastapi_health_endpoint_postgres", _test_health)

    # 4. Run full end-to-end workflow/auth/credential/execution flow in a rolled-back transaction
    connection = engine.connect()
    outer_tx = connection.begin()
    pg_session = Session(bind=connection, join_transaction_mode="create_savepoint", autoflush=False, expire_on_commit=False)

    def _override_get_db():
        try:
            yield pg_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    test_email = f"pg-verify-{uuid.uuid4().hex[:8]}@flowforge.dev"

    try:
        with TestClient(app) as client:
            tokens: dict = {}
            wf_id = ""
            secret_val = "pg_integration_secret_value_9988"

            def _test_auth_and_isolation():
                nonlocal tokens
                reg = client.post(
                    "/api/auth/register",
                    json={
                        "email": test_email,
                        "full_name": "PG Verifier",
                        "password": "StrongPGPassword123!",
                        "workspace_name": "PG Verify Workspace",
                    },
                )
                assert reg.status_code == 201, reg.text
                tokens = reg.json()
                hdr = {"Authorization": f"Bearer {tokens['access_token']}"}
                me = client.get("/api/auth/me", headers=hdr)
                assert me.status_code == 200, me.text
                assert me.json()["user"]["email"] == test_email

                # Token refresh rotation against real Postgres timestamp/unique constraints
                ref = client.post("/api/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
                assert ref.status_code == 200, ref.text
                tokens = ref.json()

            check("postgres_auth_register_me_refresh", _test_auth_and_isolation)

            hdr = {"Authorization": f"Bearer {tokens['access_token']}"}

            def _test_credentials():
                resp = client.post(
                    "/api/credentials",
                    headers=hdr,
                    json={
                        "name": "PG Secret Token",
                        "credential_type": "bearer_token",
                        "data": {"token": secret_val},
                    },
                )
                assert resp.status_code == 201, resp.text
                body = resp.json()
                assert secret_val not in str(body)
                assert "encrypted_payload" not in body
                assert "9988" in body["masked_preview"]

            check("postgres_credential_encryption_and_masking", _test_credentials)

            def _test_workflow_branching_execution():
                nonlocal wf_id
                tpl_resp = client.post("/api/templates/tpl-conditional-alert/use", headers=hdr)
                assert tpl_resp.status_code == 201, tpl_resp.text
                wf = tpl_resp.json()
                wf_id = wf["id"]

                act = client.post(f"/api/workflows/{wf_id}/activate", headers=hdr)
                assert act.status_code == 200, act.text
                assert act.json()["is_active"] is True

                ex = client.post(
                    f"/api/workflows/{wf_id}/execute",
                    headers=hdr,
                    json={"input_data": {"order_id": "PG-100", "customer": "Acme", "amount": 1200}},
                )
                assert ex.status_code == 201, ex.text
                detail = ex.json()
                assert detail["status"] == "completed", detail
                statuses = {nr["node_id"]: nr["status"] for nr in detail["node_results"]}
                assert statuses["node_high"] == "completed"
                assert statuses["node_standard"] == "skipped"
                assert statuses["node_merge"] == "completed"
                assert len(detail["logs"]) >= 4

                notifs = client.get("/api/notifications", headers=hdr)
                assert notifs.status_code == 200
                assert len(notifs.json()) == 1

                stats = client.get("/api/dashboard/stats", headers=hdr)
                assert stats.status_code == 200
                s = stats.json()
                assert s["total_workflows"] == 1
                assert s["active_workflows"] == 1
                assert s["total_executions"] == 1
                assert s["successful_executions"] == 1
                assert s["unread_notifications"] == 1

            check("postgres_workflow_execute_branch_notify_dashboard", _test_workflow_branching_execution)
    finally:
        app.dependency_overrides.clear()
        pg_session.close()
        outer_tx.rollback()
        connection.close()

    # 5. Confirm rollback left zero test user rows in PostgreSQL
    def _test_clean_rollback():
        with engine.connect() as conn:
            cnt = conn.execute(
                text("SELECT COUNT(*) FROM users WHERE email = :email"),
                {"email": test_email},
            ).scalar()
            assert cnt == 0, f"Rollback failed; found {cnt} leftover user rows!"

    check("postgres_rollback_clean_no_test_data_left", _test_clean_rollback)

    print(f"\nPostgreSQL Integration Summary: {len(passed)} passed, 0 failed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
