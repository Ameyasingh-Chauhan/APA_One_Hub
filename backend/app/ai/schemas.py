"""Pydantic response schemas for the Gemini prompts (docs/10 §1, docs/04 §4).

Every prompt's front matter names its schema (`response_schema: LogbookExtraction`); the
prompt loader resolves the name against this module. Gemini receives these as a constrained
`response_schema`, so output is parsed JSON, never scraped prose.

Design notes
------------
* Extraction responses use a flat `fields` list (`path`, `value`, `confidence`, `sourcePage`,
  `verbatim`, `box`) instead of the deeply nested objects the prompt prose describes. Gemini
  rejects schemas that are too wide/deep ("schema too complex"), and the proposal form alone
  has ~100 fields. The dotted `path` carries the same grouping (`proposer.fullName`,
  `vehicle.0.chassisNumber`) and maps 1:1 onto the extraction record in docs/03.
* There are no default values anywhere: Gemini treats a field with a default as optional,
  and the preamble requires every key to be present (`null` for absent). `Optional[...]`
  without a default is "required but nullable", which is what we want.
* Values are strings: numbers as plain digits, booleans as "true"/"false", dates as
  YYYY-MM-DD. `field_sets.coerce()` turns them into typed values using the field's kind.
"""

from __future__ import annotations

from pydantic import BaseModel

# ---------------------------------------------------------------------------
# Shared pieces
# ---------------------------------------------------------------------------


class ExtractedField(BaseModel):
    path: str                       # dotted path, e.g. "vehicle.0.chassisNumber"
    value: str | None               # normalised; null when absent
    confidence: float               # 0..1, calibrated per the preamble
    sourcePage: int | None
    verbatim: str | None            # text exactly as it appears on the page
    box: list[int] | None           # best-effort [ymin, xmin, ymax, xmax], 0-1000; null if unsure


class AmbiguousCharacter(BaseModel):
    field: str
    position: int
    read: str
    alternatives: list[str]
    confidence: float


class RationaleInput(BaseModel):
    name: str
    value: str


class RationaleStep(BaseModel):
    step: int
    claim: str
    ruleIds: list[str]
    inputs: list[RationaleInput]    # delivered as name/value pairs; converted to an object after parsing
    working: str
    confidence: float


# ---------------------------------------------------------------------------
# 1. classify_document
# ---------------------------------------------------------------------------


class DocumentSegment(BaseModel):
    pageFrom: int
    pageTo: int
    category: str


class DocumentClassification(BaseModel):
    category: str
    confidence: float
    reasoning: str
    pageCount: int
    isMultiDocument: bool
    segments: list[DocumentSegment]
    filenameConflict: str | None
    completenessIssue: str | None
    documentIssue: str | None
    legibility: str                 # good | fair | poor | unusable
    isHandwritten: bool
    isPhotograph: bool


# ---------------------------------------------------------------------------
# 2-7. extraction prompts
# ---------------------------------------------------------------------------


class ProposalFormExtraction(BaseModel):
    fields: list[ExtractedField]
    overallLegibility: str
    isHandwritten: bool
    blankSections: list[str]
    extractionNotes: list[str]
    documentIssue: str | None


class ArithmeticCheck(BaseModel):
    subtotalConsistent: bool | None
    leviesConsistent: bool | None
    totalConsistent: bool | None
    findings: list[str]


class RiskNoteExtraction(BaseModel):
    fields: list[ExtractedField]
    arithmeticCheck: ArithmeticCheck
    layoutDescription: str | None
    overallLegibility: str
    isHandwritten: bool
    fieldsNotPresent: list[str]
    extractionNotes: list[str]
    documentIssue: str | None


class LifeProposalExtraction(BaseModel):
    fields: list[ExtractedField]
    overallLegibility: str
    isHandwritten: bool
    blankSections: list[str]
    extractionNotes: list[str]
    documentIssue: str | None


class MedicalReportExtraction(BaseModel):
    fields: list[ExtractedField]
    overallLegibility: str
    isPhotograph: bool
    stampAndSignaturePresent: bool | None
    extractionNotes: list[str]
    documentIssue: str | None


class LogbookExtraction(BaseModel):
    fields: list[ExtractedField]
    documentType: str               # physical_booklet | digital_certificate | ntsa_printout | unknown
    overallLegibility: str
    isPhotograph: bool
    imageIssues: list[str]
    ambiguousCharacters: list[AmbiguousCharacter]
    fieldsNotVisible: list[str]
    extractionNotes: list[str]
    documentIssue: str | None


class IdentityExtraction(BaseModel):
    fields: list[ExtractedField]
    detectedType: str               # kra_pin | national_id | certificate_of_incorporation
    typeMismatch: str | None
    formatValid: bool | None
    formatIssue: str | None
    overallLegibility: str
    isPhotograph: bool
    extractionNotes: list[str]
    documentIssue: str | None


