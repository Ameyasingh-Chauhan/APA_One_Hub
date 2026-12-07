"""Phase 5: pricing from the rule book (Motor and Life), the underwriter's pool and gate 4, maker-checker, the broker's final
quote (5a), the customer's decision (5b), the core push (WF-04), and the case message threads."""

from __future__ import annotations

from tests.conftest import LIFE_NEW, MOTOR_NEW  # noqa: F401

import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.ai import pricing_ai
from app.config import settings
from app.services import quote_service
from app.services import rating_rules as rr
from app.services import rating_service as rs
from app.store import json_store

Headers = dict[str, str]
POOL_CLEAN, POOL_HIGH, REVIEW, CHECKER, AMEYA_Q = "SUB-2026-004119", "SUB-2026-004118", "SUB-2026-004120", "SUB-2026-004121", "SUB-2026-004122"
OTHER_Q = "SUB-2026-004123"


def _post(c: TestClient, h: Headers, url: str, body: dict | None = None):
    return c.post(url, json=body or {}, headers=h)


def _decide(c: TestClient, h: Headers, case: str, stage: int, decision: str, **kw):
    if decision == "approve" and stage == 3:
        c.post(f"/api/cases/{case}/proposal/review", headers=h)     # the broker reviews the completed form first
    if decision == "approve" and stage == 4:
        c.post(f"/api/cases/{case}/quotes/generate", headers=h)     # the underwriter generates the quotes first
    return _post(c, h, f"/api/cases/{case}/gates/{stage}/decision", {"decision": decision, **kw})


def _case(c: TestClient, h: Headers, case: str) -> dict:
    return c.get(f"/api/cases/{case}", headers=h).json()["data"]


def _quotes(c: TestClient, h: Headers, case: str) -> list[dict]:
    return _case(c, h, case)["quotes"]


def _edit_file(name: str, fn) -> None:
    p = Path(settings.data_dir) / f"{name}.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    fn(data)
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    json_store.get_store().invalidate()


def _book_and_cfg() -> tuple[dict, dict]:
    seed = Path(__file__).resolve().parents[1] / "app" / "store" / "seed_assets" / "rules.json"
    from app.store.default_config import DEFAULT_CONFIG
    return json.loads(seed.read_text(encoding="utf-8")), DEFAULT_CONFIG


# ---------------------------------------------------------------------------
# Pricing
# ---------------------------------------------------------------------------

def test_rates_come_from_the_rule_book_so_editing_a_rule_moves_the_engine() -> None:
    book, cfg = _book_and_cfg()
    inp = rs.RatingInput("comprehensive", 750_000, ["zero_dep", "rsa"], [35], False, 2023, 2026, True, cubic_capacity=1197)
    base = rs.rate(rr.rating_config(book, cfg), inp)
    assert base["totalPayable"] == rs.rate(cfg, inp)["totalPayable"]            # the book and the defaults agree today
    for r in book["rules"]:
        if r["id"] == "MP-RATE-01":
            r["basis"]["odRates"]["four_wheeler"]["bands"][1]["rates"][0] = 0.04   # 1000-1500 cc, up to 5 years
    moved = rs.rate(rr.rating_config(book, cfg), inp)
    assert moved["basicPremium"] == 21_000 and moved["totalPayable"] > base["totalPayable"]   # 4% of the IDV of 5,25,000


def test_life_premium_is_rounded_line_by_line_and_adds_up() -> None:
    book, cfg = _book_and_cfg()
    rc = rr.rating_config(book, cfg)
    inp = rr.LifeRatingInput("term", 5_000_000, 34, "monthly", 20, smoker=True, bmi=31.0, riders=["accidental_death", "critical_illness"])
    b = rr.rate_life(rc, inp)
    assert b["basicPremium"] == 7_000                                               # 0.14% of 50,00,000, age band 30 to 39
    keys = {x["key"] for x in b["loadings"]}
    assert keys == {"smoker", "bmiHigh", "mode"}                                    # monthly adds the 5% frequency loading
    assert {x["key"] for x in b["levies"]} == {"gst"} and b["levies"][0]["rate"] == 0.18   # term life: GST 18%
    assert b["subtotal"] == b["basicPremium"] + sum(x["amount"] for x in b["loadings"]) + sum(x["amount"] for x in b["extras"])
    assert b["totalPayable"] == b["subtotal"] + sum(x["amount"] for x in b["levies"])
    assert b["commission"] + b["netToInsurer"] == b["totalPayable"]
    assert b["instalment"] == {"frequency": "monthly", "periodsPerYear": 12, "amount": round(b["totalPayable"] / 12)}
    assert all(x["ruleId"] for x in b["loadings"] + b["extras"] + b["levies"])


