"""workflow_id → definition. In production each becomes a REST call to AutomationEdge;
here each is a plain handler entered only through `runner.start`."""

from __future__ import annotations

from app.workflows import wf00_test, wf01_intake, wf02_extract, wf03_validate, wf04_core_push, wf05_issue, wf07_claim, wf08_payment
from app.workflows.runner import WorkflowDef

REGISTRY: dict[str, WorkflowDef] = {
    "WF-00": WorkflowDef("WF-00", "Connectivity test", "system", wf00_test.STEPS, wf00_test.handle),
    "WF-01": WorkflowDef("WF-01", "Intake & classification", "case", wf01_intake.STEPS, wf01_intake.handle),
    "WF-02": WorkflowDef("WF-02", "Document intelligence", "case", wf02_extract.STEPS, wf02_extract.handle,
                         wf02_extract.on_failure),
    "WF-03": WorkflowDef("WF-03", "Completeness & validation", "case", wf03_validate.STEPS, wf03_validate.handle),
    "WF-04": WorkflowDef("WF-04", "Core submission push", "case", wf04_core_push.STEPS, wf04_core_push.handle, wf04_core_push.on_failure),
    "WF-05": WorkflowDef("WF-05", "Policy issuance", "case", wf05_issue.STEPS, wf05_issue.handle),
    "WF-07": WorkflowDef("WF-07", "Claim registration", "claim", wf07_claim.REGISTER_STEPS, wf07_claim.handle_register),
    "WF-07A": WorkflowDef("WF-07A", "Claim assessment", "claim", wf07_claim.ASSESS_STEPS, wf07_claim.handle_assess),
    "WF-08": WorkflowDef("WF-08", "Payment & reconciliation", "payment", wf08_payment.STEPS, wf08_payment.handle, wf08_payment.on_failure),
}
