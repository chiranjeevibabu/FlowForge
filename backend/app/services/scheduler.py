from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from croniter import croniter

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.execution import WorkflowExecution
from app.models.workflow import Workflow
from app.workflow_engine.engine import run_workflow_execution

logger = logging.getLogger(__name__)


class WorkflowScheduler:
    """Background cron scheduler for active workflows with Scheduled Trigger nodes."""

    def __init__(self) -> None:
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()

    def start(self) -> None:
        settings = get_settings()
        if not settings.scheduler_enabled:
            logger.info("FlowForge scheduler disabled by configuration.")
            return
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(self._loop(settings.scheduler_poll_seconds))
            logger.info("FlowForge scheduler started (poll every %ss).", settings.scheduler_poll_seconds)

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("FlowForge scheduler stopped.")

    async def _loop(self, poll_seconds: int) -> None:
        while not self._stop_event.is_set():
            try:
                await self._check_due_workflows()
            except Exception as exc:
                logger.exception("Scheduler iteration error: %s", exc)
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=max(poll_seconds, 5))
            except asyncio.TimeoutError:
                continue

    async def _check_due_workflows(self) -> None:
        now = datetime.now(timezone.utc)
        db = SessionLocal()
        due_execution_ids: list[str] = []
        try:
            workflows = (
                db.query(Workflow)
                .filter(
                    Workflow.is_active.is_(True),
                    Workflow.schedule_enabled.is_(True),
                    Workflow.schedule_cron.isnot(None),
                )
                .all()
            )
            for wf in workflows:
                cron_expr = (wf.schedule_cron or "").strip()
                if not cron_expr or not croniter.is_valid(cron_expr):
                    continue
                base_time = wf.last_scheduled_run_at or wf.updated_at or wf.created_at
                if base_time.tzinfo is None:
                    base_time = base_time.replace(tzinfo=timezone.utc)
                itr = croniter(cron_expr, base_time)
                next_run = itr.get_next(datetime)
                if next_run.tzinfo is None:
                    next_run = next_run.replace(tzinfo=timezone.utc)
                if next_run <= now:
                    payload = {}
                    for node in (wf.definition or {}).get("nodes", []):
                        ntype = (node.get("data") or {}).get("nodeType")
                        if ntype == "scheduled_trigger":
                            raw = (node.get("data") or {}).get("config", {}).get("payload")
                            if isinstance(raw, dict):
                                payload = raw
                            break
                    exec_rec = WorkflowExecution(
                        workflow_id=wf.id,
                        workspace_id=wf.workspace_id,
                        workflow_name_snapshot=wf.name,
                        trigger_type="schedule",
                        status="pending",
                        input_data=payload,
                    )
                    db.add(exec_rec)
                    wf.last_scheduled_run_at = now
                    db.flush()
                    due_execution_ids.append(exec_rec.id)
            if due_execution_ids:
                db.commit()
        finally:
            db.close()

        for eid in due_execution_ids:
            asyncio.create_task(run_workflow_execution(eid))


scheduler = WorkflowScheduler()