def test_life_limits_are_refused_with_the_rule_that_says_so() -> None:
    book, cfg = _book_and_cfg()
    rc = rr.rating_config(book, cfg)
    with pytest.raises(rr.RatingError) as e:
        rr.rate_life(rc, rr.LifeRatingInput("term", 1_000_000, 70))
    assert e.value.rule_id == "LF-UW-02"
    with pytest.raises(rr.RatingError):
        rr.rate_life(rc, rr.LifeRatingInput("term", 1_000_000, 60, term_years=20))   # matures past 75
    with pytest.raises(rr.RatingError) as e2:
        rr.rate_life(rc, rr.LifeRatingInput("term", 1_000_000, 40, uw_loading_rate=1.5))
    assert e2.value.rule_id == "ALL-UW-LOAD-01"


def test_life_quote_has_three_options_and_the_essential_one_is_cheaper() -> None:
    book, cfg = _book_and_cfg()
    opts = rr.build_life_options(rr.rating_config(book, cfg), rr.LifeRatingInput("whole_life", 4_000_000, 45, "annual"))
    assert [o["id"] for o in opts] == ["OPT-LF-A", "OPT-LF-B", "OPT-LF-C"] and opts[0]["recommended"]
    assert opts[2]["sumInsured"] == 2_400_000 and opts[2]["breakdown"]["totalPayable"] < opts[0]["breakdown"]["totalPayable"] < opts[1]["breakdown"]["totalPayable"]
    assert opts[1]["limits"]["accidentalDeath"] == 8_000_000 and "criticalIllnessWaiting" in opts[1]["excesses"]


def test_the_independent_premium_check_is_reconciled_in_code() -> None:
    book, cfg = _book_and_cfg()
    b = rs.rate(rr.rating_config(book, cfg), rs.RatingInput("own_damage", 900_000, [], [40], False, 2020, 2026, True, cubic_capacity=1497))
    eng = pricing_ai.engine_lines(b)
    ok = pricing_ai.reconcile({k: float(v) + 0.2 for k, v in eng.items()}, b)       # rounds to the rupee
    assert ok["status"] == "agreed" and not ok["disputed"]
    # a rupee's difference in GST, from rounding at a different point, is reported as rounding and not as a disagreement
    near = pricing_ai.reconcile({**eng, "leviesTotal": eng["leviesTotal"] - 1, "totalPayable": eng["totalPayable"] - 1, "netToInsurer": eng["netToInsurer"] - 1}, b)
    assert near["status"] == "agreed" and near["roundingOnly"] and not near["disputed"] and next(x for x in near["lines"] if x["line"] == "leviesTotal")["rounding"]
    # but a missed loading is not rounding, and a shilling off the *basic premium* is not excused either
    assert pricing_ai.reconcile({**eng, "basicPremium": eng["basicPremium"] + 1}, b)["status"] == "differs"
    bad = pricing_ai.reconcile({**eng, "loadingsTotal": eng["loadingsTotal"] + 750, "totalPayable": eng["totalPayable"] + 750}, b)
    assert bad["status"] == "differs" and set(bad["disputed"]) == {"loadingsTotal", "totalPayable"}
    assert next(x for x in bad["lines"] if x["line"] == "loadingsTotal")["difference"] == 750


