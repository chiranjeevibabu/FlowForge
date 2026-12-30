from __future__ import annotations

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel

from app.api.deps import AuthContext, get_auth_context
from app.core.database import SessionLocal
from app.models.user import User
from app.models.workspace import WorkspaceMember
from app.websocket.manager import ws_manager
from app.websocket.tickets import ws_ticket_store

router = APIRouter(tags=["WebSockets"])


class WebSocketTicketResponse(BaseModel):
    ticket: str
    expires_in: int


@router.post("/ws/ticket", response_model=WebSocketTicketResponse)
def issue_websocket_ticket(ctx: AuthContext = Depends(get_auth_context)) -> WebSocketTicketResponse:
    """Issue a short-lived, single-use opaque ticket for authenticating /api/ws/executions.

    Prevents long-lived JWT access tokens from appearing in WebSocket query strings or access logs.
    """
    ticket, expires_in = ws_ticket_store.issue(
        user_id=ctx.user.id,
        workspace_id=ctx.workspace.id,
    )
    return WebSocketTicketResponse(ticket=ticket, expires_in=expires_in)


@router.websocket("/ws/executions")
async def executions_websocket(
    websocket: WebSocket,
    ticket: str = Query(default=""),
) -> None:
    if not ticket:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Missing authentication ticket")
        return

    record = ws_ticket_store.consume(ticket)
    if record is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid or expired ticket")
        return

    db = SessionLocal()
    try:
        user = (
            db.query(User)
            .filter(User.id == record.user_id, User.is_active.is_(True))
            .first()
        )
        if not user:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="User inactive or revoked")
            return

        member = (
            db.query(WorkspaceMember)
            .filter(
                WorkspaceMember.user_id == record.user_id,
                WorkspaceMember.workspace_id == record.workspace_id,
            )
            .first()
        )
        if not member:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Workspace access revoked")
            return
    finally:
        db.close()

    workspace_id = record.workspace_id
    await ws_manager.connect(workspace_id, websocket)
    try:
        await websocket.send_json({"event": "connected", "workspace_id": workspace_id})
        while True:
            msg = await websocket.receive_text()
            if msg.strip().lower() == "ping":
                await websocket.send_json({"event": "pong"})
    except WebSocketDisconnect:
        await ws_manager.disconnect(workspace_id, websocket)
    except Exception:
        await ws_manager.disconnect(workspace_id, websocket)
