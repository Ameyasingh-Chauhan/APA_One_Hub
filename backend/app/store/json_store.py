"""The JSON "database".

This module is the only code that touches files under `data/`. Rules (docs/03 §1):

* one module-level asyncio.Lock serialises every write;
* writes go to `<file>.tmp` then `os.replace()` — a crash mid-write cannot corrupt a file;
* reads are served from an in-memory cache, invalidated on write *and* when the file's
  mtime changes on disk (so a hand edit or `reset_demo.py` is picked up without a restart);
* every insert/update/replace/delete on a business collection appends an audit entry
  recording `before`/`after` for the changed keys only.
"""

from __future__ import annotations

import asyncio
import copy
import json
import os
import time
import uuid
from collections.abc import AsyncIterator, Callable, Iterable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from app.core import NotFound, get_context, iso_now

# List-shaped collections.
COLLECTIONS: tuple[str, ...] = (
    "users", "sessions", "organisations", "customers",
    "cases", "documents", "extractions", "quotes", "policies",
    "claims", "payments", "debit_notes",
    "notifications", "messages", "tickets",
    "audit", "workflow_runs", "ai_outputs",
)
# Object-shaped singletons.
SINGLETONS: tuple[str, ...] = ("counters", "config", "rules")

# Mutations on these write an audit entry automatically.
AUDITED: frozenset[str] = frozenset({
    "users", "organisations", "customers", "cases", "documents", "extractions", "quotes",
    "policies", "claims", "payments", "debit_notes", "messages", "tickets", "config", "rules",
})

ENTITY_TYPE: dict[str, str] = {
    "users": "user", "organisations": "organisation", "customers": "customer",
    "cases": "case", "documents": "document", "extractions": "extraction",
    "quotes": "quote", "policies": "policy", "claims": "claim", "payments": "payment",
    "debit_notes": "debit_note", "messages": "message", "tickets": "ticket",
    "config": "config", "rules": "rules",
}

Record = dict[str, Any]


# Large or self-describing keys that would bloat the audit trail on every change
# (the case timeline is its own record of events).
AUDIT_IGNORE_KEYS: frozenset[str] = frozenset({"updatedAt", "timeline"})


