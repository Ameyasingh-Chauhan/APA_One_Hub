"""The seed contents of `data/config.json` — every tunable in one place (docs/03 §2)."""

from __future__ import annotations

from typing import Any

DEFAULT_CONFIG: dict[str, Any] = {
    # India Motor Tariff structure (IRDAI). The rule book (rules.json) lays its values over these; see rating_rules.rating_config.
    "rating": {
        "idvDepreciation": {
            "bands": [{"maxAgeMonths": 6, "rate": 0.05}, {"maxAgeMonths": 12, "rate": 0.15}, {"maxAgeMonths": 24, "rate": 0.20},
                      {"maxAgeMonths": 36, "rate": 0.30}, {"maxAgeMonths": 48, "rate": 0.40}, {"maxAgeMonths": 60, "rate": 0.50}],
            "agreed": {"rate": 0.50, "perYear": 0.05, "maxRate": 0.80},
        },
        "ageBandsYears": [5, 10],
        "odRates": {
            "four_wheeler": {"by": "cc", "bands": [{"upTo": 1000, "rates": [0.03127, 0.03283, 0.03362]}, {"upTo": 1500, "rates": [0.03283, 0.03447, 0.03529]},
                                                  {"upTo": None, "rates": [0.03440, 0.03612, 0.03698]}]},
            "two_wheeler": {"by": "cc", "bands": [{"upTo": 150, "rates": [0.01708, 0.01793, 0.01836]}, {"upTo": 350, "rates": [0.01793, 0.01883, 0.01928]},
                                                 {"upTo": None, "rates": [0.01879, 0.01973, 0.02020]}]},
            "three_wheeler": {"by": "none", "bands": [{"upTo": None, "rates": [0.01278, 0.01310, 0.01342]}]},
            "commercial": {"by": "none", "bands": [{"upTo": None, "rates": [0.01751, 0.01795, 0.01839]}]},
            "psv": {"by": "cc", "bands": [{"upTo": 1000, "rates": [0.03284, 0.03366, 0.03448]}, {"upTo": 1500, "rates": [0.03448, 0.03534, 0.03620]},
                                         {"upTo": None, "rates": [0.03612, 0.03703, 0.03793]}]},
        },
        "tpTariff": {
            "four_wheeler": {"by": "cc", "bands": [{"upTo": 1000, "premium": 2094}, {"upTo": 1500, "premium": 3416}, {"upTo": None, "premium": 7897}]},
            "two_wheeler": {"by": "cc", "bands": [{"upTo": 75, "premium": 538}, {"upTo": 150, "premium": 714}, {"upTo": 350, "premium": 1366},
                                                {"upTo": None, "premium": 2804}]},
            "three_wheeler": {"by": "none", "bands": [{"upTo": None, "premium": 2539}]},
            "commercial": {"by": "grossWeight", "bands": [{"upTo": 7500, "premium": 16049}, {"upTo": 12000, "premium": 27186},
                                                        {"upTo": 20000, "premium": 35313}, {"upTo": 40000, "premium": 43950}, {"upTo": None, "premium": 44242}]},
            "psv": {"by": "cc", "bands": [{"upTo": 1000, "premium": 6040}, {"upTo": 1500, "premium": 7940}, {"upTo": None, "premium": 10523}]},
        },
        "cpa": {"label": "Compulsory personal accident (owner-driver)", "sumInsured": 1500000, "premium": 750},
        # Add-ons (the "extras" of a quote)
        "extras": {
            "zero_dep": {"label": "Zero depreciation", "rate": 0.004},
            "engine_protect": {"label": "Engine protection", "rate": 0.001},
            "rsa": {"label": "Roadside assistance", "flat": 199},
            "consumables": {"label": "Consumables", "rate": 0.001},
            "return_to_invoice": {"label": "Return to invoice", "rate": 0.0025},
        },
        "antiTheftDiscount": {"rate": 0.025, "max": 500},
        "loadings": {"vehicleOver15Years": 0.10},
        "ncdBands": [
            {"claimFreeYears": 0, "discount": 0.00},
            {"claimFreeYears": 1, "discount": 0.20},
            {"claimFreeYears": 2, "discount": 0.25},
            {"claimFreeYears": 3, "discount": 0.35},
            {"claimFreeYears": 4, "discount": 0.45},
            {"claimFreeYears": 5, "discount": 0.50},
        ],
        # The suggested broker payout (MP-COMM-01): APA decides the final figure per policy after it receives the premium.
        "commissionRate": 0.15,
        "tpCommissionRate": 0.025,
    },
    # Taxes (kept under the historical key "levies"): GST on general insurance and term life; reduced GST on savings life plans.
    "levies": {
        "gst": {"label": "GST", "rate": 0.18},
        "lifeSavingsFirstYear": 0.045,
        "lifeSavingsRenewal": 0.0225,
    },
    "limits": {
        "thirdPartyProperty": 750000, "thirdPartyPropertyTwoWheeler": 100000, "ownerDriverPA": 1500000,
    },
    "excesses": {
        "compulsory": {"two_wheeler": 100, "three_wheeler": 500, "four_wheeler": 1000, "four_wheeler_above_1500cc": 2000, "commercial": 1500, "psv": 1000},
    },
    "checklists": {
        "MOTOR_PRIVATE": {
            "new_business": [
                {"key": "logbook", "label": "Registration certificate (RC)", "required": True},
                {"key": "kyc_id", "label": "KYC ID (Aadhaar, PAN, national ID or passport)", "required": True},
                {"key": "driving_licence", "label": "Driving licence", "required": True},
                {"key": "address_proof", "label": "Address proof (electricity bill or similar)", "required": True},
                {"key": "purchase_bill", "label": "Bill of purchase of the vehicle", "required": False},
                {"key": "commercial_permit", "label": "Operating permit / fitness certificate", "required": False,
                 "requiredWhen": {"field": "vehicle.vehicleType", "op": "in", "value": ["commercial", "psv"],
                                  "what": "vehicle is commercial or a passenger vehicle", "text": True}},
                {"key": "valuation", "label": "Valuation report", "required": False,
                 "requiredWhen": {"field": "vehicle.estimatedValue", "op": ">", "value": 2000000, "what": "ex-showroom value"}},
                {"key": "anti_theft", "label": "Anti-theft / tracking certificate", "required": False},
            ],
            "renewal": [
                {"key": "risk_note", "label": "Risk note", "required": True},
                {"key": "logbook", "label": "Registration certificate (RC)", "required": True},
                {"key": "prior_policy", "label": "Prior policy / NCD proof", "required": False},
            ],
        },
        "LIFE": {
            "new_business": [
                {"key": "kyc_id", "label": "KYC ID (Aadhaar, PAN, national ID or passport)", "required": True},
                {"key": "address_proof", "label": "Address proof (electricity bill or similar)", "required": True},
                {"key": "birth_certificate", "label": "Birth certificate", "required": True},
                {"key": "income_proof", "label": "Income proof (last 3 months' payslips)", "required": True},
                {"key": "life_proposal_form", "label": "Life proposal form (signed)", "required": False},
                {"key": "beneficiary_form", "label": "Beneficiary / nominee form", "required": False},
                {"key": "medical_report", "label": "Medical examination report", "required": False,
                 "requiredWhen": {"field": "life.sumAssured", "op": ">", "value": 5000000, "what": "sum assured"}},
                {"key": "bank_mandate", "label": "Premium payment mandate", "required": False},
            ],
            "renewal": [
                {"key": "life_renewal_form", "label": "Renewal / premium notice (signed)", "required": True},
                {"key": "kyc_id", "label": "KYC ID (Aadhaar, PAN, national ID or passport)", "required": False},
                {"key": "medical_report", "label": "Medical report (if cover has increased or the policy lapsed)",
                 "required": False},
                {"key": "prior_policy", "label": "Current policy schedule", "required": False},
            ],
        },
        "CLAIM": [
            {"key": "police_abstract", "label": "Police report (FIR)", "required": True},
            {"key": "damage_photos", "label": "Photographs of damage", "required": True},
            {"key": "driving_licence", "label": "Driving licence", "required": True},
            {"key": "repair_quotation", "label": "Repair quotation", "required": False},
        ],
    },
    "thresholds": {
        "confidenceReviewBelow": 0.90,
        "confidenceBlockBelow": 0.70,
        "makerCheckerSumInsuredAbove": 2500000,
        "makerCheckerSumAssuredAbove": 10000000,
        "makerCheckerPremiumAbove": 100000,
        "makerCheckerConfidenceBelow": 0.80,
        "completenessIsHardGate": False,
        "claimAuthorityLimit": 250000,
    },
    "sla": {
        "extractionMinutes": 10, "underwritingMinutes": 240,
        "quoteMinutes": 120, "claimAssessmentHours": 72, "serviceRequestHours": 24,
    },
    # The customer pays APA directly within debitNoteDueDays (no risk before premium, Insurance Act s.64VB); APA pays the broker's
    # payout within brokerPayoutDays of receiving the premium (assumed terms — confirm with APA finance).
    "payments": {"debitNoteDueDays": 14, "brokerPayoutDays": 30, "quoteValidDays": 14},
    # onVertexFailure: "fallback" → after retries, extract with the labelled stub (amber banner);
    #                  "stop"     → fail the step (recoverable) and let the broker Retry or Continue.
    # thinking: per-prompt override of the thinking level in the prompt file (low | medium | high). The cross-check
    # judges one or two discrepancies, so `low` keeps it to seconds instead of a minute (see docs/10 §6).
    "ai": {"rationaleMode": "verify", "onVertexFailure": "fallback", "maxConcurrentCalls": 3,
           "thinking": {"cross_check_fields": "low", "risk_assessment": "low", "risk_assessment_life": "low",
                                  "premium_rationale": "low", "premium_rationale_life": "low",
                                  "policy_wording": "low", "policy_wording_life": "low", "certificate_wording": "low",
                                  "claim_validity": "low", "claim_settlement_rationale": "low"}},
    "demo": {
        "stepFloorMs": 300,
        "simulateCoreLatencyMs": [400, 1200],
        "injectCoreErrorRate": 0.0,
        "injectPaymentFailure": False,       # the first attempt on a debit note fails at confirmation; the retry succeeds
        "simulateGatewayLatencyMs": [600, 1100],
        "upiApproveHoldMs": 2200,
        "allowSameUserChecker": True,
    },
}