class SupportingDocumentExtraction(BaseModel):
    fields: list[ExtractedField]
    detectedType: str
    typeMismatch: str | None
    overallLegibility: str
    isPhotograph: bool
    extractionNotes: list[str]
    documentIssue: str | None


class PolicyClause(BaseModel):
    key: str
    title: str
    body: str
    ruleIds: list[str]
    triggeredBy: str


class PolicyWording(BaseModel):
    preamble: str
    coverDescription: str
    clauses: list[PolicyClause]
    conditionsPrecedent: list[str]
    generalExceptions: list[str]
    claimsProcedure: str
    statutoryNotice: str
    intermediaryNotice: str
    omittedForLackOfRule: list[str]
    tokensUsed: list[str]
    rationale: list[RationaleStep]


class CertificateWording(BaseModel):
    personsEntitledToDrive: str
    limitationsAsToUse: str
    certificationStatement: str
    validityNote: str
    dmvicNote: str | None
    fraudWarning: str
    tokensUsed: list[str]
    rationale: list[RationaleStep]


class ValuationChecks(BaseModel):
    forcedSaleRatio: float | None
    forcedSaleRatioPlausible: bool | None
    valuationAgeDays: int | None
    isExpired: bool | None
    stampAndSignaturePresent: bool | None
    findings: list[str]


class ValuationExtraction(BaseModel):
    fields: list[ExtractedField]
    checks: ValuationChecks
    overallLegibility: str
    isPhotograph: bool
    fieldsNotPresent: list[str]
    extractionNotes: list[str]
    documentIssue: str | None


class ClaimDiscrepancy(BaseModel):
    field: str
    documentValue: str | None
    claimValue: str | None
    note: str


class ClaimDocumentExtraction(BaseModel):
    fields: list[ExtractedField]
    detectedCategory: str
    categoryMismatch: str | None
    discrepancies: list[ClaimDiscrepancy]
    overallLegibility: str
    isPhotograph: bool
    extractionNotes: list[str]
    documentIssue: str | None


# ---------------------------------------------------------------------------
# 8. cross_check_fields
# ---------------------------------------------------------------------------


class CrossCheckCandidate(BaseModel):
    documentId: str
    documentType: str
    value: str | None
    confidence: float
    verbatim: str | None


class CrossCheckField(BaseModel):
    field: str
    status: str   # identical | formatting | name_order | transcription | substantive | missing
    resolvedValue: str | None
    resolvedFrom: str | None
    resolvedFromType: str | None
    requiresHumanConfirmation: bool
    candidates: list[CrossCheckCandidate]
    reasoning: str
    ruleIds: list[str]


class CrossCheckSummary(BaseModel):
    fieldsChecked: int
    identical: int
    autoResolved: int
    needingConfirmation: int
    substantiveConflicts: int


class CrossCheckResult(BaseModel):
    fields: list[CrossCheckField]
    summary: CrossCheckSummary
    blockers: list[str]
    missingRequiredDocuments: list[str]
    rationale: list[RationaleStep]


# ---------------------------------------------------------------------------
# 9. premium_rationale (and the Life variant): the model's independent derivation of a premium
# ---------------------------------------------------------------------------


class DerivedLoading(BaseModel):
    ruleId: str
    label: str
    triggered: bool
    reason: str
    rate: float
    amount: float


class DerivedNcd(BaseModel):
    applies: bool
    ruleId: str
    reason: str
    rate: float
    amount: float


class DerivedLine(BaseModel):
    ruleId: str
    key: str | None
    label: str
    basis: str
    amount: float


class Derivation(BaseModel):
    basicPremium: float
    loadings: list[DerivedLoading]
    loadingsTotal: float
    ncd: DerivedNcd
    extras: list[DerivedLine]
    extrasTotal: float
    subtotal: float
    levies: list[DerivedLine]
    leviesTotal: float
    totalPayable: float
    commission: float
    netToInsurer: float


class PremiumRationale(BaseModel):
    derivation: Derivation
    rationale: list[RationaleStep]
    rulesNotCovered: list[str]
    assumptions: list[str]
    warnings: list[str]


# ---------------------------------------------------------------------------
# 10. risk_assessment (and the Life variant): the underwriter's briefing
# ---------------------------------------------------------------------------


class RiskFinding(BaseModel):
    dimension: str
    severity: str                   # none | low | medium | high | blocking
    finding: str
    evidence: list[str]
    ruleIds: list[str]
    implication: str


class RiskDimensionScore(BaseModel):
    dimension: str
    score: float
    weight: float
    contribution: float
    reason: str


class RiskScoring(BaseModel):
    method: str
    dimensions: list[RiskDimensionScore]
    riskScore: float
    band: str                       # low | moderate | elevated | high


