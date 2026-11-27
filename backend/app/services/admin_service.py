"""Administration (docs/05 §11): the rating editor over the rule book (with a live worked example), the configuration editors,
the audit trail, the Outbox, users, the organisation profile and the simulated core's records.

Rates live in `rules.json` (the single reference the engine and every prompt read), so the rating editor writes rules, bumps the
rule-book version and records why. Everything else lives in `config.json`. Every change is audited.
"""

from __future__ import annotations

import copy
from datetime import date
from typing import Any

from app.core import ApiError, Forbidden, NotFound, iso_now
from app.services import rating_rules as rr
from app.services import rating_service
from app.services.scope import is_admin
from app.store.json_store import get_store

Rec = dict[str, Any]

RATING_GROUPS: list[tuple[str, str, list[str]]] = [
    ("base", "IDV and own damage", ["MP-IDV-01", "MP-RATE-01"]),
    ("tp", "Third party and compulsory PA", ["MP-RATE-03", "MP-CPA-01"]),
    ("loadings", "Loadings and discounts", ["MP-LOAD-01", "MP-LOAD-02"]),
    ("ncd", "No Claim Bonus", ["MP-NCD-01"]),
    ("extras", "Add-ons", ["MP-EXT-01", "MP-EXT-02", "MP-EXT-03", "MP-EXT-04", "MP-EXT-05"]),
    ("levies", "GST", ["IN-GST-01", "IN-GST-02"]),
    ("commission", "Broker payout (suggested)", ["MP-COMM-01", "LF-COMM-01"]),
]
EXAMPLE = {"label": "Maruti Swift 2023 (1197 cc), comprehensive, ex-showroom ₹7,50,000, with zero depreciation and roadside assistance",
           "input": {"cover_type": "comprehensive", "sum_insured": 750_000, "extras": ["zero_dep", "rsa"], "driver_ages": [35],
                     "year_of_manufacture": 2023, "vehicle_type": "four_wheeler", "cubic_capacity": 1197}}


