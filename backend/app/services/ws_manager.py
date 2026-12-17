"""WebSocket connection manager for authorized multi-service live telemetry streaming."""

import asyncio
import logging
from typing import Any
import uuid

from fastapi import WebSocket

logger = logging.getLogger("cloudsentry.ws")


class TelemetryConnectionManager:
    """Manages active WebSocket subscribers and broadcasts authorized telemetry updates."""

    def __init__(self) -> None:
        self._connections: dict[WebSocket, tuple[uuid.UUID | None, str]] = {}
        self._lock = asyncio.Lock()

    async def connect(
        self,
        websocket: WebSocket,
        user_id: uuid.UUID | None = None,
        role: str = "viewer",
    ) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[websocket] = (user_id, role)

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections.pop(websocket, None)

    async def broadcast(
        self,
        message: dict[str, Any],
        owner_id: uuid.UUID | None = None,
    ) -> None:
        async with self._lock:
            targets = list(self._connections.items())
        stale: list[WebSocket] = []
        for ws, (sub_user_id, sub_role) in targets:
            if owner_id is not None and sub_role != "admin" and sub_user_id != owner_id:
                continue
            try:
                await ws.send_json(message)
            except Exception:
                stale.append(ws)
        if stale:
            async with self._lock:
                for ws in stale:
                    self._connections.pop(ws, None)


ws_manager = TelemetryConnectionManager()
