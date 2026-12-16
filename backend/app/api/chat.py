"""Serves the customer chat page at /chat.

The page is one static HTML file with plain JavaScript. It calls the same
/v1 endpoints as any other client, so it adds no new server-side logic.
"""
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

router = APIRouter(tags=["chat"])

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@router.get("/chat", include_in_schema=False)
def chat_page() -> FileResponse:
    return FileResponse(STATIC_DIR / "chat.html", media_type="text/html")
