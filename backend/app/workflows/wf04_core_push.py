"""WF-04: Core submission push. Runs when the customer accepts the final quote (gate 5b).

assemble the package -> open a core session -> register the customer -> register the risk -> reserve the policy
number -> core acceptance. Every core step goes through the simulated core (`integration_sim`), which sleeps, announces
itself as a `system` event and can fail on purpose (`config.demo.injectCoreErrorRate`) so the Retry path can be shown.

On success the case moves to `generating_policy` and WF-05 (policy issuance) starts; on a core failure it parks in `core_error`
and the step shows Retry.
"""

from __future__ import annotations

import uuid
from typing import Any

from app.core import iso_now
from app.products import product_of, subject_label
from app.services import case_state, integration_sim, notification_service
from app.store.json_store import get_store
from app.workflows.runner import RunContext
from app.money import inr

Rec = dict[str, Any]

STEPS = [
    {"id": "package", "label": "Assemble the policy package", "description": "Customer, risk, chosen option and premium", "systems": []},
    {"id": "connect", "label": "Connect to the APAG core", "description": "Open a session with the insurer's system", "systems": ["APAG_CORE"]},
    {"id": "customer", "label": "Register the customer", "description": "Create or match the customer record", "systems": ["APAG_CORE"]},
    {"id": "risk", "label": "Register the risk", "description": "The vehicle or the life assured, with the terms", "systems": ["APAG_CORE"]},
    {"id": "reserve", "label": "Reserve the policy number", "description": "Hold a number for the policy", "systems": ["APAG_CORE"]},
    {"id": "confirm", "label": "Core acceptance", "description": "The core confirms it holds the risk", "systems": ["APAG_CORE"]},
]


async def handle(ctx: RunContext, payload: Rec) -> None:
    case_id = payload["caseId"]
    store = get_store()
    case = await store.get("cases", case_id)
    if case["status"] == "core_error":
        # A retry: take the case back into the push before trying again.
        async with store.transaction(["cases", "audit"]) as tx:
            case_state.transition(tx, case_id, "pushing_to_core", actor_user_id=ctx.user_id, actor_role="system", event="core_retry",
                                  label="Retrying the core registration")
        case = await store.get("cases", case_id)
    quotes = [q for q in await store.read("quotes") if q["id"] in case.get("quoteIds", [])]
    quote = next((q for q in quotes if q["status"] == "customer_approved"), None)
    option = next((o for o in (quote or {}).get("options", []) if o["id"] == case.get("selectedQuoteOptionId")), None)

    await ctx.step("package")
    if not quote or not option:
        await ctx.fail("package", "NO_ACCEPTED_QUOTE", "There is no accepted quote to register.", False)
    total = option["breakdown"]["totalPayable"]
    await ctx.done("package", detail=f"{option['name']} · {inr(total)}")

    labels = {"connect": "core session", "customer": "customer registration", "risk": "risk registration",
              "reserve": "policy number", "confirm": "core acceptance"}
    for step in ("connect", "customer", "risk", "reserve", "confirm"):
        await ctx.step(step)
        try:
            await integration_sim.core_call(ctx, labels[step])
        except integration_sim.CoreUnavailable as e:
            await ctx.fail(step, e.code, e.message, True)
        detail = {"connect": "Session open", "customer": "Customer record ready",
                  "risk": "Vehicle registered" if product_of(case) != "LIFE" else "Life assured registered",
                  "reserve": "Policy number held", "confirm": "Accepted by the core"}[step]
        await ctx.done(step, detail=detail)

    core_ref = f"COR-{uuid.uuid4().hex[:8].upper()}"
    async with store.transaction(["cases", "customers", "organisations", "users", "notifications", "audit"]) as tx:
        c = tx.get("cases", case_id)
        case_state.transition(tx, case_id, "generating_policy", actor_user_id=ctx.user_id, actor_role="system", event="core_pushed",
                              label="The insurer's system has accepted your application and is preparing your policy",
                              meta={"coreRef": core_ref, "quoteId": quote["id"], "optionId": option["id"]},
                              patch={"coreRef": core_ref, "corePushedAt": iso_now()})
        customer = tx.get("customers", c["customerId"])
        org = tx.get("organisations", c["organisationId"])
        users = tx.read("users")
        staff = [u["id"] for u in users if ({"broker_admin", "underwriter"} & set(u.get("roles", []))) and "system_admin" not in u.get("roles", [])
                 and (u.get("organisationId") in (c["organisationId"], "ORG-APA")) and u.get("active", True)]
        notification_service.notify(tx, "core_pushed", customer=customer, broker_user_ids=staff, href_customer=f"/customer/applications/{case_id}",
                                    href_broker=f"/broker/submissions/{case_id}", related=("case", case_id), ref=case_id,
                                    customer_name=customer["fullName"], broker=org["name"], subject=subject_label(c) or "")
    # The insurer's system has the risk: the policy documents are generated straight away (WF-05).
    from app.workflows import runner

    nxt = await runner.start("WF-05", entity_type="case", entity_id=case_id, user_id=ctx.user_id, payload={"caseId": case_id},
                             idempotency_key=f"{case_id}:issue:{core_ref}")
    ctx.result = {"caseId": case_id, "coreRef": core_ref, "option": option["name"], "premium": total, "quoteId": quote["id"], "nextRunId": nxt["id"]}


async def on_failure(rec: Rec, payload: Rec) -> None:
    """A failed push must not strand the case in `pushing_to_core`: it parks in `core_error` so Retry is possible."""
    case_id = payload["caseId"]
    store = get_store()
    async with store.transaction(["cases", "customers", "organisations", "users", "notifications", "audit"]) as tx:
        case = tx.try_get("cases", case_id)
        if case and case["status"] == "pushing_to_core":
            case_state.transition(tx, case_id, "core_error", actor_user_id=rec.get("triggeredBy"), actor_role="system", event="core_failed",
                                  label="The insurer's system did not accept it yet", meta={"error": (rec.get("error") or {}).get("code")})
            customer = tx.get("customers", case["customerId"])
            org = tx.get("organisations", case["organisationId"])
            staff = [u["id"] for u in tx.read("users") if ({"broker_admin", "underwriter"} & set(u.get("roles", [])))
                     and "system_admin" not in u.get("roles", []) and u.get("organisationId") in (case["organisationId"], "ORG-APA")]
            notification_service.notify(tx, "core_failed", customer=None, broker_user_ids=staff, href_customer=None,
                                        href_broker=f"/broker/submissions/{case_id}", related=("case", case_id), ref=case_id,
                                        customer_name=customer["fullName"], broker=org["name"], subject=subject_label(case) or "")
