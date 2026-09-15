from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from starlette.responses import FileResponse
from starlette.types import Receive, Scope, Send


class TemporaryArchiveResponse(FileResponse):
    """Remove a per-request download after transfer, including a disconnected client."""

    def __init__(
        self, path: Path, temporary: TemporaryDirectory[str], *, filename: str, media_type: str = "application/zip"
    ) -> None:
        super().__init__(path, media_type=media_type, filename=filename, headers={"Cache-Control": "no-store"})
        self.temporary = temporary

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.temporary.cleanup()
