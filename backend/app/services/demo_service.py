"""Reset demo — re-seed everything while the server is running."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from app.config import settings
from app.core import iso_now
from app.store.json_store import get_store
from app.store.seed import build_seed


async def reset_demo(by_user: dict[str, Any] | None = None) -> dict[str, Any]:
    store = get_store()
    # Hold the write lock so no request writes into a half-reset data dir.
    async with store.lock:
        # Seeded user ids are fixed, so live sessions stay valid: keep them, so pressing
        # Reset demo does not sign the presenter out mid-demo.
        sessions = store._load("sessions")
        counts = await asyncio.to_thread(build_seed, settings.data_path)
        (settings.data_path / "sessions.json").write_text(json.dumps(sessions, indent=2), encoding="utf-8")
        store.invalidate()
        store.load_all()
    return {"resetAt": iso_now(), "by": by_user["id"] if by_user else None, "counts": counts}
