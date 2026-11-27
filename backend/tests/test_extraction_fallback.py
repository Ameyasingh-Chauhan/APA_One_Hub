"""With Vertex unavailable, classification and extraction still produce a usable field set,
clearly labelled `fallback` (CLAUDE.md non-negotiable 3): never a crash, never passed off as AI."""

from __future__ import annotations

from app.ai import extraction
from app.config import settings
from tests.conftest import wait_run


def test_vertex_is_disabled_in_tests():
    assert settings.vertex_enabled is False


def test_end_to_end_fallback_extraction(client, broker, new_case, upload):
    cid = new_case("CUS-1001")
    for name in ("logbook_KDJ483S.png", "kra_pin_certificate.png", "national_id.png", "proposal_form.png"):
        upload(cid, name)
    # classification (WF-01) falls back to the file name and says so
    run = client.post(f"/api/cases/{cid}/documents/classify", json={}, headers=broker).json()["data"]
    done = wait_run(client, broker, run["requestId"])
    assert done["status"] == "completed"
    docs = client.get(f"/api/cases/{cid}", headers=broker).json()["data"]["documents"]
    assert {d["classifiedAs"] for d in docs} == {"logbook", "kra_pin", "national_id", "proposal_form"}
    assert all(d["classificationSource"] == "fallback" for d in docs)

    # extraction (WF-02): completes, every field labelled fallback at 0.55, case reaches OCR review
    started = client.post(f"/api/cases/{cid}/extract", json={}, headers=broker).json()["data"]
    assert [s["id"] for s in started["steps"]] == ["upload", "classify", "ocr", "extract", "cross_check", "validate", "score"]
    done = wait_run(client, broker, started["requestId"])
    assert done["status"] == "completed", done.get("error")
    assert done["result"]["source"] == "fallback" and len(done["result"]["fallbackDocuments"]) == 4
    ex = client.get(f"/api/cases/{cid}/extraction", headers=broker).json()["data"]
    assert ex["source"] == "fallback" and ex["fields"]
    read = [f for f in ex["fields"] if f["source"] != "intake"]       # what the applicant typed is certain; what was read is not
    assert {f["confidence"] for f in read} == {extraction.FALLBACK_CONFIDENCE}
    assert {f["source"] for f in read} == {"fallback"}
    assert {f["path"] for f in ex["fields"] if f["source"] == "intake"} >= {"vehicle.vehicleType", "cover.type", "cover.sumInsured"}
    assert ex["crossCheck"]["source"] == "skipped" and ex["mismatches"] == []      # nothing real to compare
    reg = next(f for f in ex["fields"] if f["path"] == "vehicle.registrationNo")
    assert reg["value"] == "KDJ 483S"                                   # recovered from the file name
    detail = client.get(f"/api/cases/{cid}", headers=broker).json()["data"]
    assert detail["case"]["status"] == "ocr_review"
    assert all(d["extractionStatus"] == "fallback" for d in detail["documents"])
    assert all("fallback mode" in d["extraction"]["notes"][0] for d in detail["documents"])


def test_fallback_never_invents_unknown_values():
    doc = {"id": "DOC-1", "originalFilename": "scan.png", "classifiedAs": "logbook"}
    ex = extraction.fallback_extract(doc, {"vehicle": {}, "requestedCover": {}}, None)
    assert ex.source == "fallback" and ex.fields == []                 # nothing known → nothing returned


def test_classify_fallback_from_filename():
    assert extraction.classify_fallback("My_LogBook_scan.jpg")["category"] == "logbook"
    assert extraction.classify_fallback("kra-pin.pdf")["category"] == "kra_pin"
    assert extraction.classify_fallback("IMG_0042.jpg")["category"] == "other"
    assert extraction.classify_fallback("IMG_0042.jpg")["source"] == "fallback"
