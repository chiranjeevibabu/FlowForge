from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any, Dict, Set

from fastapi import WebSocket


class ConnectionManager:
    """Workspace-scoped WebSocket manager for live workflow execution monitoring."""

    def __init__(self) -> None:
        self._connections: Dict[str, Set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, workspace_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[workspace_id].add(websocket)

    async def disconnect(self, workspace_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            conns = self._connections.get(workspace_id)
            if conns:
                conns.discard(websocket)
                if not conns:
                    del self._connections[workspace_id]

    async def broadcast_to_workspace(self, workspace_id: str, message: Dict[str, Any]) -> None:
        async with self._lock:
            targets = list(self._connections.get(workspace_id, set()))
        if not targets:
            return
        stale: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(message)
            except Exception:
                stale.append(ws)
        if stale:
            async with self._lock:
                conns = self._connections.get(workspace_id)
                if conns:
                    for ws in stale:
                        conns.discard(ws)
                    if not conns:
                        del self._connections[workspace_id]


ws_manager = ConnectionManager()
