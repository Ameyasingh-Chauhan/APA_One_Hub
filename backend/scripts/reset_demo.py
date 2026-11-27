"""Restore the seed data so the demo can be re-run cleanly.

    python scripts/reset_demo.py            (from backend/, venv active)

Rewrites every collection under data/, clears uploads/, generated/ and _raw/, and
restores rules.json byte-for-byte from app/store/seed_assets/. A running server picks
the new files up automatically (the store re-reads any file whose mtime changed), but
signed-in sessions are cleared — sign in again from the login tiles.
The same reset is available in the app: Administration → Demo controls → Reset demo.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings  # noqa: E402
from app.store.seed import build_seed  # noqa: E402


def main() -> None:
    counts = build_seed(settings.data_path)
    print(f"Demo data restored in {settings.data_path}")
    for name in ("cases", "policies", "claims", "debit_notes", "payments", "tickets", "documents", "notifications"):
        print(f"  {name:<14} {counts[name]}")


if __name__ == "__main__":
    main()
