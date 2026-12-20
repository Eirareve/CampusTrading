"""Authenticated, process-local invalidation notifications for messaging."""

import asyncio
import json
import logging
from contextlib import suppress
from time import monotonic

import jwt
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.security import decode_access_token
from app.db.session import get_session_factory
from app.modules.auth.model import User

router = APIRouter()
logger = logging.getLogger(__name__)
AUTH_TIMEOUT = 5
HEARTBEAT_INTERVAL = 20
MAX_CONNECTIONS_PER_USER = 8


class NotificationHub:
    """One bounded queue per browser tab; coalesce refresh hints."""

    def __init__(self):
        self.connections: dict[int, set[asyncio.Queue]] = {}

    def subscribe(self, user_id: int) -> asyncio.Queue | None:
        channels = self.connections.setdefault(user_id, set())
        if len(channels) >= MAX_CONNECTIONS_PER_USER:
            return None
        queue = asyncio.Queue(maxsize=1)
        channels.add(queue)
        return queue

    def unsubscribe(self, user_id: int, queue: asyncio.Queue):
        channels = self.connections.get(user_id)
        if channels is not None:
            channels.discard(queue)
            if not channels:
                self.connections.pop(user_id, None)

    async def publish(self, user_ids: set[int]):
        # Async BackgroundTasks executes on the same event loop as WebSockets.
        # Send no message body, token, or conversation ID: REST is authoritative.
        for user_id in user_ids:
            for queue in tuple(self.connections.get(user_id, ())):
                if not queue.full():
                    queue.put_nowait({"type": "messages.changed"})


hub = NotificationHub()


class SocketAuthError(Exception):
    def __init__(self, code: int):
        self.code = code


def authenticate(token: str) -> int:
    try:
        user_id = decode_access_token(token)
    except jwt.InvalidTokenError:
        raise SocketAuthError(4401) from None
    # Never keep a database session open for the lifetime of a socket.
    with get_session_factory()() as db:
        user = db.get(User, user_id)
        if user is None:
            raise SocketAuthError(4401)
        if not user.is_active:
            raise SocketAuthError(4403)
    return user_id


async def first_token(socket: WebSocket) -> str:
    try:
        raw = await asyncio.wait_for(socket.receive_text(), timeout=AUTH_TIMEOUT)
        if len(raw) > 8192:
            raise SocketAuthError(4401)
        body = json.loads(raw)
        if not isinstance(body, dict) or body.get("type") != "authenticate":
            raise SocketAuthError(4401)
        token = body.get("access_token")
        if not isinstance(token, str) or not token or len(token) > 4096:
            raise SocketAuthError(4401)
        return token
    except (TimeoutError, ValueError, KeyError):
        raise SocketAuthError(4401) from None


@router.websocket("/ws")
async def message_socket(socket: WebSocket):
    origin = socket.headers.get("origin")
    if origin is not None and origin not in get_settings().cors_origins:
        await socket.close(code=1008)
        return

    await socket.accept()
    queue = None
    user_id = None
    incoming = None
    event = None
    try:
        token = await first_token(socket)
        user_id = await run_in_threadpool(authenticate, token)
        queue = hub.subscribe(user_id)
        if queue is None:
            raise SocketAuthError(4429)

        await socket.send_json({"type": "ready"})
        checked_at = monotonic()
        incoming = asyncio.create_task(socket.receive_text())
        event = asyncio.create_task(queue.get())

        while True:
            done, _ = await asyncio.wait(
                {incoming, event},
                timeout=max(0, HEARTBEAT_INTERVAL - (monotonic() - checked_at)),
                return_when=asyncio.FIRST_COMPLETED,
            )

            # Recheck account status and expiry on each notification and at
            # least once each heartbeat interval, even if the client is idle.
            if event in done or monotonic() - checked_at >= HEARTBEAT_INTERVAL:
                await run_in_threadpool(authenticate, token)
                checked_at = monotonic()

            if incoming in done:
                raw = incoming.result()
                if raw != "ping":
                    await socket.close(code=1008)
                    return
                await socket.send_json({"type": "pong"})
                incoming = asyncio.create_task(socket.receive_text())

            if event in done:
                await socket.send_json(event.result())
                event = asyncio.create_task(queue.get())

            if not done:
                await socket.send_json({"type": "heartbeat"})
    except SocketAuthError as exc:
        with suppress(RuntimeError, WebSocketDisconnect, OSError):
            await socket.close(code=exc.code)
    except (WebSocketDisconnect, RuntimeError, OSError, asyncio.CancelledError):
        pass
    except Exception as exc:
        logger.warning("Messaging socket error: %s", type(exc).__name__)
        with suppress(RuntimeError, WebSocketDisconnect, OSError):
            await socket.close(code=1011)
    finally:
        if user_id is not None and queue is not None:
            hub.unsubscribe(user_id, queue)
        tasks = [task for task in (incoming, event) if task is not None]
        for task in tasks:
            task.cancel()
        if tasks:
            with suppress(asyncio.CancelledError):
                await asyncio.gather(*tasks, return_exceptions=True)