def test_amendments_are_parsed_validated_and_need_a_reason() -> None:
    mods = [{"path": "loading", "after": 10, "reason": "Frequent night driving"}, {"path": "excess:ownDamage", "after": "10% of claim", "reason": "Older vehicle"},
            {"path": "clause:1", "after": "Tracker must stay active", "reason": "Condition of the theft excess"}]
    a = quote_service.amendments_from_mods(mods)
    assert a["loadingPct"] == 10 and a["excess"][0]["key"] == "ownDamage" and a["clauses"][0]["text"].startswith("Tracker")
    assert quote_service.is_amended(a) and not quote_service.is_amended(quote_service.amendments_from_mods([]))
    with pytest.raises(Exception):
        quote_service.amendments_from_mods([{"path": "loading", "after": 150, "reason": "x"}])
    # removing an amendment: the latest change for a path wins
    assert not quote_service.is_amended(quote_service.amendments_from_mods([*mods[:1], {"path": "loading", "after": None, "reason": "undone"}][:2]))


# ---------------------------------------------------------------------------
# The pool and gate 4
# ---------------------------------------------------------------------------

def test_the_pool_is_the_insurers_and_picking_up_assigns_the_case(client: TestClient, broker: Headers, underwriter: Headers) -> None:
    assert client.get("/api/underwriting/pool", headers=broker).status_code == 403
    pool = client.get("/api/underwriting/pool?view=pool&sort=value", headers=underwriter).json()["data"]
    ids = [i["id"] for i in pool["items"]]
    assert POOL_CLEAN in ids and POOL_HIGH in ids and REVIEW not in ids
    assert [i["value"] for i in pool["items"]] == sorted((i["value"] for i in pool["items"]), reverse=True)
    assert "High value" in next(i for i in pool["items"] if i["id"] == POOL_HIGH)["flags"]
    # nothing is decidable until it is picked up
    assert _decide(client, underwriter, POOL_CLEAN, 4, "approve").status_code == 409
    assert _post(client, broker, f"/api/cases/{POOL_CLEAN}/pickup").status_code == 403
    r = _post(client, underwriter, f"/api/cases/{POOL_CLEAN}/pickup")
    assert r.status_code == 200 and r.json()["data"]["status"] == "underwriting_review"
    c = _case(client, underwriter, POOL_CLEAN)["case"]
    assert c["assignedUnderwriterUserId"] == "USR-003" and c["gates"]["4"]["status"] == "pending"
    assert _post(client, underwriter, f"/api/cases/{POOL_CLEAN}/pickup").json()["data"].get("alreadyYours")
    mine = client.get("/api/underwriting/pool?view=mine", headers=underwriter).json()["data"]
    assert POOL_CLEAN in [i["id"] for i in mine["items"]]
    assert client.get("/api/underwriting/pool?view=all", headers=underwriter).json()["data"]["counts"]["pool"] >= 1


def test_the_underwriter_sees_the_tariff_price_and_the_signals(client: TestClient, underwriter: Headers) -> None:
    o = client.get(f"/api/cases/{REVIEW}/underwriting", headers=underwriter).json()["data"]
    assert o["preview"]["ok"] and len(o["preview"]["options"]) >= 2 and o["preview"]["ruleBookVersion"]
    assert {s["title"] for s in o["signals"]} >= {"Duplicate check"}
    assert o["thresholds"]["makerCheckerSumInsuredAbove"] == 2_500_000
    brief = client.post(f"/api/cases/{REVIEW}/risk-summary", headers=underwriter).json()["data"]
    assert brief["source"] == "fallback" and "limitationsOfThisAssessment" in brief            # no AI in tests: said so, plainly


def test_a_clean_acceptance_issues_the_quote_without_a_checker(client: TestClient, broker: Headers, underwriter: Headers) -> None:
    # The quotes are generated on request first; until then gate 4 cannot be approved.
    blocked = _post(client, underwriter, f"/api/cases/{POOL_CLEAN}/gates/4/decision", {"decision": "approve"}).json()
    assert blocked["error"]["code"] == "GATE_BLOCKED" and "Generate the quotes first" in blocked["error"]["message"]
    assert _post(client, broker, f"/api/cases/{POOL_CLEAN}/quotes/generate").status_code == 403
    g = _post(client, underwriter, f"/api/cases/{POOL_CLEAN}/quotes/generate").json()["data"]["draft"]
    assert len(g["options"]) >= 2 and g["generated"] and not g["stale"] and g["generatedByName"]
    r = _decide(client, underwriter, POOL_CLEAN, 4, "approve", comment="Standard terms")
    assert r.status_code == 200, r.text
    d = _case(client, underwriter, POOL_CLEAN)
    assert d["case"]["status"] == "quote_review" and d["case"]["gates"]["4"]["status"] == "approved"
    q = d["quotes"][-1]
    assert q["status"] == "issued" and len(q["options"]) >= 2 and q["makerChecker"]["required"] is False and q["ruleBookVersion"]
    assert [o["breakdown"]["totalPayable"] for o in q["options"]] == [o["breakdown"]["totalPayable"] for o in g["options"]]   # exactly what was generated
    assert all(o["breakdown"]["commission"] + o["breakdown"]["netToInsurer"] == o["breakdown"]["totalPayable"] for o in q["options"])
    notes = client.get("/api/notifications", headers=broker).json()["data"]["items"]
    assert any(n["relatedId"] == POOL_CLEAN and "issued a quote" in n["body"] for n in notes)


