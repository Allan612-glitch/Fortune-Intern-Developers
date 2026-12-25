"""Admit only as many requests at once as there are database connections."""
import asyncio

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send


class AdmissionMiddleware:
    """Keep a rush of visitors from locking up the server.

    A request holds one database connection and needs a worker thread several times. If more
    requests are admitted than there are connections, they end up waiting for each other until
    everything times out. Extra requests wait here instead, where waiting costs almost nothing.
    """

    def __init__(self, app: ASGIApp, limit: int, wait_seconds: float) -> None:
        self.app = app
        self.wait_seconds = wait_seconds
        self.slots = asyncio.Semaphore(limit)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        try:
            await asyncio.wait_for(self.slots.acquire(), self.wait_seconds)
        except TimeoutError:
            busy = JSONResponse(
                {"detail": "The service is very busy right now. Please try again in a few seconds."},
                status_code=503,
                headers={"Retry-After": "5", "Cache-Control": "no-store"},
            )
            await busy(scope, receive, send)
            return
        try:
            await self.app(scope, receive, send)
        finally:
            self.slots.release()