def _numeric_leaves(obj: Any, prefix: str = "") -> list[Rec]:
    out: list[Rec] = []
    if isinstance(obj, bool):
        return out
    if isinstance(obj, (int, float)):
        return [{"path": prefix, "value": obj, "kind": "rate" if isinstance(obj, float) and obj < 1 else "number"}]
    if isinstance(obj, dict):
        for k, v in obj.items():
            out += _numeric_leaves(v, f"{prefix}.{k}" if prefix else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out += _numeric_leaves(v, f"{prefix}.{i}" if prefix else str(i))
    return out


def _set_path(obj: Any, path: str, value: float) -> Any:
    parts = path.split(".")
    cur = obj
    for p in parts[:-1]:
        cur = cur[int(p)] if isinstance(cur, list) else cur[p]
    last = parts[-1]
    if isinstance(cur, list):
        before = cur[int(last)]
        cur[int(last)] = value
    else:
        if last not in cur:
            raise KeyError(path)
        before = cur[last]
        cur[last] = value
    return before


def _apply(book: Rec, edits: dict[str, dict[str, float]]) -> tuple[Rec, list[Rec]]:
    book = copy.deepcopy(book)
    changes = []
    allowed = {rid for _, _, ids in RATING_GROUPS for rid in ids}
    for rid, fields in (edits or {}).items():
        if rid not in allowed:
            raise ApiError("NOT_EDITABLE", f"{rid} is not a rating rule.", 422)
        rule = next((r for r in book["rules"] if r["id"] == rid), None)
        if not rule:
            raise NotFound("RULE_NOT_FOUND", f"No rule {rid}")
        for path, value in fields.items():
            try:
                v = float(value)
            except (TypeError, ValueError) as e:
                raise ApiError("BAD_VALUE", f"{rid} {path}: enter a number.", 422) from e
            if v < 0:
                raise ApiError("BAD_VALUE", f"{rid} {path}: cannot be negative.", 422)
            try:
                before = _set_path(rule["basis"], path, v)
            except (KeyError, IndexError, ValueError) as e:
                raise ApiError("BAD_PATH", f"{rid} has no value at {path}.", 422) from e
            if isinstance(before, float) and before < 1 and v >= 1 and "rate" in path.lower():
                raise ApiError("BAD_VALUE", f"{rid} {path}: a rate is a fraction (0.04 is 4%).", 422)
            if isinstance(before, int) and v.is_integer():
                v = int(v)
                _set_path(rule["basis"], path, v)
            if before != v:
                changes.append({"ruleId": rid, "path": path, "before": before, "after": v})
    return book, changes


def _example(book: Rec, cfg: Rec) -> Rec:
    rcfg = rr.rating_config(book, cfg)
    b = rating_service.rate(rcfg, rating_service.RatingInput(**EXAMPLE["input"], inception_year=date.today().year))
    return {"basicPremium": b["basicPremium"], "loadings": sum(x["amount"] for x in b["loadings"]), "extras": sum(x["amount"] for x in b["extras"]),
            "levies": sum(x["amount"] for x in b["levies"]), "subtotal": b["subtotal"], "totalPayable": b["totalPayable"], "commission": b["commission"],
            "netToInsurer": b["netToInsurer"], "lines": [{"label": x["label"], "amount": x["amount"]} for x in [*b["loadings"], *b["extras"], *b["levies"]]]}


async def rating(user: Rec) -> Rec:
    store = get_store()
    book, cfg = await store.read("rules"), await store.read("config")
    rules = {r["id"]: r for r in book["rules"]}
    groups = [{"key": key, "label": label, "rules": [{"id": rid, "statement": rules[rid]["statement"], "source": rules[rid].get("source"),
                                                      "fields": _numeric_leaves(rules[rid]["basis"])} for rid in ids if rid in rules]}
              for key, label, ids in RATING_GROUPS]
    return {"version": book.get("version"), "updatedAt": book.get("updatedAt"), "groups": groups, "example": {"label": EXAMPLE["label"], **_example(book, cfg)}}


async def preview(edits: dict[str, dict[str, float]]) -> Rec:
    store = get_store()
    book, cfg = await store.read("rules"), await store.read("config")
    edited, changes = _apply(book, edits)
    return {"current": _example(book, cfg), "edited": _example(edited, cfg), "changes": changes}


async def save_rating(user: Rec, edits: dict[str, dict[str, float]], reason: str) -> Rec:
    if not (reason or "").strip():
        raise ApiError("REASON_REQUIRED", "Say why the rates are changing. It is recorded with the change.", 422)
    store = get_store()
    async with store.transaction(["rules", "audit"]) as tx:
        book = tx.read("rules")
        edited, changes = _apply(book, edits)
        if not changes:
            raise ApiError("NO_CHANGES", "Nothing has changed.", 422)
        major, _, minor = str(book.get("version") or "2026.11").partition(".")
        sub = minor.split("-")
        version = f"{major}.{sub[0]}-r{int(sub[1][1:]) + 1 if len(sub) > 1 and sub[1].startswith('r') else 1}"
        edited.update(version=version, updatedAt=iso_now(), updatedBy=user["id"])
        tx.set_singleton("rules", edited, action="rules.rating", summary=f"Rating changed: {len(changes)} value(s), rule book {version}")
        tx.write_audit(action="rules.rating", entity_type="rules", entity_id=version, summary=reason.strip()[:300], before={"version": book.get("version")},
                       after={"version": version, "changes": changes})
    return await rating(user)


CONFIG_EDITABLE = {
    "thresholds": {"confidenceReviewBelow": float, "confidenceBlockBelow": float, "makerCheckerSumInsuredAbove": int, "makerCheckerSumAssuredAbove": int,
                   "makerCheckerPremiumAbove": int, "makerCheckerConfidenceBelow": float, "completenessIsHardGate": bool, "claimAuthorityLimit": int},
    "sla": {"extractionMinutes": int, "underwritingMinutes": int, "quoteMinutes": int, "claimAssessmentHours": int, "serviceRequestHours": int},
    "demo": {"stepFloorMs": int, "injectCoreErrorRate": float, "injectPaymentFailure": bool, "upiApproveHoldMs": int, "allowSameUserChecker": bool,
             "simulateCoreLatencyMs": list, "simulateGatewayLatencyMs": list},
}


async def save_config(user: Rec, section: str, values: Rec) -> Rec:
    spec = CONFIG_EDITABLE.get(section)
    if spec is None and section != "checklists":
        raise ApiError("NOT_EDITABLE", "That section cannot be edited here.", 422)
    async with get_store().transaction(["config", "audit"]) as tx:
        cfg = tx.read("config")
        before = copy.deepcopy(cfg.get(section))
        if section == "checklists":
            cfg["checklists"] = _clean_checklists(cfg["checklists"], values)
        else:
            cur = dict(cfg.get(section) or {})
            for k, v in values.items():
                t = spec.get(k)  # type: ignore[union-attr]
                if t is None:
                    raise ApiError("UNKNOWN_SETTING", f"{section}.{k} is not a setting.", 422)
                if t is list:
                    if not (isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) and x >= 0 for x in v) and v[0] <= v[1]):
                        raise ApiError("BAD_VALUE", f"{k}: give a range [low, high] in milliseconds.", 422)
                    cur[k] = [int(v[0]), int(v[1])]
                elif t is bool:
                    cur[k] = bool(v)
                else:
                    try:
                        num = t(v)
                    except (TypeError, ValueError) as e:
                        raise ApiError("BAD_VALUE", f"{k}: enter a number.", 422) from e
                    if num < 0 or (t is float and k.startswith(("confidence", "makerCheckerConfidence", "inject")) and num > 1):
                        raise ApiError("BAD_VALUE", f"{k}: out of range.", 422)
                    cur[k] = num
            if section == "thresholds" and cur.get("confidenceBlockBelow", 0) > cur.get("confidenceReviewBelow", 1):
                raise ApiError("BAD_VALUE", "The block threshold must be below the review threshold.", 422)
            cfg[section] = cur
        tx.mark_dirty("config")
        tx.write_audit(action=f"config.{section}", entity_type="config", entity_id=section, summary=f"{section} changed", before={section: before},
                       after={section: cfg[section]})
        return cfg[section]