def test_broker_sends_the_quote_or_asks_for_a_requote(client: TestClient, broker: Headers, underwriter: Headers, customer: Headers) -> None:
    assert _decide(client, underwriter, POOL_CLEAN, 5, "approve").status_code == 403           # the insurer does not send the quote
    # asking for a re-quote needs a reason; it goes back to the underwriter with the requested change
    assert _decide(client, broker, POOL_CLEAN, 5, "reject").json()["error"]["code"] == "COMMENT_REQUIRED"
    mod = _post(client, broker, f"/api/cases/{POOL_CLEAN}/gates/5/modify",
                {"changes": [{"path": "cover.sumInsured", "before": 720000, "after": 650000, "reason": "Customer sold the roof rack"}]})
    assert mod.status_code == 200, mod.text
    r = _decide(client, broker, POOL_CLEAN, 5, "reject", comment="Please re-quote at the lower value")
    assert r.status_code == 200, r.text
    d = _case(client, underwriter, POOL_CLEAN)
    assert d["case"]["status"] == "underwriting_review" and d["case"]["requestedCover"]["sumInsured"] == 650000
    assert d["quotes"][-1]["status"] == "superseded" and d["case"]["requoteRequest"]["comment"].startswith("Please re-quote")
    assert d["case"]["gates"]["4"]["status"] == "pending"
    # accept again and send it
    assert _decide(client, underwriter, POOL_CLEAN, 4, "approve").status_code == 200
    assert _decide(client, broker, POOL_CLEAN, 5, "approve", comment="Here is your quote").status_code == 200
    d = _case(client, broker, POOL_CLEAN)
    q = d["quotes"][-1]
    assert d["case"]["status"] == "awaiting_customer_quote" and q["status"] == "sent_to_customer" and q["coveringNote"] == "Here is your quote"
    assert q["options"][0]["breakdown"]["basicBasis"]["idvBasis"]["declaredValue"] == 650000   # re-rated on the new value (the option carries the IDV)
    assert _decide(client, broker, POOL_CLEAN, 5, "approve").json()["error"]["code"] == "WAITING_FOR_CUSTOMER"


def test_high_value_goes_to_a_checker_and_the_checker_can_return_it(client: TestClient, underwriter: Headers, broker: Headers) -> None:
    assert _post(client, underwriter, f"/api/cases/{POOL_HIGH}/pickup").status_code == 200
    r = _decide(client, underwriter, POOL_HIGH, 4, "approve", comment="Accept, tracker fitted")
    assert r.status_code == 200, r.text
    d = _case(client, underwriter, POOL_HIGH)
    mc = d["case"]["gates"]["4"]["makerChecker"]
    assert d["case"]["status"] == "awaiting_checker" and mc["required"] and any("above ₹" in x and "MP-UW-02" in x for x in mc["reasons"])
    assert d["quotes"][-1]["status"] == "pending_checker"
    assert _decide(client, broker, POOL_HIGH, 5, "approve").status_code in (403, 409)            # the broker never sees it yet
    # the checker returns it to the maker
    assert _decide(client, underwriter, POOL_HIGH, 4, "reject", comment="Check the valuation first", outcome="return").status_code == 200
    d = _case(client, underwriter, POOL_HIGH)
    assert d["case"]["status"] == "underwriting_review" and d["case"]["gates"]["4"]["history"][-1]["checkerComment"].startswith("Check")
    assert d["quotes"][-1]["status"] == "superseded"
    # accept again; this time the checker approves, and the segregation warning is recorded
    assert _decide(client, underwriter, POOL_HIGH, 4, "approve").status_code == 200
    assert _decide(client, underwriter, POOL_HIGH, 4, "approve", comment="Agreed").status_code == 200
    d = _case(client, underwriter, POOL_HIGH)
    chk = d["case"]["gates"]["4"]["makerChecker"]["checker"]
    assert d["case"]["status"] == "quote_review" and chk["sameAsMaker"] is True and d["quotes"][-1]["status"] == "issued"


