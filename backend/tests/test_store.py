from __future__ import annotations

import asyncio
import json
from pathlib import Path
from unittest import mock

import pytest

from app.store.counters import next_ref
from app.store.json_store import JsonStore


@pytest.fixture
def store(tmp_path: Path) -> JsonStore:
    (tmp_path / "cases.json").write_text("[]", encoding="utf-8")
    (tmp_path / "counters.json").write_text(json.dumps({"case": 4127}), encoding="utf-8")
    return JsonStore(tmp_path)


async def test_concurrent_writes_do_not_lose_updates(store: JsonStore) -> None:
    await store.insert("cases", {"id": "C1", "n": 0})

    async def bump() -> None:
        async with store.transaction(["cases"]) as tx:
            row = tx.get("cases", "C1")
            await asyncio.sleep(0)  # yield mid-transaction to invite a race
            tx.update("cases", "C1", {"n": row["n"] + 1})

    await asyncio.gather(*(bump() for _ in range(50)))
    assert (await store.get("cases", "C1"))["n"] == 50
    on_disk = json.loads(store.path("cases").read_text(encoding="utf-8"))
    assert on_disk[0]["n"] == 50


async def test_killed_write_leaves_original_intact(store: JsonStore) -> None:
    await store.insert("cases", {"id": "C1", "status": "draft"})
    before = store.path("cases").read_bytes()
    with mock.patch("app.store.json_store.os.replace", side_effect=OSError("power cut")):
        with pytest.raises(OSError):
            await store.update("cases", "C1", {"status": "submitted_to_broker"})
    assert store.path("cases").read_bytes() == before
    json.loads(before)  # still valid JSON


async def test_exception_in_transaction_discards_changes(store: JsonStore) -> None:
    await store.insert("cases", {"id": "C1", "status": "draft"})
    with pytest.raises(RuntimeError):
        async with store.transaction(["cases"]) as tx:
            tx.update("cases", "C1", {"status": "changed"})
            raise RuntimeError("abort")
    assert (await store.get("cases", "C1"))["status"] == "draft"


async def test_update_writes_audit_with_changed_keys_only(store: JsonStore) -> None:
    await store.insert("cases", {"id": "C1", "status": "draft", "stage": 1})
    await store.update("cases", "C1", {"status": "submitted_to_broker", "stage": 1})
    audit = await store.read("audit")
    last = audit[-1]
    assert last["action"] == "case.update"
    assert last["before"] == {"status": "draft"} and last["after"] == {"status": "submitted_to_broker"}
    assert last["correlationId"]


async def test_counters_are_sequential(store: JsonStore) -> None:
    async with store.transaction(["counters"]) as tx:
        a, b = next_ref(tx, "case"), next_ref(tx, "case")
    assert a.endswith("-004127") and b.endswith("-004128")
    assert (await store.read("counters"))["case"] == 4129


async def test_external_edit_is_picked_up(store: JsonStore) -> None:
    await store.insert("cases", {"id": "C1", "status": "draft"})
    await asyncio.sleep(0.02)
    store.path("cases").write_text(json.dumps([{"id": "C1", "status": "edited"}]), encoding="utf-8")
    assert (await store.get("cases", "C1"))["status"] == "edited"
