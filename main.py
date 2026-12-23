"""Backward-compatible ASGI entrypoint re-exporting `backend.main:app`.

Recommended command:
    uvicorn backend.main:app --reload
"""

from backend.main import app, create_app

__all__ = ["app", "create_app"]