def test_amended_terms_are_priced_recorded_and_force_a_checker(client: TestClient, underwriter: Headers) -> None:
    url = f"/api/cases/{REVIEW}/gates/4/modify"
    assert _post(client, underwriter, f"/api/cases/{REVIEW}/quotes/generate").status_code == 200       # generated at standard terms
    assert _post(client, underwriter, url, {"changes": [{"path": "loading", "after": 15, "reason": ""}]}).status_code == 422       # a reason is mandatory
    assert _post(client, underwriter, url, {"changes": [{"path": "loading", "after": 150, "reason": "x"}]}).status_code == 422      # over 100%
    ok = _post(client, underwriter, url, {"changes": [
        {"path": "loading", "before": None, "after": 15, "reason": "Night driving declared"},
        {"path": "excess:ownDamage", "before": "7.5% of claim, min 20,000", "after": "10% of claim, min 30,000", "reason": "Older vehicle"},
        {"path": "clause:1", "after": "The tracker must stay active", "reason": "Condition of the theft excess"}]})
    assert ok.status_code == 200, ok.text
    assert _case(client, underwriter, REVIEW)["case"]["uwAmendments"]["loadingPct"] == 15
    # The quotes generated before the amendment no longer stand: approve is blocked until they are generated again.
    assert client.get(f"/api/cases/{REVIEW}/underwriting", headers=underwriter).json()["data"]["draft"]["stale"] is True
    stale = _post(client, underwriter, f"/api/cases/{REVIEW}/gates/4/decision", {"decision": "approve"}).json()
    assert stale["error"]["code"] == "GATE_BLOCKED" and "generate them again" in stale["error"]["message"]
    assert _decide(client, underwriter, REVIEW, 4, "approve").status_code == 200
    d = _case(client, underwriter, REVIEW)
    q = d["quotes"][-1]
    assert d["case"]["status"] == "awaiting_checker" and q["amended"] and any("Terms amended" in x for x in q["makerChecker"]["reasons"])
    opt = q["options"][0]
    load = next(x for x in opt["breakdown"]["loadings"] if x["key"] == "uwLoading")
    assert load["rate"] == 0.15 and load["amount"] == round(opt["breakdown"]["basicPremium"] * 0.15) and load["reason"] == "Night driving declared"
    assert opt["excesses"]["ownDamage"] == "10% of claim, min 30,000" and opt["clauses"] == ["The tracker must stay active"]
    assert opt["amendedTerms"][0]["reason"]


def test_decline_and_refer_send_the_case_back_with_the_reason(client: TestClient, underwriter: Headers, broker: Headers) -> None:
    # CHECKER is awaiting a checker; reject with "decline" is a maker-only outcome, so use the checker's "return" there.
    assert _decide(client, underwriter, CHECKER, 4, "reject", comment="Back to you", outcome="return").status_code == 200
    assert _decide(client, underwriter, CHECKER, 4, "reject", comment="Declined: out of appetite", outcome="refuse").status_code == 422
    r = _decide(client, underwriter, CHECKER, 4, "reject", comment="Over-insured against the valuation", outcome="refer")
    assert r.status_code == 200, r.text
    c = _case(client, broker, CHECKER)["case"]
    assert c["status"] == "proposal_review" and c["referral"]["comment"].startswith("Over-insured") and c["assignedUnderwriterUserId"] is None
    assert c["gates"]["3"]["status"] == "pending" and c["gates"]["3"]["history"]
    notes = client.get("/api/notifications", headers=broker).json()["data"]["items"]
    assert any(n["relatedId"] == CHECKER and "Over-insured" in n["body"] for n in notes)


