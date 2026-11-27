"""Document → fields + confidence (docs/04 §4).

Per document: a schema-constrained Gemini call (cached per document so Retry only re-reads what
failed), turned into canonical field records. Then merge across documents (highest confidence
wins), cross-check (Gemini, validated against the rationale contract, with a rules-based
fallback), overall confidence, and the mapping onto the case record.

If Vertex is unavailable the deterministic fallback extractor runs and everything it produces is
labelled `source: "fallback"` at confidence 0.55 — never silently passed off as AI.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from app.ai import field_sets as fs
from app.ai import prompt_loader
from app.ai.context import load_rules
from app.ai.gemini import AiUnavailable, run_prompt
from app.ai.validators import RationaleError, collect_numbers, validate_rationale
from app.config import settings
from app.services import document_service

log = logging.getLogger("apa.extraction")
Rec = dict[str, Any]

FALLBACK_CONFIDENCE = 0.55
# Some shipped prompt files budget fewer output tokens than a full document needs (the KRA certificate's
# obligations list overran 1536), which costs a truncated attempt. Raise the floor in code, never in the file.
EXTRACT_MIN_TOKENS = 4096
GROUP_ORDER = ["customer", "vehicle", "plan", "cover", "drivers", "health", "beneficiaries", "history", "medical", "premium",
               "declaration"]
KNOWN_CATEGORIES = set(fs.CATEGORY_LABEL)
_REG = re.compile(r"\bK[A-Z]{2}\s?\d{3}[A-Z]\b")

META_KEYS = ("overallLegibility", "isHandwritten", "isPhotograph", "extractionNotes", "documentIssue", "blankSections",
             "fieldsNotPresent", "fieldsNotVisible", "ambiguousCharacters", "imageIssues", "arithmeticCheck", "checks",
             "typeMismatch", "formatValid", "formatIssue", "layoutDescription", "documentType", "detectedType")


@dataclass
class DocExtraction:
    doc_id: str
    doc_type: str
    source: str                                   # vertex | cached | fallback | skipped
    fields: list[Rec] = field(default_factory=list)
    meta: Rec = field(default_factory=dict)
    record_id: str | None = None
    latency_ms: int = 0
    model: str | None = None
    tokens: dict[str, int] = field(default_factory=dict)
    error: tuple[str, str] | None = None          # why we fell back


# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------

_KEYWORDS: list[tuple[str, set[str]]] = [
    ("life_renewal_form", {"renewal", "premium", "notice"}),
    ("life_proposal_form", {"life", "proposal", "application"}),
    ("medical_report", {"medical", "doctor", "exam", "examination", "health"}),
    ("beneficiary_form", {"beneficiary", "beneficiaries", "nominee", "nomination"}),
    ("bank_mandate", {"mandate", "standing", "debit"}),
    ("income_proof", {"payslip", "payslips", "salary", "wage", "payroll"}),
    ("birth_certificate", {"birth", "certificate", "birthcert"}),
    ("address_proof", {"address", "electricity", "kplc", "utility", "bill", "water"}),
    ("purchase_bill", {"purchase", "invoice", "receipt", "sale", "dealer"}),
    ("commercial_permit", {"permit", "fitness", "psv", "operating"}),
    ("kra_pin", {"kra", "pin", "itax", "pan"}),
    ("logbook", {"logbook", "logbooks", "log", "ntsa", "registration"}),
    ("national_id", {"id", "national", "nationalid", "idcard", "aadhaar", "aadhar", "passport"}),
    ("proposal_form", {"proposal", "form"}),
    ("risk_note", {"risk", "riskote", "note"}),
    ("valuation", {"valuation", "valuer", "valuers"}),
    ("anti_theft", {"tracker", "cartrack", "ctrack", "antitheft"}),
    ("police_abstract", {"police", "abstract", "ob"}),
    ("repair_quotation", {"quotation", "quote", "estimate"}),
    ("driving_licence", {"licence", "license", "dl", "driving"}),
    ("damage_photo", {"damage", "damaged", "photo", "crash"}),
]


_LIFE_ONLY = {"life_proposal_form", "life_renewal_form", "medical_report", "beneficiary_form", "bank_mandate",
              "birth_certificate", "income_proof"}
_MOTOR_ONLY = {"proposal_form", "risk_note", "logbook", "valuation", "anti_theft", "police_abstract", "repair_quotation",
               "driving_licence", "damage_photo", "purchase_bill", "commercial_permit"}


def classify_fallback(filename: str, product: str = "MOTOR_PRIVATE") -> Rec:
    """Last-resort guess from the file name: the category whose keywords match most (ties go to the
    more specific, earlier entry). Labelled `fallback` and capped at 0.5 confidence. Only categories
    that belong to the product (or are shared, like the KRA PIN and the national ID) are considered."""
    tokens = set(re.split(r"[^a-z0-9]+", filename.lower()))
    best, hits = "other", 0
    banned = _MOTOR_ONLY if product == "LIFE" else _LIFE_ONLY
    for cat, kw in _KEYWORDS:
        if cat in banned:
            continue
        n = len(tokens & kw)
        if n > hits:
            best, hits = cat, n
    return {"category": best, "confidence": 0.5 if best != "other" else 0.2, "legibility": None, "isHandwritten": None,
            "isPhotograph": None, "reasoning": "Guessed from the file name: AI classification was unavailable.",
            "filenameConflict": None, "completenessIssue": None, "documentIssue": None, "isMultiDocument": False,
            "segments": [], "source": "fallback", "recordId": None, "latencyMs": 0}


async def classify_document(doc: Rec, business_type: str, product: str = "MOTOR_PRIVATE") -> Rec:
    """Gemini classification. Raises AiUnavailable; the caller decides whether to fall back."""
    parts, _ = await document_service.gemini_input(doc)
    r = await run_prompt(
        "classify_document_life" if product == "LIFE" else "classify_document", variables={"filename": doc["originalFilename"], "businessType": business_type}, parts=parts,
        entity_type="document", entity_id=doc["id"],
        input_summary={"documentId": doc["id"], "mimeType": doc["mimeType"], "pages": doc["pageCount"], "sizeBytes": doc["sizeBytes"]},
        summarise_result=lambda d: {k: d[k] for k in ("category", "confidence", "legibility", "isMultiDocument")})
    d = r.data
    cat = d["category"] if d["category"] in KNOWN_CATEGORIES else "other"
    return {"category": cat, "confidence": max(0.0, min(1.0, float(d["confidence"]))), "legibility": d["legibility"],
            "isHandwritten": d["isHandwritten"], "isPhotograph": d["isPhotograph"], "reasoning": d["reasoning"],
            "filenameConflict": d["filenameConflict"], "completenessIssue": d["completenessIssue"],
            "documentIssue": d["documentIssue"], "isMultiDocument": d["isMultiDocument"],
            "segments": [s for s in d["segments"] if s["category"] in KNOWN_CATEGORIES] if d["isMultiDocument"] else [],
            "source": "vertex", "recordId": r.record_id, "latencyMs": r.latency_ms}


# ---------------------------------------------------------------------------
# Field records
# ---------------------------------------------------------------------------

def _box(b: list[int] | None) -> list[int] | None:
    if not b or len(b) != 4 or not all(isinstance(x, (int, float)) for x in b):
        return None
    y0, x0, y1, x1 = (int(max(0, min(1000, x))) for x in b)
    return [y0, x0, y1, x1] if y1 > y0 and x1 > x0 else None


def _record(d: fs.FieldDef, value: Any, rf: Rec | None, doc: Rec, doc_type: str, source: str, raw_path: str,
            confidence: float | None = None) -> Rec:
    conf = confidence if confidence is not None else (float(rf["confidence"]) if rf else FALLBACK_CONFIDENCE)
    return {"path": d.path, "label": d.label, "group": d.group, "kind": d.kind, "value": value,
            "confidence": round(max(0.0, min(1.0, conf)), 4), "documentId": doc["id"], "docType": doc_type,
            "sourcePage": (rf or {}).get("sourcePage"), "verbatim": (rf or {}).get("verbatim"), "box": _box((rf or {}).get("box")),
            "originalValue": value, "corrected": False, "correctedBy": None, "source": source, "rawPath": raw_path}


def build_field_records(doc: Rec, doc_type: str, raw_fields: list[Rec], source: str) -> list[Rec]:
    out: list[Rec] = []
    for rf in raw_fields:
        if rf["value"] in (None, ""):
            continue                                   # absent: null at confidence 0 — not listed
        d, special = fs.resolve_def(doc_type, rf["path"])
        value = fs.coerce(rf["value"], d.kind)
        if isinstance(value, str) and d.kind == "str" and value.lower() in ("true", "false"):
            value = value.lower() == "true"
        if special == "@makeModel":
            make, model = fs.split_make_model(str(value))
            for path, v in (("vehicle.make", make), ("vehicle.model", model)):
                if v:
                    out.append(_record(fs.CANON[path], v, rf, doc, doc_type, source, rf["path"]))
            continue
        out.append(_record(d, value, rf, doc, doc_type, source, rf["path"]))
    return out


# ---------------------------------------------------------------------------
# Per-document extraction (cached) and the labelled fallback
# ---------------------------------------------------------------------------

def _cache_file(doc: Rec, prompt_id: str, version: str):
    return settings.data_path / "_raw" / f"doc_{doc['id']}.{prompt_id}.{version}.json"


async def _read_cache(doc: Rec, prompt_id: str, version: str) -> Rec | None:
    p = _cache_file(doc, prompt_id, version)
    if not p.exists():
        return None
    try:
        return json.loads(await asyncio.to_thread(p.read_text, "utf-8"))
    except (OSError, ValueError):
        return None


async def _write_cache(doc: Rec, prompt_id: str, version: str, payload: Rec) -> None:
    def _w() -> None:
        p = _cache_file(doc, prompt_id, version)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    await asyncio.to_thread(_w)


async def extract_one(doc: Rec, org: Rec | None, *, force: bool = False) -> DocExtraction:
    """Read one document with Gemini. Raises AiUnavailable on failure (caller falls back or stops)."""
    cat = doc.get("classifiedAs") or "other"
    prompt_id = fs.EXTRACTOR.get(cat)
    if not prompt_id:
        return DocExtraction(doc["id"], cat, "skipped")
    prompt = prompt_loader.load(prompt_id)
    if not force:
        cached = await _read_cache(doc, prompt_id, prompt.version)
        if cached:
            return DocExtraction(doc["id"], cat, "cached", cached["fields"], cached["meta"], cached.get("recordId"),
                                 cached.get("latencyMs", 0), cached.get("model"), cached.get("tokens", {}))
    parts, _ = await document_service.gemini_input(doc)
    variables: Rec = {"filename": doc["originalFilename"]}
    if prompt_id in ("extract_identity", "extract_life_proposal", "extract_supporting_document"):
        variables["expectedType"] = cat
    if prompt_id == "extract_risk_note":
        variables["brokerName"] = (org or {}).get("name", "the broker")
    r = await run_prompt(
        prompt_id, variables=variables, parts=parts, entity_type="document", entity_id=doc["id"],
        min_output_tokens=EXTRACT_MIN_TOKENS,
        input_summary={"documentId": doc["id"], "category": cat, "mimeType": doc["mimeType"], "pages": doc["pageCount"],
                       "sizeBytes": doc["sizeBytes"]},
        summarise_result=lambda d: {"fieldCount": len(d["fields"]), "legibility": d.get("overallLegibility"),
                                    "documentIssue": d.get("documentIssue")})
    fields = build_field_records(doc, cat, r.data["fields"], "vertex")
    meta = {k: r.data[k] for k in META_KEYS if k in r.data}
    await _write_cache(doc, prompt_id, prompt.version, {"fields": fields, "meta": meta, "recordId": r.record_id,
                                                         "latencyMs": r.latency_ms, "model": r.model, "tokens": r.tokens})
    return DocExtraction(doc["id"], cat, "vertex", fields, meta, r.record_id, r.latency_ms, r.model, r.tokens)


def fallback_extract(doc: Rec, case: Rec, customer: Rec | None, error: tuple[str, str] | None = None) -> DocExtraction:
    """Deterministic stub: whatever the case record and the file name already tell us, every field at 0.55."""
    cat = doc.get("classifiedAs") or "other"
    v = case.get("vehicle") or {}
    cover = case.get("requestedCover") or {}
    cust = customer or {}
    m = _REG.search(doc["originalFilename"].upper().replace("_", " "))
    reg = (re.sub(r"\s", "", m.group(0))[:3] + " " + re.sub(r"\s", "", m.group(0))[3:]) if m else v.get("registrationNo")
    cust_fields = {"insured.fullName": cust.get("fullName"), "insured.kraPin": cust.get("kraPin"),
                   "insured.nationalId": cust.get("nationalId"), "insured.phone": cust.get("phone"),
                   "insured.email": cust.get("email"), "insured.dateOfBirth": cust.get("dateOfBirth")}
    veh_fields = {"vehicle.registrationNo": reg, "vehicle.make": v.get("make"), "vehicle.model": v.get("model"),
                  "vehicle.bodyType": v.get("bodyType"), "vehicle.chassisNo": v.get("chassisNo"),
                  "vehicle.engineNo": v.get("engineNo"), "vehicle.yearOfManufacture": v.get("yearOfManufacture")}
    cover_fields = {"cover.type": cover.get("type"), "cover.sumInsured": cover.get("sumInsured"),
                    "cover.periodFrom": cover.get("periodFrom"), "cover.periodTo": cover.get("periodTo")}
    life = case.get("life") or {}
    life_fields = {"life.planType": life.get("planType"), "life.sumAssured": life.get("sumAssured"),
                   "life.termYears": life.get("termYears"), "life.premiumFrequency": life.get("premiumFrequency")}
    wanted: dict[str, Any]
    if cat in ("life_proposal_form", "life_renewal_form"):
        wanted = {**cust_fields, **life_fields}
    elif cat == "medical_report":
        wanted = {"insured.fullName": cust.get("fullName"), "insured.dateOfBirth": cust.get("dateOfBirth")}
    elif cat == "logbook":
        wanted = {**veh_fields, "vehicle.ownerName": cust.get("fullName")}
    elif cat == "kra_pin":
        wanted = {k: cust_fields[k] for k in ("insured.kraPin", "insured.fullName")}
    elif cat in ("driving_licence", "birth_certificate", "address_proof", "income_proof"):
        wanted = {"insured.fullName": cust.get("fullName")}
        if cat != "address_proof" and cat != "income_proof":
            wanted["insured.dateOfBirth"] = cust.get("dateOfBirth")
    elif cat == "purchase_bill":
        wanted = {"vehicle.registrationNo": reg, "vehicle.chassisNo": v.get("chassisNo")}
    elif cat == "commercial_permit":
        wanted = {"vehicle.registrationNo": reg}
    elif cat == "national_id":
        wanted = {k: cust_fields[k] for k in ("insured.nationalId", "insured.fullName", "insured.dateOfBirth")}
    elif cat in ("proposal_form", "risk_note"):
        wanted = {**cust_fields, **veh_fields, **cover_fields}
    elif cat == "valuation":
        wanted = {"vehicle.registrationNo": reg, "valuation.marketValue": v.get("estimatedValue")}
    else:
        wanted = {}
    fields = []
    for path, value in wanted.items():
        if value in (None, ""):
            continue
        fields.append(_record(fs.CANON[path], value, None, doc, cat, "fallback", path))
    note = ("Extracted in fallback mode: AI extraction was unavailable. These are placeholders taken from the "
            "case record and the file name. Check every field.")
    return DocExtraction(doc["id"], cat, "fallback", fields, {"extractionNotes": [note], "overallLegibility": None}, error=error)


# ---------------------------------------------------------------------------
# Merge
# ---------------------------------------------------------------------------

def intake_values(case: Rec) -> dict[str, Any]:
    """What the applicant declared before any document was read (vehicle class, cover, sum insured, period; plan and sum assured)."""
    v, cover, life = case.get("vehicle") or {}, case.get("requestedCover") or {}, case.get("life") or {}
    raw = {"vehicle.vehicleType": v.get("vehicleType"), "cover.type": cover.get("type"), "cover.sumInsured": cover.get("sumInsured"),
           "cover.periodFrom": cover.get("periodFrom"), "cover.periodTo": cover.get("periodTo"),
           "life.planType": life.get("planType"), "life.sumAssured": life.get("sumAssured"),
           "life.termYears": life.get("termYears"), "life.premiumFrequency": life.get("premiumFrequency")}
    if case.get("product") == "LIFE":
        raw = {k: x for k, x in raw.items() if k.startswith("life.")}
    else:
        raw = {k: x for k, x in raw.items() if not k.startswith("life.")}
    return {k: x for k, x in raw.items() if x not in (None, "")}


def add_intake_fields(merged: list[Rec], case: Rec) -> list[Rec]:
    """Add what the applicant told us as fields in their own right (source `intake`, certain, no document), unless a document already
    supplied that field. A person typed them, so they never need the low-confidence review."""
    intake = intake_values(case)
    # A stand-in the fallback extractor made from the case record gives way to the applicant's own answer.
    out = [f for f in merged if not (f["path"] in intake and f.get("source") == "fallback")]
    have = {f["path"] for f in out if f.get("value") not in (None, "")}
    for path, value in intake.items():
        if path in have or path not in fs.CANON:
            continue
        d = fs.CANON[path]
        out.append({"path": d.path, "label": d.label, "group": d.group, "kind": d.kind, "value": fs.coerce(str(value), d.kind) if d.kind != "enum" else value,
                    "confidence": 1.0, "documentId": None, "docType": "intake", "sourcePage": None, "verbatim": None, "box": None,
                    "originalValue": value, "corrected": False, "correctedBy": None, "confirmed": True, "source": "intake", "rawPath": path})
    return out


def merge_fields(extractions: list[DocExtraction]) -> list[Rec]:
    by_path: dict[str, list[Rec]] = {}
    for ex in extractions:
        for f in ex.fields:
            by_path.setdefault(f["path"], []).append(f)
    merged: list[Rec] = []
    for cands in by_path.values():
        win = max(cands, key=lambda f: f["confidence"])
        rec = dict(win)
        rec["sources"] = [{"documentId": c["documentId"], "docType": c["docType"], "value": c["value"], "confidence": c["confidence"],
                           "verbatim": c["verbatim"], "box": c["box"], "sourcePage": c["sourcePage"]} for c in cands]
        rec["needsConfirmation"] = False
        rec["resolution"] = None
        merged.append(rec)
    canon_order = {p: i for i, p in enumerate(fs.CANON)}
    merged.sort(key=lambda f: (GROUP_ORDER.index(f["group"]) if f["group"] in GROUP_ORDER else 99,
                               canon_order.get(f["path"], 10_000), f["path"]))
    return merged


# ---------------------------------------------------------------------------
# Cross-check
# ---------------------------------------------------------------------------

def cross_candidates(extractions: list[DocExtraction]) -> dict[str, list[Rec]]:
    out: dict[str, list[Rec]] = {}
    # Fallback values are copied from the case record, not read from the document: comparing them would
    # manufacture agreement, so they never take part.
    extractions = [x for x in extractions if x.source != "fallback"]
    for name, paths in fs.CROSS_FIELDS.items():
        cands: list[Rec] = []
        for ex in extractions:
            by = {f["path"]: f for f in ex.fields}
            if name == "makeModel":
                mk, md = by.get("vehicle.make"), by.get("vehicle.model")
                if mk:
                    value = f"{mk['value']} {md['value'] if md else ''}".strip()
                    cands.append({"documentId": ex.doc_id, "documentType": ex.doc_type, "value": value,
                                  "confidence": min(mk["confidence"], md["confidence"]) if md else mk["confidence"],
                                  "verbatim": mk.get("verbatim")})
                continue
            for p in paths:
                f = by.get(p)
                if f is not None and f["value"] is not None:
                    cands.append({"documentId": ex.doc_id, "documentType": ex.doc_type, "value": str(f["value"]),
                                  "confidence": f["confidence"], "verbatim": f.get("verbatim")})
                    break
        if cands:
            out[name] = cands
    return out


_SEVERITY = ["identical", "formatting", "name_order", "transcription", "substantive"]


def rules_cross_check(cands: dict[str, list[Rec]], missing_docs: list[str]) -> Rec:
    """Deterministic reconciliation used when the model is unavailable or its answer failed validation."""
    fields: list[Rec] = []
    blockers: list[str] = []
    for name, cs in cands.items():
        order = fs.AUTHORITY.get(name, [])
        ref = next((c for t in order for c in sorted(cs, key=lambda c: -c["confidence"]) if c["documentType"] == t),
                   max(cs, key=lambda c: c["confidence"]))
        status = "identical" if len(cs) > 1 else "missing"        # "missing": stated by one source only
        for c in cs:
            if c is ref:
                continue
            s = fs.classify_difference(name, ref["value"], c["value"])
            s = "identical" if s == "missing" else s
            if _SEVERITY.index(s) > _SEVERITY.index(status):
                status = s
        outranked = any(c["confidence"] - ref["confidence"] > 0.15 for c in cs if c is not ref)
        needs = status in ("transcription", "substantive") or (len(cs) > 1 and outranked and status != "identical")
        label = fs.CANON[fs.CROSS_CANON[name]].label.lower()
        reason = {
            "identical": f"All sources agree on the {label}.",
            "missing": f"Only the {ref['documentType'].replace('_', ' ')} states the {label}, so there is nothing to compare it with.",
            "formatting": f"The sources differ only in how the {label} is written; the value is the same.",
            "name_order": "The same name is written in a different order; the legal name's order is used.",
            "transcription": (f"The sources differ by a look-alike character (such as 8 and B) in the {label}. The "
                              f"{ref['documentType'].replace('_', ' ')} is taken as authoritative. Confirm against the source image."),
            "substantive": (f"The sources disagree on the {label}. This is not resolved automatically: check which "
                            f"document is right."),
        }[status]
        if status == "substantive":
            blockers.append(f"The {label} differs between documents: " + "; ".join(
                f"{c['documentType'].replace('_', ' ')} says {c['value']}" for c in cs) + ".")
        fields.append({"field": name, "status": status, "resolvedValue": ref["value"], "resolvedFrom": ref["documentId"],
                       "resolvedFromType": ref["documentType"], "requiresHumanConfirmation": needs, "candidates": cs,
                       "reasoning": reason, "ruleIds": []})
    return {"fields": fields, "summary": _summary(fields), "blockers": blockers, "missingRequiredDocuments": missing_docs,
            "rationale": [], "source": "rules", "rationaleStatus": "unverified", "recordId": None}


def _summary(fields: list[Rec]) -> Rec:
    return {"fieldsChecked": len(fields), "identical": sum(f["status"] == "identical" for f in fields),
            "autoResolved": sum(f["status"] in ("formatting", "name_order", "missing") for f in fields),
            "needingConfirmation": sum(bool(f["requiresHumanConfirmation"]) for f in fields),
            "substantiveConflicts": sum(f["status"] == "substantive" for f in fields)}


async def cross_check(cands: dict[str, list[Rec]], case: Rec, checklist: list[Rec], docs_present: list[str]) -> Rec:
    """Reconcile the same fact across documents.

    The deterministic comparison runs first for every field. Gemini is then asked to *judge* only
    the fields where judgement is needed — a look-alike character (8/B), a substantive conflict, or
    source precedence pulling against confidence. Fields every document agrees on need no model:
    they keep their rules-based entry, and the result says which fields the model judged.
    """
    missing = [c["key"] for c in checklist if c["required"] and c["status"] == "missing"]
    base = rules_cross_check(cands, missing)
    judge = [f["field"] for f in base["fields"] if f["status"] in ("transcription", "substantive") or f["requiresHumanConfirmation"]]
    base["judged"] = []
    if not judge:
        base["rationaleStatus"] = "n/a"
        return base
    payload = {k: cands[k] for k in judge}
    _, rules = await load_rules(None, case.get("product", "MOTOR_PRIVATE"))
    allowed = collect_numbers(payload, [r.get("statement", "") + json.dumps(r.get("basis", {})) for r in rules])

    def validator(data: Rec, pack_ids: list[str]) -> None:
        valid = set(pack_ids)
        validate_rationale(data["rationale"], valid_rule_ids=valid, allowed_numbers=allowed, rules_required=True)
        for f in data["fields"]:
            bad = [i for i in f["ruleIds"] if i not in valid]
            if bad:
                raise RationaleError(f"field '{f['field']}' cites unknown rule id(s) {bad}")

    try:
        r = await run_prompt(
            "cross_check_fields", variables={"extractions": payload}, entity_type="case", entity_id=case["id"],
            case_facts={"product": case.get("product", "MOTOR_PRIVATE"), "businessType": case["businessType"], "documentsPresent": docs_present,
                        "documentsRequired": [c["key"] for c in checklist if c["required"]]},
            absent_facts=[f"{k} document (required, not supplied)" for k in missing],
            input_summary={"fields": judge, "documents": docs_present}, validator=validator,
            # Thinking tokens count against the output budget, so leave room for them.
            min_output_tokens=min(24576, 6144 + 2048 * len(judge)),
            summarise_result=lambda d: {"summary": d["summary"], "blockers": d["blockers"]})
    except AiUnavailable as e:
        log.warning("cross-check unavailable (%s): using rules", e.code)
        base["error"] = {"code": e.code, "message": e.message}
        base["rationaleStatus"] = "unverified"
        return base
    if r.rationale_status == "unverified":
        log.warning("cross-check rationale unverified: using rules")
        base["rationaleStatus"] = "unverified"
        return base
    data = r.data
    judged = {f["field"]: f for f in data["fields"] if f["field"] in payload}
    fields = [judged.get(f["field"], f) for f in base["fields"]]
    blockers = list(dict.fromkeys([*data["blockers"], *(b for b in base["blockers"] if not any(k in judged for k in payload))]))
    return {"fields": fields, "summary": _summary(fields), "blockers": blockers,
            "missingRequiredDocuments": data["missingRequiredDocuments"] or missing, "rationale": data["rationale"],
            "source": "vertex", "judged": sorted(judged), "rationaleStatus": r.rationale_status, "recordId": r.record_id,
            "model": r.model, "latencyMs": r.latency_ms}


def apply_cross_check(fields: list[Rec], cross: Rec) -> list[Rec]:
    """Write the reconciliation back onto the merged fields; return the mismatches a human must confirm."""
    by = {f["path"]: f for f in fields}
    mismatches: list[Rec] = []
    for cf in cross["fields"]:
        name = cf["field"]
        canon = fs.CROSS_CANON.get(name)
        f = by.get(canon) if canon else None
        status = cf["status"]
        needs = bool(cf["requiresHumanConfirmation"]) or status in ("transcription", "substantive")
        if f is not None:
            f["resolution"] = {"status": status, "reasoning": cf["reasoning"], "ruleIds": cf["ruleIds"],
                               "resolvedFrom": cf["resolvedFrom"], "resolvedFromType": cf["resolvedFromType"],
                               "requiresHumanConfirmation": needs}
            apply_value = name != "makeModel" and cf["resolvedValue"] not in (None, "") and status != "substantive"
            if apply_value:
                src = next((s for s in f["sources"] if s["documentId"] == cf["resolvedFrom"]), None)
                f["value"] = fs.coerce(cf["resolvedValue"], f["kind"])
                if src:
                    f.update(documentId=src["documentId"], docType=src["docType"], confidence=src["confidence"],
                             verbatim=src["verbatim"], box=src["box"], sourcePage=src["sourcePage"])
            f["needsConfirmation"] = needs
        if needs and canon:
            mismatches.append({
                "field": canon, "crossField": name, "label": fs.CANON[canon].label if name != "makeModel" else "Make and model",
                "status": status, "values": [{"documentId": c["documentId"], "docType": c["documentType"], "value": c["value"],
                                              "confidence": c["confidence"], "verbatim": c["verbatim"]} for c in cf["candidates"]],
                "suggestedValue": cf["resolvedValue"], "suggestedFrom": cf["resolvedFrom"], "reasoning": cf["reasoning"],
                "ruleIds": cf["ruleIds"], "requiresHumanConfirmation": True, "resolved": False, "resolvedValue": None})
    return mismatches


# ---------------------------------------------------------------------------
# Onto the case record
# ---------------------------------------------------------------------------

_VEHICLE_MAP = {"registrationNo": "vehicle.registrationNo", "make": "vehicle.make", "model": "vehicle.model",
                "bodyType": "vehicle.bodyType", "engineNo": "vehicle.engineNo", "chassisNo": "vehicle.chassisNo",
                "yearOfManufacture": "vehicle.yearOfManufacture", "cubicCapacity": "vehicle.cubicCapacity",
                "seatingCapacity": "vehicle.seatingCapacity", "antiTheftDevice": "vehicle.antiTheftDevice",
                "overnightParking": "vehicle.overnightParking", "financierInterest": "vehicle.financierInterest",
                "isLeftHandDrive": "vehicle.isLeftHandDrive"}
_EXTRAS = {"extraBenefits.zeroDepreciation": "zero_dep", "extraBenefits.engineProtection": "engine_protect",
           "extraBenefits.roadsideAssistance": "rsa", "extraBenefits.consumables": "consumables", "extraBenefits.returnToInvoice": "return_to_invoice"}


def case_patch(case: Rec, fields: list[Rec]) -> Rec:
    """Header fields of the case from the merged extraction (never overwrites with a missing value)."""
    vals = {f["path"]: f["value"] for f in fields if f["value"] is not None}
    if case.get("product") == "LIFE":
        life = dict(case.get("life") or {})
        for key in ("planType", "sumAssured", "termYears", "premiumFrequency", "commencementDate", "heightCm", "weightKg", "smoker"):
            if f"life.{key}" in vals:
                life[key] = vals[f"life.{key}"]
        idx = sorted({int(m.group(1)) for p in vals if (m := re.match(r"beneficiaries\.(\d+)\.", p))})
        if idx:
            life["beneficiaries"] = [{"fullName": vals.get(f"beneficiaries.{i}.fullName"), "relationship": vals.get(f"beneficiaries.{i}.relationship"),
                                     "share": vals.get(f"beneficiaries.{i}.share")} for i in idx]
        cover = dict(case.get("requestedCover") or {})
        for key, src in (("type", "planType"), ("sumInsured", "sumAssured"), ("periodFrom", "commencementDate")):
            if src in life:
                cover[key] = life[src]
        return {"life": life, "requestedCover": cover}
    vehicle = dict(case.get("vehicle") or {})
    for key, path in _VEHICLE_MAP.items():
        if path in vals:
            vehicle[key] = vals[path]
    if "cover.sumInsured" in vals:
        vehicle["estimatedValue"] = vals["cover.sumInsured"]
    cover = dict(case.get("requestedCover") or {})
    for key in ("type", "periodFrom", "periodTo", "sumInsured"):
        if f"cover.{key}" in vals:
            cover[key] = vals[f"cover.{key}"]
    extras = [e for p, e in _EXTRAS.items() if vals.get(p) is True]
    if extras:
        cover["extras"] = sorted(set(cover.get("extras") or []) | set(extras))
    drivers: list[Rec] = []
    idx = sorted({int(m.group(1)) for p in vals if (m := re.match(r"drivers\.(\d+)\.", p))})
    for i in idx:
        g = lambda k, i=i: vals.get(f"drivers.{i}.{k}")  # noqa: E731
        drivers.append({"name": g("name"), "age": g("age"), "occupation": g("occupation"),
                        "licenceIssueDate": g("licenceIssueDate"), "licenceType": g("licenceType"),
                        "convictionsLast5Years": bool(g("convictionsLastFiveYears"))})
    patch: Rec = {"vehicle": vehicle, "requestedCover": cover}
    if drivers:
        patch["drivers"] = drivers
    return patch


# ---------------------------------------------------------------------------
# Batch extraction with per-document hooks
# ---------------------------------------------------------------------------

@dataclass
class Hooks:
    start: Callable[[Rec], Awaitable[None]]
    done: Callable[[Rec, DocExtraction], Awaitable[None]]


async def extract_all(docs: list[Rec], case: Rec, customer: Rec | None, org: Rec | None, *, force: bool, mode: str,
                      hooks: Hooks) -> tuple[list[DocExtraction], list[tuple[Rec, AiUnavailable]]]:
    """Read every document concurrently. mode='fallback': a failed document is extracted by the labelled stub.
    mode='stop': failures are returned so the caller can fail the step recoverably."""
    failures: list[tuple[Rec, AiUnavailable]] = []

    async def one(doc: Rec) -> DocExtraction | None:
        await hooks.start(doc)
        try:
            ex = await extract_one(doc, org, force=force)
        except AiUnavailable as e:
            if mode == "stop":
                failures.append((doc, e))
                return None
            ex = fallback_extract(doc, case, customer, (e.code, e.message))
        await hooks.done(doc, ex)
        return ex

    results = await asyncio.gather(*(one(d) for d in docs))
    return [r for r in results if r is not None], failures