def _clean_checklists(current: Rec, values: Rec) -> Rec:
    out = copy.deepcopy(current)
    for product, by_biz in (values or {}).items():
        if product not in out:
            raise ApiError("UNKNOWN_PRODUCT", f"No checklist for {product}.", 422)
        if isinstance(by_biz, list):
            out[product] = _clean_items(out[product], by_biz)
            continue
        for biz, items in by_biz.items():
            if biz not in out[product]:
                raise ApiError("UNKNOWN_BUSINESS", f"No {biz} checklist for {product}.", 422)
            out[product][biz] = _clean_items(out[product][biz], items)
    return out


def _clean_items(current: list[Rec], items: list[Rec]) -> list[Rec]:
    known = {i["key"]: i for i in current}
    if sorted(i.get("key") for i in items) != sorted(known):
        raise ApiError("CHECKLIST_KEYS", "Reorder or toggle the existing items; adding new document types is not supported here.", 422)
    return [{**known[i["key"]], "required": bool(i.get("required"))} for i in items]


async def audit(q: str = "", entity_type: str | None = None, action: str | None = None, limit: int = 200) -> list[Rec]:
    store = get_store()
    users = {u["id"]: u["displayName"] for u in await store.read("users")}
    rows = await store.read("audit")
    needle = q.strip().lower()
    out = []
    for a in reversed(rows):
        if entity_type and a.get("entityType") != entity_type:
            continue
        if action and not str(a.get("action", "")).startswith(action):
            continue
        if needle and needle not in f"{a.get('entityId')} {a.get('summary')} {a.get('action')} {users.get(a.get('actorUserId') or '', '')}".lower():
            continue
        out.append({**a, "actorName": users.get(a.get("actorUserId") or "", "System")})
        if len(out) >= limit:
            break
    return out