def test_only_the_assigned_underwriter_decides_and_the_broker_cannot(client: TestClient, broker: Headers, underwriter: Headers) -> None:
    assert _decide(client, broker, REVIEW, 4, "reject", comment="no", outcome="decline").status_code == 403
    assert _post(client, broker, f"/api/cases/{REVIEW}/gates/4/modify", {"changes": []}).status_code == 403


# ---------------------------------------------------------------------------
# Gate 5b and the core
# ---------------------------------------------------------------------------

def _wait_status(c: TestClient, h: Headers, case: str, want: set[str], timeout: float = 40) -> str:
    t0, status = time.time(), ""
    while time.time() - t0 < timeout:
        status = _case(c, h, case)["case"]["status"]
        if status in want:
            return status
        time.sleep(0.4)
    return status


def test_the_customer_sees_the_sent_quote_and_nothing_internal(client: TestClient, customer: Headers) -> None:
    v = _case(client, customer, AMEYA_Q)
    q = v["quote"]
    assert q and q["status"] == "sent_to_customer" and len(q["options"]) >= 2
    assert "makerChecker" not in q and "amendments" not in q and "rationale" not in q
    got = client.get(f"/api/quotes/{q['id']}", headers=customer).json()["data"]
    assert "makerChecker" not in got and got["options"][0]["breakdown"]["totalPayable"] == q["options"][0]["breakdown"]["totalPayable"]
    # the words: built without AI here, and said to be
    ex = client.post(f"/api/quotes/{q['id']}/explain", headers=customer).json()["data"]
    assert ex["source"] == "fallback" and {o["optionId"] for o in ex["options"]} == {o["id"] for o in q["options"]}
    assert _case(client, customer, AMEYA_Q)["quote"]["explanation"]["source"] == "fallback"


def test_declining_needs_a_reason_and_returns_the_quote_to_the_broker(client: TestClient, customer: Headers, broker: Headers) -> None:
    _edit_file("cases", lambda cases: [c.update(customerId="CUS-1001") for c in cases if c["id"] == OTHER_Q])
    q = _case(client, customer, OTHER_Q)["quote"]
    assert _post(client, customer, f"/api/quotes/{q['id']}/decide", {"decision": "reject"}).json()["error"]["code"] == "COMMENT_REQUIRED"
    assert _post(client, customer, f"/api/quotes/{q['id']}/decide", {"decision": "approve", "optionId": "NOPE"}).status_code == 422
    r = _post(client, customer, f"/api/quotes/{q['id']}/decide", {"decision": "reject", "comment": "Too expensive this year"})
    assert r.status_code == 200 and r.json()["data"]["decision"] == "reject"
    c = _case(client, broker, OTHER_Q)["case"]
    assert c["status"] == "quote_review" and c["gates"]["5"]["history"][-1]["comment"] == "Too expensive this year"
    notes = client.get("/api/notifications", headers=broker).json()["data"]["items"]
    assert any(n["relatedId"] == OTHER_Q and "Too expensive" in n["body"] for n in notes)