class SuggestedAmendment(BaseModel):
    field: str
    currentValue: str | None        # the prompt calls these `from` / `to`; delivered as currentValue / suggestedValue
    suggestedValue: str | None
    reason: str
    premiumImpact: str | None


class RiskAssessment(BaseModel):
    summary: str
    findings: list[RiskFinding]
    scoring: RiskScoring
    recommendation: str             # accept | accept_with_amendments | refer | request_information | decline
    recommendationReasoning: str
    suggestedAmendments: list[SuggestedAmendment]
    informationToRequest: list[str]
    makerCheckerRequired: bool
    makerCheckerTriggers: list[str]
    positiveFactors: list[str]
    questionsForUnderwriter: list[str]
    rationale: list[RationaleStep]
    confidenceInAssessment: float
    limitationsOfThisAssessment: list[str]


# ---------------------------------------------------------------------------
# 11. quote_explainer (and the Life variant): plain-language copy for the customer
# ---------------------------------------------------------------------------


class OptionExplanation(BaseModel):
    optionId: str
    headline: str
    whatsCovered: list[str]
    whatsNotCovered: list[str]
    excessExplained: str
    whyThisOption: str
    tradeOff: str
    ruleIds: list[str]


class QuoteExplanation(BaseModel):
    options: list[OptionExplanation]
    comparison: str
    statutoryNote: str
    nextStep: str
    rationale: list[RationaleStep]


def rationale_to_dicts(steps: list[dict]) -> list[dict]:
    """Convert the name/value `inputs` pairs back into the object shape of docs/10 §5."""
    out = []
    for s in steps:
        s = dict(s)
        raw = s.get("inputs") or []
        s["inputs"] = {i["name"]: i["value"] for i in raw} if isinstance(raw, list) else raw
        out.append(s)
    return out


# ---------------------------------------------------------------------------
# 16. claim_validity: is the claim within the cover, and which excess applies (the claims officer's analysis, never a decision)
# ---------------------------------------------------------------------------


class ValidityCheck(BaseModel):
    result: bool
    ruleIds: list[str]
    working: str


class PremiumStatus(BaseModel):
    paid: bool
    confirmedAt: str | None
    precedesIncident: bool
    note: str | None


class DriverCheck(BaseModel):
    result: bool
    driverName: str | None
    licenceValidOnIncidentDate: bool | None
    working: str


class ClaimExcessComponent(BaseModel):
    ruleId: str
    label: str
    basis: str
    computedOn: float
    calculated: float
    applied: float
    working: str
    waived: bool
    waivedBy: str | None


class ClaimExcess(BaseModel):
    components: list[ClaimExcessComponent]
    totalExcess: float
    note: str | None


class DocumentsCheck(BaseModel):
    result: bool
    missing: list[str]
    ruleIds: list[str]


class ClaimInconsistency(BaseModel):
    item: str
    intimated: str | None
    document: str | None
    source: str
    materiality: str
    note: str


class ClaimValidity(BaseModel):
    policyInForce: ValidityCheck
    premiumStatus: PremiumStatus
    claimTypeCovered: ValidityCheck
    driverAuthorised: DriverCheck
    exceptionsEngaged: list[str]
    excess: ClaimExcess
    withinLimits: ValidityCheck
    documentsComplete: DocumentsCheck
    inconsistencies: list[ClaimInconsistency]
    overallAssessment: str
    recommendation: str             # appears_payable | request_information | refer_to_assessor | refer_to_senior | grounds_to_decline
    recommendationReasoning: str
    pointsForTheClaimsOfficer: list[str]
    rationale: list[RationaleStep]
    limitations: list[str]


# ---------------------------------------------------------------------------
# 18. claim_settlement_rationale: the settlement re-derived from the rule book; reconciled with the claim service in code
# ---------------------------------------------------------------------------


class SettlementExcessComponent(BaseModel):
    ruleId: str
    label: str
    basis: str
    calculated: float
    applied: float
    governedBy: str                 # rate | minimum | flat | not_triggered | waived
    working: str
    waived: bool
    waivedBy: str | None


class CapCheck(BaseModel):
    sumInsured: float
    netPayable: float
    withinCap: bool
    working: str


class AuthorityCheck(BaseModel):
    limit: float
    netPayable: float
    secondApprovalRequired: bool
    ruleIds: list[str]


class SettlementDerivation(BaseModel):
    assessedAmount: float
    assessedAmountSource: str
    quotationAmount: float | None
    quotationVariance: float | None
    quotationVarianceNote: str | None
    excessComponents: list[SettlementExcessComponent]
    totalExcess: float
    salvage: float
    salvageNote: str | None
    netPayable: float
    capCheck: CapCheck
    authorityCheck: AuthorityCheck


class SettlementRationale(BaseModel):
    derivation: SettlementDerivation
    rationale: list[RationaleStep]
    plainLanguageExplanation: str
    queriesForTheOfficer: list[str]
    rulesNotCovered: list[str]
    warnings: list[str]