async def outbox(channel: str | None = None, limit: int = 200) -> list[Rec]:
    store = get_store()
    customers = {c["id"]: c for c in await store.read("customers")}
    rows = [n for n in await store.read("notifications") if n.get("channel") in (("email", "sms") if not channel else (channel,))]
    rows.sort(key=lambda n: n["createdAt"], reverse=True)
    out = []
    for n in rows[:limit]:
        c = customers.get(n.get("recipientCustomerId") or "") or {}
        to = n.get("to") or (c.get("email") if n["channel"] == "email" else c.get("phone"))
        out.append({"id": n["id"], "channel": n["channel"], "to": to, "toName": c.get("fullName"), "subject": n.get("renderedSubject"),
                    "body": n.get("renderedBody") or n.get("body"), "category": n.get("category"), "createdAt": n["createdAt"], "deliveredAt": n.get("deliveredAt")})
    return out


async def users() -> list[Rec]:
    from app.services.auth_service import public_user

    return [{**public_user(u), "active": u.get("active", True), "demo": bool(u.get("demoTile"))} for u in await get_store().read("users")]


async def set_user_active(user: Rec, uid: str, active: bool) -> list[Rec]:
    if not is_admin(user):
        raise Forbidden("Only the system administrator changes accounts.")
    async with get_store().transaction(["users", "audit"]) as tx:
        u = tx.get("users", uid)
        if u.get("demoTile"):
            raise ApiError("DEMO_ACCOUNT", "The four demo logins cannot be deactivated; the demo depends on them.", 409)
        tx.update("users", uid, {"active": active}, action="user.active", summary=f"{u['displayName']} {'activated' if active else 'deactivated'}")
    return await users()


async def organisation(user: Rec) -> Rec:
    org_id = user.get("organisationId") or "ORG-SAVANNA"
    return await get_store().get("organisations", org_id)


async def save_organisation(user: Rec, patch: Rec) -> Rec:
    org_id = user.get("organisationId") or "ORG-SAVANNA"
    allowed = {"contact", "iraLicence", "kraPin", "name"}
    clean = {k: v for k, v in patch.items() if k in allowed}
    if not clean:
        raise ApiError("NO_CHANGES", "Nothing to save.", 422)
    async with get_store().transaction(["organisations", "audit"]) as tx:
        org = tx.get("organisations", org_id)
        merged = {k: ({**org.get(k, {}), **v} if isinstance(v, dict) else v) for k, v in clean.items()}
        tx.update("organisations", org_id, merged, action="organisation.profile", summary="Organisation profile changed")
        return tx.get("organisations", org_id)


async def core_panel() -> Rec:
    store = get_store()
    cases = [c for c in await store.read("cases") if c.get("coreRef")]
    policies = [p for p in await store.read("policies") if p.get("dmvicRef") or p.get("coreRef")]
    claims = [c for c in await store.read("claims") if c.get("coreRef")]
    receipts = [p for p in await store.read("payments") if p.get("status") == "confirmed" and p.get("receiptNo")]
    cfg = (await store.read("config")).get("demo", {})

    def recent(rows: list[Rec], key: str, f) -> list[Rec]:  # noqa: ANN001
        return [f(r) for r in sorted(rows, key=lambda r: r.get(key) or "", reverse=True)[:6]]

    return {"settings": {k: cfg.get(k) for k in ("simulateCoreLatencyMs", "injectCoreErrorRate", "simulateGatewayLatencyMs", "stepFloorMs")},
            "counts": {"submissions": len(cases), "certificates": len(policies), "claims": len(claims), "receipts": len(receipts)},
            "submissions": recent(cases, "updatedAt", lambda c: {"ref": c["coreRef"], "id": c["id"], "status": c["status"], "at": c.get("updatedAt")}),
            "certificates": recent(policies, "issuedAt", lambda p: {"ref": p.get("dmvicRef") or p.get("coreRef"), "id": p["id"], "status": p["status"], "at": p.get("issuedAt")}),
            "claims": recent(claims, "updatedAt", lambda c: {"ref": c["coreRef"], "id": c["id"], "status": c["status"], "at": c.get("updatedAt")}),
            "receipts": recent(receipts, "confirmedAt", lambda p: {"ref": p["receiptNo"], "id": p["id"], "status": p.get("reconciliation", {}).get("status"), "at": p.get("confirmedAt")})}