def test_accepting_runs_the_core_push_and_a_core_failure_can_be_retried(client: TestClient, customer: Headers, broker: Headers,
                                                                          underwriter: Headers) -> None:
    def cfg(rate: float) -> None:
        def f(c: dict) -> None:
            c["demo"]["injectCoreErrorRate"] = rate
            c["demo"]["simulateCoreLatencyMs"] = [5, 10]
        _edit_file("config", f)

    cfg(1.0)                                                                    # the core will not answer
    q = _case(client, customer, AMEYA_Q)["quote"]
    r = _post(client, customer, f"/api/quotes/{q['id']}/decide", {"decision": "approve", "optionId": q["options"][0]["id"], "comment": "Standard please"})
    assert r.status_code == 200 and r.json()["data"]["requestId"], r.text
    assert _wait_status(client, broker, AMEYA_Q, {"core_error", "generating_policy"}) == "core_error"
    c = _case(client, broker, AMEYA_Q)["case"]
    assert c["selectedQuoteOptionId"] == q["options"][0]["id"] and c["gates"]["5"]["status"] == "approved"
    notes = client.get("/api/notifications", headers=underwriter).json()["data"]["items"]
    assert any(n["relatedId"] == AMEYA_Q and "did not accept" in n["body"] for n in notes)
    assert _post(client, customer, f"/api/cases/{AMEYA_Q}/core/retry").status_code == 403          # the customer does not retry the core
    cfg(0.0)
    retry = _post(client, broker, f"/api/cases/{AMEYA_Q}/core/retry")
    assert retry.status_code == 200 and [s["id"] for s in retry.json()["data"]["steps"]][0] == "package"
    assert _wait_status(client, broker, AMEYA_Q, {"generating_policy", "issuance_review"}) in ("generating_policy", "issuance_review")   # WF-05 follows at once
    c = _case(client, broker, AMEYA_Q)["case"]
    assert c["coreRef"].startswith("COR-") and any(t["event"] == "core_pushed" for t in c["timeline"])
    assert _post(client, broker, f"/api/cases/{AMEYA_Q}/core/retry").json()["error"]["code"] == "NOT_FAILED"


# ---------------------------------------------------------------------------
# Threads, rules lookup
# ---------------------------------------------------------------------------

def test_broker_and_underwriter_talk_on_their_own_thread(client: TestClient, broker: Headers, underwriter: Headers, customer: Headers) -> None:
    assert _post(client, broker, f"/api/cases/{REVIEW}/messages", {"body": "Is the valuation recent enough?", "channel": "insurer"}).status_code == 200
    assert _post(client, underwriter, f"/api/cases/{REVIEW}/messages", {"body": "Yes, 42 days is fine.", "channel": "insurer"}).status_code == 200
    thread = client.get(f"/api/cases/{REVIEW}/messages?channel=insurer", headers=underwriter).json()["data"]
    assert [m["fromRole"] for m in thread] == ["broker", "underwriter"] and thread[0]["fromName"] == "Santosh Kute"
    notes = client.get("/api/notifications", headers=broker).json()["data"]["items"]
    assert any(n["relatedId"] == REVIEW and "42 days" in n["body"] for n in notes)
    # the underwriter has no view of the customer thread, and the customer none of the insurer's
    assert client.get(f"/api/cases/{REVIEW}/messages?channel=customer", headers=underwriter).status_code == 403
    assert _post(client, underwriter, f"/api/cases/{REVIEW}/messages", {"body": "x", "channel": "customer"}).status_code == 403
    assert client.get(f"/api/cases/{AMEYA_Q}/messages?channel=insurer", headers=customer).status_code == 403
    assert _post(client, broker, f"/api/cases/{REVIEW}/messages", {"body": "   ", "channel": "insurer"}).status_code == 422
    assert _post(client, customer, f"/api/cases/{AMEYA_Q}/messages", {"body": "Can I pay monthly?"}).status_code == 200


def test_a_citation_can_be_read(client: TestClient, broker: Headers) -> None:
    r = client.get("/api/rules/lookup?ids=MP-RATE-01,IN-GST-01,LF-RATE-01", headers=broker).json()["data"]
    got = {x["id"]: x for x in r["rules"]}
    assert set(got) == {"MP-RATE-01", "IN-GST-01"}                               # a Motor lookup never returns a Life rule
    assert "3.127%" in got["MP-RATE-01"]["statement"] and got["MP-RATE-01"]["source"]
    life = client.get("/api/rules/lookup?ids=LF-RATE-01,MP-RATE-01&product=LIFE", headers=broker).json()["data"]["rules"]
    assert [x["id"] for x in life] == ["LF-RATE-01"]


