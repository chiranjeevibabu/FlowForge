from __future__ import annotations

import hashlib
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Dict, Optional

DEFAULT_TICKET_TTL_SECONDS = 30.0


@dataclass(frozen=True)
class TicketRecord:
    user_id: str
    workspace_id: str
    expires_at: float


class WebSocketTicketStore:
    """Thread-safe store for short-lived, single-use WebSocket authentication tickets.

    Stores only the SHA-256 hash of each ticket so plaintext values are never retained in memory
    beyond issuance and never written to logs.
    """

    def __init__(self, ttl_seconds: float = DEFAULT_TICKET_TTL_SECONDS) -> None:
        self._ttl_seconds = ttl_seconds
        self._tickets: Dict[str, TicketRecord] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _hash(raw_ticket: str) -> str:
        return hashlib.sha256(raw_ticket.encode("utf-8")).hexdigest()

    def _purge_expired(self, now: float) -> None:
        expired_keys = [k for k, rec in self._tickets.items() if rec.expires_at <= now]
        for k in expired_keys:
            del self._tickets[k]

    def issue(self, user_id: str, workspace_id: str, ttl_seconds: Optional[float] = None) -> tuple[str, int]:
        ttl = ttl_seconds if ttl_seconds is not None else self._ttl_seconds
        now = time.monotonic()
        raw_ticket = secrets.token_urlsafe(32)
        key = self._hash(raw_ticket)
        with self._lock:
            self._purge_expired(now)
            self._tickets[key] = TicketRecord(
                user_id=user_id,
                workspace_id=workspace_id,
                expires_at=now + ttl,
            )
        return raw_ticket, max(int(ttl), 1)

    def consume(self, raw_ticket: str) -> Optional[TicketRecord]:
        if not raw_ticket or len(raw_ticket) < 16:
            return None
        key = self._hash(raw_ticket)
        now = time.monotonic()
        with self._lock:
            self._purge_expired(now)
            record = self._tickets.pop(key, None)
        if record is None or record.expires_at <= now:
            return None
        return record

    def clear(self) -> None:
        with self._lock:
            self._tickets.clear()


ws_ticket_store = WebSocketTicketStore()
