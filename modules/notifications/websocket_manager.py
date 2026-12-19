import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import threading
from typing import Any, Dict, List, Optional
from fastapi import WebSocket

WS_POLICY_VIOLATION_CODE = 1008


def parse_auth_frame(raw: Any) -> Optional[str]:
    """Returns the JWT from an auth frame `{"type": "auth", "token": "<jwt>"}`, or None if malformed."""
    if not isinstance(raw, str):
        return None
    try:
        message = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(message, dict) or message.get("type") != "auth":
        return None
    token = message.get("token")
    if not isinstance(token, str) or not token.strip():
        return None
    return token.strip()


@dataclass
class SocketConnection:
    """Metadata bound to an authenticated WebSocket connection."""
    websocket: WebSocket
    user_id: Optional[int] = None
    token_version: int = 0
    connected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    loop: Optional[asyncio.AbstractEventLoop] = None
    # None = unrestricted (ADMIN). Fail-closed default exposes only "ALL" broadcasts.
    allowed_roles: Optional[frozenset[str]] = frozenset({"ALL"})


async def _close_socket_safely(websocket: WebSocket, code: int) -> None:
    try:
        await websocket.close(code=code)
    except Exception:
        pass


class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []
        self._connections: Dict[WebSocket, SocketConnection] = {}
        self._disconnect_epoch: int = 0
        self._user_last_disconnect_epoch: Dict[int, int] = {}
        self._lock = threading.RLock()

    async def accept(self, websocket: WebSocket) -> None:
        """Accepts the handshake only. The socket receives no broadcasts until register() is called."""
        await websocket.accept()

    def register(
        self,
        websocket: WebSocket,
        user_id: Optional[int] = None,
        token_version: int = 0,
    ) -> None:
        """Adds an authenticated socket to the broadcast list and binds user/session metadata."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        with self._lock:
            if websocket not in self.active_connections:
                self.active_connections.append(websocket)
            self._connections[websocket] = SocketConnection(
                websocket=websocket,
                user_id=user_id,
                token_version=token_version,
                connected_at=datetime.now(timezone.utc),
                loop=loop,
            )

    def set_connection_roles(
        self,
        websocket: WebSocket,
        allowed_roles: Optional[List[str]],
    ) -> None:
        """
        Bind role visibility for broadcasts to an already-registered socket.
        ``None`` means unrestricted (ADMIN). Any iterable restricts delivery to ``ALL``
        plus the specified uppercase role codes.
        """
        with self._lock:
            meta = self._connections.get(websocket)
            if meta is None:
                return
            if allowed_roles is None:
                meta.allowed_roles = None
            else:
                meta.allowed_roles = frozenset(
                    r.strip().upper() for r in allowed_roles if r and r.strip()
                ) or frozenset({"ALL"})

    def disconnect(self, websocket: WebSocket) -> None:
        with self._lock:
            if websocket in self.active_connections:
                self.active_connections.remove(websocket)
            self._connections.pop(websocket, None)

    def get_connection_info(self, websocket: WebSocket) -> Optional[SocketConnection]:
        with self._lock:
            return self._connections.get(websocket)

    def get_user_connections(self, user_id: int) -> List[WebSocket]:
        with self._lock:
            return [
                conn.websocket
                for conn in self._connections.values()
                if conn.user_id == user_id
            ]

    def capture_disconnect_epoch(self) -> int:
        with self._lock:
            return self._disconnect_epoch

    def was_user_disconnected_since(self, user_id: Optional[int], epoch: int) -> bool:
        if user_id is None:
            return False
        with self._lock:
            return self._user_last_disconnect_epoch.get(user_id, 0) > epoch

    def _pop_user_connections(self, user_id: int) -> List[SocketConnection]:
        with self._lock:
            self._disconnect_epoch += 1
            self._user_last_disconnect_epoch[user_id] = self._disconnect_epoch
            targets = [
                meta for meta in self._connections.values() if meta.user_id == user_id
            ]
            for meta in targets:
                if meta.websocket in self.active_connections:
                    self.active_connections.remove(meta.websocket)
                self._connections.pop(meta.websocket, None)
            return targets

    def disconnect_user_sockets(
        self,
        user_id: Optional[int],
        code: int = WS_POLICY_VIOLATION_CODE,
    ) -> int:
        """
        Immediately unregisters and closes all open WebSockets belonging to `user_id`
        with WebSocket close code 1008 (Policy Violation). Safe to call from sync worker threads.
        """
        if user_id is None:
            return 0
        targets = self._pop_user_connections(user_id)
        if not targets:
            return 0

        try:
            current_loop = asyncio.get_running_loop()
        except RuntimeError:
            current_loop = None

        pending_futures = []
        for meta in targets:
            loop = meta.loop
            if loop is None or loop.is_closed():
                continue
            if current_loop is loop:
                loop.create_task(_close_socket_safely(meta.websocket, code))
            else:
                try:
                    fut = asyncio.run_coroutine_threadsafe(
                        _close_socket_safely(meta.websocket, code),
                        loop,
                    )
                    pending_futures.append(fut)
                except RuntimeError:
                    pass

        for fut in pending_futures:
            try:
                fut.result(timeout=2.0)
            except Exception:
                pass

        return len(targets)

    async def disconnect_user_sockets_async(
        self,
        user_id: Optional[int],
        code: int = WS_POLICY_VIOLATION_CODE,
    ) -> int:
        """Async variant for closing all open WebSockets belonging to `user_id`."""
        if user_id is None:
            return 0
        targets = self._pop_user_connections(user_id)
        for meta in targets:
            await _close_socket_safely(meta.websocket, code)
        return len(targets)

    async def broadcast(self, message: Dict, target_role: Optional[str] = None):
        payload = json.dumps(message)
        normalized_target = (target_role or "ALL").strip().upper() or "ALL"
        with self._lock:
            snapshot = [
                (conn, self._connections.get(conn))
                for conn in self.active_connections
            ]

        disconnected = []
        for connection, meta in snapshot:
            if normalized_target != "ALL":
                allowed = meta.allowed_roles if meta is not None else frozenset({"ALL"})
                if allowed is not None and normalized_target not in allowed:
                    continue
            try:
                await connection.send_text(payload)
            except Exception:
                disconnected.append(connection)

        for conn in disconnected:
            self.disconnect(conn)


websocket_manager = ConnectionManager()