def test_a_life_case_is_priced_from_its_extracted_data_through_to_the_customers_quote(client: TestClient, broker: Headers, underwriter: Headers,
                                                                                         customer: Headers) -> None:
    """Life goes the same way as Motor: pool, pick up, accept (the engine prices it), maker-checker where the rule says so."""
    cid = client.post("/api/cases", json={"product": "LIFE", "businessType": "new_business", "customerId": "CUS-1001", **LIFE_NEW}, headers=broker).json()["data"]["id"]

    def f(path: str, value, kind: str = "str") -> dict:
        return {"path": path, "label": path, "group": "plan", "kind": kind, "value": value, "confidence": 0.97, "documentId": None, "docType": "life_proposal_form",
                "sourcePage": 1, "verbatim": str(value), "box": None, "originalValue": value, "corrected": False, "source": "vertex", "sources": [],
                "needsConfirmation": False, "resolution": None}

    fields = [f("insured.dateOfBirth", "1991-04-18"), f("life.planType", "term"), f("life.sumAssured", 12_000_000, "money"), f("life.termYears", 20, "int"),
              f("life.premiumFrequency", "monthly"), f("life.smoker", True, "bool"), f("life.heightCm", 178, "int"), f("life.weightKg", 82, "int"),
              f("medical.heightCm", 178, "int"), f("medical.weightKg", 102, "int"), f("life.existingConditions", "None"), f("life.hazardousPursuits", "None"),
              f("life.commencementDate", "2026-12-01", "date"), f("insured.kraPin", "A003491291Z")]

    def inject(data: list) -> None:
        for case in data:
            if case["id"] == cid:
                case.update(status="underwriting_pool", extractionId="EXT-LIFE-1", life={"planType": "term", "sumAssured": 12_000_000},
                            validation={"businessRules": [], "blockers": [], "duplicateCheck": {"run": True, "duplicateFound": False, "note": "none"},
                                        "lowConfidence": {"review": [], "block": []}, "mandatoryFieldsMissing": []},
                            gates={"1": {"status": "approved"}, "2": {"status": "approved"}, "3": {"status": "approved"}},
                            sla={"startedAt": "2026-11-13T08:00:00Z", "targetMinutes": 240, "breached": False, "pausedForBrokerInput": False})

    _edit_file("cases", inject)
    _edit_file("extractions", lambda ex: ex.append({"id": "EXT-LIFE-1", "caseId": cid, "runAt": "2026-11-13T09:00:00Z", "source": "vertex", "model": "x",
                                                  "overallConfidence": 0.97, "fields": fields, "mismatches": [], "missingItems": []}))
    assert _post(client, underwriter, f"/api/cases/{cid}/pickup").status_code == 200
    o = client.get(f"/api/cases/{cid}/underwriting", headers=underwriter).json()["data"]
    assert o["preview"]["ok"] and o["preview"]["options"][0]["id"] == "OPT-LF-A"
    # the sum assured is above ₹1,00,00,000, so a checker is needed (LF-UW-05)
    assert _decide(client, underwriter, cid, 4, "approve").status_code == 200
    d = _case(client, underwriter, cid)
    assert d["case"]["status"] == "awaiting_checker" and any("Sum assured above ₹1,00,00,000" in x for x in d["quotes"][-1]["makerChecker"]["reasons"])
    assert _decide(client, underwriter, cid, 4, "approve", comment="Second look done").status_code == 200
    q = _case(client, broker, cid)["quotes"][-1]
    a = q["options"][0]["breakdown"]
    labels = [x["key"] for x in a["loadings"]]
    assert q["product"] == "LIFE" and q["status"] == "issued" and "smoker" in labels and "bmiHigh" in labels and "mode" in labels   # BMI from the medical report (32.2), not the declared 25.9
    assert a["instalment"]["periodsPerYear"] == 12 and a["commission"] + a["netToInsurer"] == a["totalPayable"]
    assert q["options"][1]["limits"]["accidentalDeath"] == 24_000_000
    # the broker sends it; the customer reads it as Life, with no internal working
    assert _decide(client, broker, cid, 5, "approve", comment="Your life quote").status_code == 200
    mine = _case(client, customer, cid)["quote"]
    assert mine["status"] == "sent_to_customer" and "makerChecker" not in mine and mine["options"][2]["sumInsured"] == 7_200_000
    assert client.post(f"/api/quotes/{mine['id']}/explain", headers=customer).json()["data"]["options"][0]["whatsCovered"][0].startswith("Your family receives ₹1,20,00,000")
    # and the premium check reports honestly that it could not run without AI
    r = client.post(f"/api/quotes/{mine['id']}/options/OPT-LF-A/rationale", headers=broker).json()["data"]
    assert r["status"] in ("unavailable", "off") and r["message"]