def _diff(before: Record, after: Record) -> tuple[Record, Record]:
    keys = {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
    keys -= AUDIT_IGNORE_KEYS
    return ({k: before.get(k) for k in sorted(keys)}, {k: after.get(k) for k in sorted(keys)})


class Tx:
    """A unit of work over working copies of a few collections.

    Obtained from `store.transaction([...])`. Nothing reaches disk unless the
    `async with` block exits cleanly — an exception discards every change.
    """

    def __init__(self, store: JsonStore, names: Iterable[str]) -> None:
        self._store = store
        self._data: dict[str, Any] = {n: copy.deepcopy(store._load(n)) for n in names}
        self._dirty: set[str] = set()

    # ---- reads ---------------------------------------------------------
    def _coll(self, name: str) -> Any:
        if name not in self._data:
            raise RuntimeError(f"collection '{name}' was not opened in this transaction")
        return self._data[name]

    def read(self, name: str) -> Any:
        """The live working copy. If you mutate it in place, call `mark_dirty(name)`."""
        return self._coll(name)

    def mark_dirty(self, name: str) -> None:
        self._coll(name)
        self._dirty.add(name)

    def find(self, name: str, pred: Callable[[Record], bool]) -> list[Record]:
        return [r for r in self._coll(name) if pred(r)]

    def get(self, name: str, id_: str) -> Record:
        for r in self._coll(name):
            if r.get("id") == id_:
                return r
        raise NotFound(f"{ENTITY_TYPE.get(name, name).upper()}_NOT_FOUND", f"No {ENTITY_TYPE.get(name, name)} {id_}")

    def try_get(self, name: str, id_: str) -> Record | None:
        try:
            return self.get(name, id_)
        except NotFound:
            return None

    # ---- writes --------------------------------------------------------
    def insert(self, name: str, obj: Record, *, action: str | None = None, summary: str | None = None) -> Record:
        rows = self._coll(name)
        obj = copy.deepcopy(obj)
        obj.setdefault("id", str(uuid.uuid4()))
        now = iso_now()
        obj.setdefault("createdAt", now)
        obj["updatedAt"] = obj.get("updatedAt", now)
        if any(r.get("id") == obj["id"] for r in rows):
            raise ValueError(f"duplicate id {obj['id']} in {name}")
        rows.append(obj)
        self._dirty.add(name)
        self._audit(name, obj["id"], action or f"{ENTITY_TYPE.get(name, name)}.create",
                    summary, {}, {k: v for k, v in obj.items() if k not in ("createdAt", "updatedAt")})
        return obj

    def update(self, name: str, id_: str, patch: Record, *, action: str | None = None,
               summary: str | None = None) -> Record:
        row = self.get(name, id_)
        before = copy.deepcopy(row)
        row.update(copy.deepcopy(patch))
        row["updatedAt"] = iso_now()
        self._dirty.add(name)
        b, a = _diff(before, row)
        if b or a:
            self._audit(name, id_, action or f"{ENTITY_TYPE.get(name, name)}.update", summary, b, a)
        return row

    def replace(self, name: str, id_: str, obj: Record, *, action: str | None = None,
                summary: str | None = None) -> Record:
        rows = self._coll(name)
        for i, r in enumerate(rows):
            if r.get("id") == id_:
                new = copy.deepcopy(obj)
                new["id"] = id_
                new.setdefault("createdAt", r.get("createdAt", iso_now()))
                new["updatedAt"] = iso_now()
                rows[i] = new
                self._dirty.add(name)
                b, a = _diff(r, new)
                if b or a:
                    self._audit(name, id_, action or f"{ENTITY_TYPE.get(name, name)}.replace", summary, b, a)
                return new
        raise NotFound(f"{ENTITY_TYPE.get(name, name).upper()}_NOT_FOUND", f"No {ENTITY_TYPE.get(name, name)} {id_}")

    def delete(self, name: str, id_: str, *, action: str | None = None, summary: str | None = None) -> None:
        rows = self._coll(name)
        row = self.get(name, id_)
        rows.remove(row)
        self._dirty.add(name)
        self._audit(name, id_, action or f"{ENTITY_TYPE.get(name, name)}.delete", summary,
                    {k: v for k, v in row.items() if k not in ("createdAt", "updatedAt")}, {})

    def set_singleton(self, name: str, obj: Record, *, action: str | None = None,
                      summary: str | None = None) -> Record:
        before = self._coll(name)
        self._data[name] = copy.deepcopy(obj)
        self._dirty.add(name)
        b, a = _diff(before if isinstance(before, dict) else {}, obj)
        if b or a:
            self._audit(name, name, action or f"{name}.update", summary, b, a)
        return self._data[name]

    def write_audit(self, *, action: str, entity_type: str, entity_id: str, summary: str | None = None,
                    before: Record | None = None, after: Record | None = None) -> Record:
        """Explicit audit entry (e.g. a gate decision that carries a richer summary)."""
        ctx = get_context()
        entry = {
            "id": f"AUD-{uuid.uuid4().hex[:10]}",
            "at": iso_now(),
            "actorUserId": ctx.actor_user_id,
            "actorRole": ctx.actor_role,
            "action": action,
            "entityType": entity_type,
            "entityId": entity_id,
            "summary": summary,
            "before": before or {},
            "after": after or {},
            "correlationId": ctx.correlation_id,
            "ip": ctx.ip,
        }
        self._coll("audit").append(entry)
        self._dirty.add("audit")
        return entry

    def _audit(self, name: str, id_: str, action: str, summary: str | None, before: Record, after: Record) -> None:
        if name not in AUDITED or "audit" not in self._data:
            return
        self.write_audit(action=action, entity_type=ENTITY_TYPE.get(name, name), entity_id=id_,
                         summary=summary, before=before, after=after)


class JsonStore:
    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self._cache: dict[str, tuple[float, Any]] = {}
        self._lock = asyncio.Lock()

    # ---- file plumbing -------------------------------------------------
    def path(self, name: str) -> Path:
        return self.data_dir / f"{name}.json"

    def _empty(self, name: str) -> Any:
        return {} if name in SINGLETONS else []

    def _load(self, name: str) -> Any:
        p = self.path(name)
        try:
            mtime = p.stat().st_mtime
        except FileNotFoundError:
            self._cache[name] = (-1.0, self._empty(name))
            return self._cache[name][1]
        cached = self._cache.get(name)
        if cached and cached[0] == mtime:
            return cached[1]
        with p.open("r", encoding="utf-8") as f:
            data = json.load(f)
        self._cache[name] = (mtime, data)
        return data

    def _write(self, name: str, data: Any) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        p = self.path(name)
        tmp = p.with_suffix(".json.tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        # On Windows os.replace can briefly fail if another process holds the file open.
        for attempt in range(5):
            try:
                os.replace(tmp, p)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.05 * (attempt + 1))
        self._cache[name] = (p.stat().st_mtime, data)

    def load_all(self) -> None:
        for n in (*COLLECTIONS, *SINGLETONS):
            self._load(n)

    def invalidate(self) -> None:
        self._cache.clear()

    # ---- public async API ---------------------------------------------
    @asynccontextmanager
    async def transaction(self, names: Iterable[str]) -> AsyncIterator[Tx]:
        names = list(dict.fromkeys(names))
        if any(n in AUDITED for n in names) and "audit" not in names:
            names.append("audit")
        async with self._lock:
            tx = Tx(self, names)
            yield tx
            for n in tx._dirty:
                self._write(n, tx._data[n])

    async def read(self, name: str) -> Any:
        return copy.deepcopy(self._load(name))

    async def find(self, name: str, pred: Callable[[Record], bool]) -> list[Record]:
        return [copy.deepcopy(r) for r in self._load(name) if pred(r)]

    async def get(self, name: str, id_: str) -> Record:
        for r in self._load(name):
            if r.get("id") == id_:
                return copy.deepcopy(r)
        raise NotFound(f"{ENTITY_TYPE.get(name, name).upper()}_NOT_FOUND", f"No {ENTITY_TYPE.get(name, name)} {id_}")

    async def insert(self, name: str, obj: Record, **kw: Any) -> Record:
        async with self.transaction([name]) as tx:
            return copy.deepcopy(tx.insert(name, obj, **kw))

    async def update(self, name: str, id_: str, patch: Record, **kw: Any) -> Record:
        async with self.transaction([name]) as tx:
            return copy.deepcopy(tx.update(name, id_, patch, **kw))

    async def replace(self, name: str, id_: str, obj: Record, **kw: Any) -> Record:
        async with self.transaction([name]) as tx:
            return copy.deepcopy(tx.replace(name, id_, obj, **kw))

    async def delete(self, name: str, id_: str, **kw: Any) -> None:
        async with self.transaction([name]) as tx:
            tx.delete(name, id_, **kw)

    def counts(self) -> dict[str, int]:
        return {n: len(self._load(n)) for n in COLLECTIONS}

    @property
    def lock(self) -> asyncio.Lock:
        return self._lock


_store: JsonStore | None = None


def get_store() -> JsonStore:
    global _store
    if _store is None:
        from app.config import settings

        _store = JsonStore(settings.data_path)
    return _store
