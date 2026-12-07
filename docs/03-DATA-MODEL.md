# 03 — Data Model (JSON store)

Everything lives in `backend/data/`. One file per collection, each holding a JSON array (or an
object for singletons). No database, no ORM.

```
backend/data/
├── users.json            sessions.json        counters.json
├── organisations.json    customers.json
├── cases.json            documents.json       extractions.json
├── quotes.json           policies.json
├── claims.json           payments.json        debit_notes.json
├── notifications.json    messages.json        tickets.json
├── audit.json            workflow_runs.json   ai_outputs.json
├── config.json           (rates, levies, checklists, thresholds, SLA)
├── rules.json            (the rule book — ships with this spec, see docs/10-AI-PROMPTS.md)
├── uploads/              <docId>.<ext>        — source documents as uploaded
├── generated/            <policyNo>-schedule.pdf, …-certificate.pdf, …
└── _vertex_models.json   (written at startup; diagnostic only)
```

## 1. Store rules

`store/json_store.py` exposes an async API and is the **only** code that touches disk:

```python
await store.read("cases")                      # -> list[dict]
await store.find("cases", lambda c: ...)       # -> list[dict]
await store.get("cases", "SUB-2026-004127")    # by id; raises NotFound
await store.insert("cases", obj)               # stamps createdAt/updatedAt
await store.update("cases", id, patch)         # shallow merge, stamps updatedAt, writes audit
await store.replace("cases", id, obj)
await store.transaction(["cases", "audit"])    # async context manager, one lock, one flush
```

- A single module-level `asyncio.Lock` serialises all writes.
- Writes go to `<file>.tmp` then `os.replace()` — atomic, no half-written file.
- Reads are served from an in-memory cache invalidated on write. Load everything at startup.
- Every `update`/`insert`/`replace` on a business collection appends to `audit` automatically,
  recording `before` and `after` for changed keys only.
- All timestamps are ISO-8601 UTC with a `Z`. The frontend formats to local time.
- Ids are the human reference where one exists (`SUB-2026-004127`), otherwise a UUID4.

`store/counters.py` holds `counters.json`:

```json
{ "case": 4127, "policy": 418, "claim": 871, "debitNote": 10932,
  "receipt": 77120, "payment": 5100, "ticket": 320, "quote": 2210 }
```

Formats: `SUB-{YYYY}-{seq:06d}` · `P/MP/{YY}/{seq:05d}` · `CLM-{YY}-{seq:05d}` ·
`DN-{YY}-{seq:05d}` · `RCP-{seq:05d}` · `PAY-{seq:05d}` · `SR-{seq:05d}` · `QT-{YY}-{seq:05d}`.

---

## 2. Collections

### `users.json`

```jsonc
[
  {
    "id": "USR-001",
    "username": "Santosh Kute",
    "password": "123",                      // demo only — plaintext, documented as such
    "displayName": "Santosh Kute",
    "initials": "SK",
    "email": "santosh.kute@savannabrokers.example",
    "phone": "+254 722 000 410",
    "roles": ["broker_admin"],          // broker_admin | underwriter | customer | system_admin
    "defaultContext": "broker",             // admin | broker | underwriter | customer
    "organisationId": "ORG-SAVANNA",
    "jobTitle": "Principal Officer",
    "demoTile": {
      "label": "Broker",
      "description": "Processes submissions, quotes customers, collects premium and settles with APA",
      "accent": "primary"
    },
    "active": true
  },
  // Piraji: USR-003, roles ["underwriter"], organisationId "ORG-APA" (ACMA Insurance General, type "insurer"),
  //   jobTitle "Senior Underwriter, Motor", password "12", tile label "Underwriter", accent "info".
  // Sushil: USR-004, roles ["system_admin","broker_admin","underwriter","customer"], organisationId "ORG-SAVANNA",
  //   customerId "CUS-1001", defaultContext "admin", password "11", tile label "Manager / Admin", accent "violet".
  //   The admin acts as the demo broker and the demo customer; see docs/11.
  {
    "id": "USR-002",
    "username": "Ameya Chauhan",
    "password": "1234",
    "displayName": "Ameya Chauhan",
    "initials": "AC",
    "email": "ameya.chauhan@example.com",
    "phone": "+254 711 555 982",
    "roles": ["customer"],
    "customerId": "CUS-1001",
    "demoTile": {
      "label": "Customer",
      "description": "Buys motor cover, pays the broker and files claims",
      "accent": "blue"
    },
    "active": true
  }
]
```

### `organisations.json`

```jsonc
[{
  "id": "ORG-SAVANNA",
  "name": "Savanna Brokers Ltd",
  "type": "broker",
  "iraLicence": { "number": "IRA/BR/2019/0442", "expiry": "2027-03-31" },
  "kraPin": "P051234567X",
  "contact": { "email": "ops@savannabrokers.example", "phone": "+254 20 222 1180",
               "address": "Riverside Drive, Nairobi", "postalCode": "00100" },
  "banking": { "bank": "Equity Bank", "branch": "Westlands",
               "accountName": "Savanna Brokers Ltd", "accountNumber": "0170•••••4418" },
  "commissionRate": 0.10,        // broker keeps 10% of gross premium
  "insurer": { "code": "APAG", "name": "ACMA Insurance General" }
}]
```

### `customers.json`

```jsonc
[{
  "id": "CUS-1001",
  "userId": "USR-002",
  "type": "individual",                 // individual | company
  "fullName": "Ameya Chauhan",
  "kraPin": "A003491291Z",
  "nationalId": "32145678",
  "dateOfBirth": "1991-04-18",
  "email": "ameya.chauhan@example.com",
  "phone": "+254 711 555 982",
  "postalAddress": "P.O. Box 48292",
  "postalCode": "00100",
  "town": "Nairobi",
  "physicalAddress": "Kilimani, Nairobi",
  "occupation": "Software Consultant",
  "brokerOrganisationId": "ORG-SAVANNA"
}]
```

### `cases.json` — the centre of the system

```jsonc
[{
  "id": "SUB-2026-004127",
  "channel": "customer_portal",         // customer_portal | broker_upload | email_to_portal | mailbox
  "businessType": "new_business",       // new_business | renewal | endorsement | cancellation
  "product": "MOTOR_PRIVATE",            // MOTOR_PRIVATE | LIFE (policies carry it too; absent = MOTOR_PRIVATE)
  "renewalOfPolicyId": null,             // set on a renewal: the expiring policy this case renews
  "life": {},                            // LIFE only: planType, sumAssured, termYears, premiumFrequency, beneficiaries[]; vehicle is {} for Life
  "insurerCode": "APAG",

  "customerId": "CUS-1001",
  "organisationId": "ORG-SAVANNA",
  "assignedBrokerUserId": "USR-001",
  "assignedUnderwriterUserId": null,

  "status": "ocr_review",               // see 07-HITL-AND-FLOW.md for the full list
  "stage": 2,                           // 1..8 — the HITL gate currently in play
  "priority": "normal",                 // normal | high

  "requestedCover": {
    "type": "comprehensive",            // comprehensive | tpft | third_party
    "periodFrom": "2026-11-20",
    "periodTo": "2027-11-19",
    "sumInsured": 1250000,
    "extras": ["windscreen", "excess_protector", "pvt"]
  },

  "vehicle": {
    "registrationNo": "KDJ 483S", "make": "Toyota", "model": "Fielder",
    "bodyType": "Station Wagon", "engineNo": "2NZ-1234567", "chassisNo": "NZE141-9108812",
    "yearOfManufacture": 2018, "cubicCapacity": 1500, "seatingCapacity": 5,
    "estimatedValue": 1250000, "antiTheftDevice": "Tracker — Cartrack",
    "overnightParking": "locked_garage", "isLeftHandDrive": false, "financierInterest": null
  },

  "drivers": [
    { "name": "Ameya Chauhan", "age": 35, "occupation": "Software Consultant",
      "licenceIssueDate": "2012-06-04", "licenceType": "full", "convictionsLast5Years": false }
  ],

  "documentIds": ["DOC-...", "DOC-..."],
  "extractionId": "EXT-...",            // latest extraction run
  "quoteIds": ["QT-26-02210"],
  "selectedQuoteOptionId": "OPT-COMP-A",
  "policyId": null,
  "debitNoteId": null,

  "checklist": [
    { "key": "proposal_form", "label": "Proposal form (signed)", "required": true,
      "status": "present", "documentId": "DOC-..." },
    { "key": "logbook", "label": "Logbook / certificate of registration", "required": true,
      "status": "present", "documentId": "DOC-..." },
    { "key": "kra_pin", "label": "KRA PIN certificate", "required": true, "status": "missing" },
    { "key": "national_id", "label": "National ID", "required": true, "status": "present" },
    { "key": "valuation", "label": "Valuation report", "required": false,
      "status": "not_applicable", "note": "Sum insured below threshold" }
  ],

  "validation": {
    "completeness": 0.80,
    "mandatoryFieldsMissing": ["insured.kraPin"],
    "mismatches": [
      { "field": "chassisNo", "values": [
          { "documentId": "DOC-a", "docType": "logbook", "value": "NZE141-9108812" },
          { "documentId": "DOC-b", "docType": "proposal_form", "value": "NZE141-9108B12" } ],
        "resolved": false, "resolvedValue": null } ],
    "businessRules": [
      { "rule": "kra_pin_format", "pass": true },
      { "rule": "period_dates_valid", "pass": true },
      { "rule": "sum_insured_present", "pass": true } ],
    "duplicateCheck": { "run": true, "duplicateFound": false, "matchedPolicyNo": null }
  },

  "gates": {                            // one entry per HITL stage, see 07
    "1": { "status": "approved", "by": "USR-001", "at": "2026-11-13T08:41:02Z",
           "comment": null, "modifications": [] },
    "2": { "status": "pending", "by": null, "at": null, "comment": null, "modifications": [] }
  },

  "sla": { "startedAt": "2026-11-13T08:12:00Z", "targetMinutes": 240,
           "breached": false, "pausedForBrokerInput": false },

  "timeline": [
    { "at": "2026-11-13T08:12:00Z", "actor": "USR-002", "actorRole": "customer",
      "event": "case_created", "label": "Application submitted to broker", "meta": {} }
  ],

  "createdAt": "2026-11-13T08:12:00Z",
  "updatedAt": "2026-11-13T08:44:19Z"
}]
```

### `documents.json`

```jsonc
[{
  "id": "DOC-7f2a1c",
  "caseId": "SUB-2026-004127",
  "claimId": null,
  "uploadedBy": "USR-002",
  "uploadedAt": "2026-11-13T08:12:00Z",
  "originalFilename": "logbook_KDJ483S.jpg",
  "storedPath": "uploads/DOC-7f2a1c.jpg",
  "mimeType": "image/jpeg",
  "sizeBytes": 1842003,
  "pageCount": 1,
  "classifiedAs": "logbook",            // proposal_form | risk_note | logbook | valuation |
                                        // anti_theft | kra_pin | national_id | prior_policy |
                                        // police_abstract | damage_photo | quotation | other
  "classificationConfidence": 0.97,
  "extractionStatus": "extracted",      // queued | extracting | extracted | failed | fallback
  "thumbnailPath": "uploads/DOC-7f2a1c.thumb.png",
  "checklistKey": "logbook"
}]
```

### `extractions.json`

One record per extraction run, so corrections and re-runs are both traceable.

```jsonc
[{
  "id": "EXT-3b91",
  "caseId": "SUB-2026-004127",
  "runAt": "2026-11-13T08:21:44Z",
  "source": "vertex",                   // vertex | fallback
  "model": "gemini-2.5-flash",
  "durationMs": 7420,
  "overallConfidence": 0.91,
  "fields": [
    { "path": "insured.fullName", "label": "Insured name", "group": "customer",
      "value": "Ameya Chauhan", "confidence": 0.98,
      "documentId": "DOC-a", "sourcePage": 1,
      "originalValue": "Ameya Chauhan", "corrected": false, "correctedBy": null },
    { "path": "vehicle.chassisNo", "label": "Chassis number", "group": "vehicle",
      "value": "NZE141-9108812", "confidence": 0.48,
      "documentId": "DOC-b", "sourcePage": 2,
      "originalValue": "NZE141-9108B12", "corrected": true, "correctedBy": "USR-001" }
  ],
  "mismatches": [ /* same shape as case.validation.mismatches */ ],
  "missingItems": ["kra_pin"],
  "rawResponsePath": "data/_raw/EXT-3b91.json"      // kept for the demo's transparency panel
}]
```

Field `group` is one of `customer · vehicle · cover · drivers · history · premium · declaration`
and drives the grouping on the OCR review screen.

### `quotes.json`

```jsonc
[{
  "id": "QT-26-02210",
  "caseId": "SUB-2026-004127",
  "generatedAt": "2026-11-13T09:02:10Z",
  "validUntil": "2026-11-27",
  "options": [
    {
      "id": "OPT-COMP-A", "name": "Comprehensive — Standard", "coverType": "comprehensive",
      "sumInsured": 1250000, "recommended": true,
      "breakdown": {
        "basicPremium": 50000,          // rate 4.0% of sum insured
        "extras": [ { "key": "pvt", "label": "Political violence & terrorism", "amount": 3125 },
                    { "key": "excess_protector", "label": "Excess protector", "amount": 3125 },
                    { "key": "windscreen", "label": "Windscreen (limit 50,000)", "amount": 1500 } ],
        "subtotal": 57750,
        "levies": [ { "key": "training_levy", "label": "Training Levy (0.25%)", "amount": 144 },
                    { "key": "pcf_levy", "label": "PCF Levy (0.25%)", "amount": 144 },
                    { "key": "stamp_duty", "label": "Stamp Duty", "amount": 40 } ],
        "totalPayable": 58078
      },
      "limits": { "thirdPartyProperty": 10000000, "passengerLegalLiability": 3000000,
                  "medical": 50000, "towing": 50000, "windscreen": 50000,
                  "entertainment": 30000, "personalAccident": 500000 },
      "excesses": { "ownDamage": "7.5% of claim, min 20,000", "theft": "10% of value",
                    "youngDriver": 10000 }
    }
  ],
  "status": "sent_to_customer",         // draft | broker_approved | sent_to_customer |
                                        // customer_approved | customer_rejected | expired
  "customerDecision": { "optionId": null, "at": null, "comment": null }
}]
```

### `policies.json`

```jsonc
[{
  "id": "P/MP/26/00418",
  "caseId": "SUB-2026-004127",
  "customerId": "CUS-1001",
  "organisationId": "ORG-SAVANNA",
  "status": "active",                   // pending_payment | active | lapsed | cancelled | expired
  "coverType": "comprehensive",
  "periodFrom": "2026-11-20", "periodTo": "2027-11-19",
  "sumInsured": 1250000,
  "grossPremium": 58078,
  "commission": 5775,                   // 10% of subtotal, not of levies
  "netToInsurer": 52303,
  "vehicle": { /* snapshot of case.vehicle at issue */ },
  "limits": { /* from the selected quote option */ },
  "excesses": { /* … */ },
  "clauses": [ "Agreed value clause", "Political violence & terrorism extension",
               "Excess protector", "Windscreen extension — limit ₹50,000" ],
  "issuedAt": "2026-11-13T10:14:02Z",
  "issuedBy": "USR-001",
  "documents": {
    "schedule":    { "path": "generated/P-MP-26-00418-schedule.pdf",    "generatedAt": "…" },
    "policy":      { "path": "generated/P-MP-26-00418-policy.pdf",      "generatedAt": "…" },
    "certificate": { "path": "generated/P-MP-26-00418-certificate.pdf", "generatedAt": "…",
                     "dmvicRef": "DMVIC/2026/8841203" },
    "debitNote":   { "path": "generated/P-MP-26-00418-debit-note.pdf",  "generatedAt": "…" }
  },
  "debitNoteId": "DN-26-10932",
  "renewalOf": null,
  "endorsements": [],
  "wordingSource": "vertex"             // vertex | fallback — shown on the About page
}]
```

### `debit_notes.json`

```jsonc
[{
  "id": "DN-26-10932",
  "policyId": "P/MP/26/00418",
  "caseId": "SUB-2026-004127",
  "issuedAt": "2026-11-13T10:14:02Z",
  "dueDate": "2026-11-27",
  "grossAmount": 58078,
  "commission": 5775,
  "netAmount": 52303,
  "narration": "Motor Private — KDJ 483S — 20 Nov 26 to 19 Nov 27",
  "customerLeg": { "status": "paid",     "paymentId": "PAY-05101", "paidAt": "…" },
  "insurerLeg":  { "status": "pending",  "paymentId": null,        "paidAt": null },
  "status": "part_settled"              // outstanding | part_settled | settled | overdue
}]
```

### `payments.json`

```jsonc
[{
  "id": "PAY-05101",
  "leg": "customer_to_broker",          // customer_to_broker | broker_to_insurer
  "debitNoteId": "DN-26-10932",
  "policyId": "P/MP/26/00418",
  "claimId": null,                      // set for claim settlement payouts
  "payerId": "CUS-1001", "payerLabel": "Ameya Chauhan",
  "payeeId": "ORG-SAVANNA", "payeeLabel": "Savanna Brokers Ltd",
  "amount": 58078,
  "currency": "INR",
  "method": "mpesa",                    // mpesa | bank_transfer | card
  "methodDetail": { "msisdn": "0711•••982" },
  "status": "confirmed",                // initiated | processing | confirmed | failed | reversed
  "gatewayRef": "QJ73KD91LM",
  "receiptNo": "RCP-77121",
  "initiatedAt": "…", "confirmedAt": "…",
  "reconciliation": { "status": "matched", "matchedAt": "…", "exceptionReason": null },
  "failureReason": null,
  "timeline": [ { "at": "…", "event": "initiated" }, { "at": "…", "event": "gateway_accepted" },
                { "at": "…", "event": "confirmed" }, { "at": "…", "event": "reconciled" } ]
}]
```

### `claims.json`

```jsonc
[{
  "id": "CLM-26-00871",
  "policyId": "P/MP/26/00418",
  "customerId": "CUS-1001",
  "organisationId": "ORG-SAVANNA",
  "intimatedBy": "USR-002", "intimatedAt": "…",
  "incidentDate": "2026-12-04", "incidentTime": "18:40",
  "incidentLocation": "Ngong Road, Nairobi",
  "description": "Rear-ended at a junction; rear bumper and boot damaged.",
  "estimatedLoss": 185000,
  "claimType": "own_damage",            // own_damage | third_party | theft | windscreen
  "status": "under_assessment",         // intimated | registered | awaiting_documents |
                                        // under_assessment | approved | repudiated | settled
  "documentIds": ["DOC-…"],
  "requiredDocuments": [
    { "key": "police_abstract", "label": "Police abstract", "status": "present" },
    { "key": "damage_photos",   "label": "Photographs of damage", "status": "present" },
    { "key": "driving_licence", "label": "Driving licence", "status": "missing" },
    { "key": "repair_quotation","label": "Repair quotation", "status": "present" }
  ],
  "policyValidation": { "policyActive": true, "incidentInPeriod": true,
                        "coverIncludesClaimType": true, "excessApplicable": 20000 },
  "assessment": { "assessorName": "Mwangi Assessors Ltd", "assessedAmount": 162000,
                  "notes": "Bumper replacement, boot panel repair and respray." },
  "settlement": { "assessedAmount": 162000, "excess": 20000, "salvage": 0,
                  "netPayable": 142000, "approvedBy": null, "approvedAt": null,
                  "paymentId": null },
  "duplicateFlag": false,
  "fraudReferral": false,
  "sla": { "startedAt": "…", "targetHours": 72, "breached": false },
  "timeline": [ /* same shape as case.timeline */ ]
}]
```

### `notifications.json`

```jsonc
[{
  "id": "NTF-…",
  "recipientUserId": "USR-002",
  "channel": "in_app",                  // in_app | email | sms  (one record per channel)
  "category": "case",                   // case | quote | policy | payment | claim | system
  "severity": "info",                   // info | success | warning | danger
  "title": "Your quote is ready",
  "body": "Savanna Brokers has sent you 2 cover options for KDJ 483S.",
  "actionLabel": "View quote",
  "actionHref": "/customer/quotes/QT-26-02210",
  "relatedType": "quote", "relatedId": "QT-26-02210",
  "read": false,
  "createdAt": "…",
  "deliveredAt": "…",                   // for email/sms, when the simulated send happened
  "renderedSubject": "APA One Hub — your motor quote",   // email only
  "renderedBody": "Dear Ameya, …"                        // shown in the Outbox viewer
}]
```

### `messages.json` — the case conversation

```jsonc
[{
  "id": "MSG-…",
  "threadType": "case",                 // case | claim
  "threadId": "SUB-2026-004127",
  "fromUserId": "USR-001", "fromRole": "broker",
  "toUserId": "USR-002",
  "body": "I need a clearer photo of the KRA PIN certificate — the one uploaded is cropped.",
  "attachmentDocumentIds": [],
  "requestType": "document_request",    // null | document_request | information_request
  "requestedItems": ["kra_pin"],
  "resolved": false,
  "sentAt": "…", "readAt": null
}]
```

### `tickets.json` (service requests)

```jsonc
[{
  "id": "SR-00321", "raisedBy": "USR-001", "organisationId": "ORG-SAVANNA",
  "category": "query",                  // query | complaint | correction | document_request | technical
  "subject": "Debit note shows wrong period",
  "description": "…", "relatedType": "policy", "relatedId": "P/MP/26/00418",
  "attachmentDocumentIds": [],
  "status": "open",                     // open | in_progress | awaiting_requester | resolved | closed | reopened
  "assignedTeam": "underwriting",
  "slaHours": 24, "slaBreached": false,
  "replies": [ { "at": "…", "byUserId": "…", "body": "…", "internal": false } ],
  "resolutionNote": null, "satisfaction": null,
  "createdAt": "…", "closedAt": null
}]
```

### `audit.json`

```jsonc
[{
  "id": "AUD-…", "at": "…",
  "actorUserId": "USR-001", "actorRole": "broker",
  "action": "gate.approve",             // dotted verb
  "entityType": "case", "entityId": "SUB-2026-004127",
  "summary": "Approved OCR review with 3 corrections",
  "before": { "status": "ocr_review" },
  "after":  { "status": "proposal_review" },
  "correlationId": "c0a8-4f1e-9b2d",
  "ip": "127.0.0.1"
}]
```

### `workflow_runs.json`

```jsonc
[{
  "id": "AE-558120",                    // the requestId
  "workflowId": "WF-02",
  "workflowName": "Document intelligence",
  "correlationId": "c0a8-4f1e-9b2d",
  "idempotencyKey": "SUB-2026-004127:extract:1",
  "entityType": "case", "entityId": "SUB-2026-004127",
  "triggeredBy": "USR-001",
  "status": "completed",                // queued | running | completed | failed | cancelled
  "startedAt": "…", "finishedAt": "…", "durationMs": 7420,
  "steps": [ { "id": "classify", "label": "Classify documents", "status": "done",
               "startedAt": "…", "durationMs": 1840, "detail": "4 documents" } ],
  "systemsTouched": ["VERTEX_AI", "DMS"],
  "logs": [ { "at": "…", "level": "info", "message": "Gemini returned 23 fields" } ],
  "result": { /* workflow specific */ },
  "error": null,
  "retryCount": 0
}]
```

### `ai_outputs.json`

Every Gemini call writes one record. The full schema is in `docs/10-AI-PROMPTS.md` §7. It is
what the UI's **Why?** drawer reads from, so no AI-derived figure can appear on screen
without a corresponding record here.

### `rules.json` — the rule book

Ships ready to use with this specification: 44 rules across rating, loadings, discounts,
extensions, statutory levies, commission, limits, excesses, documentation, underwriting,
claims and compliance. Both the rating engine and every AI prompt read it, so they cannot
disagree. Editable from the Administration screen's **Rule book** page. See
`docs/10-AI-PROMPTS.md` §2.

### `config.json` — everything tunable, editable from the Administration screen

```jsonc
{
  "rating": {
    "comprehensive": { "baseRate": 0.040, "minPremium": 25000 },
    "tpft":          { "baseRate": 0.025, "minPremium": 15000 },
    "third_party":   { "flatPremium": 7500 },
    "extras": {
      "pvt":              { "label": "Political violence & terrorism", "rate": 0.0025 },
      "excess_protector": { "label": "Excess protector",               "rate": 0.0025 },
      "windscreen":       { "label": "Windscreen",   "flat": 1500, "limit": 50000 },
      "entertainment":    { "label": "Entertainment system", "flat": 900, "limit": 30000 },
      "personal_accident":{ "label": "Personal accident",    "flat": 2000 }
    },
    "loadings": {
      "youngDriverUnder25": 0.15,
      "vehicleOver15Years": 0.10,
      "convictionsLast5Years": 0.20,
      "noAntiTheftDevice": 0.05
    },
    "ncdBands": [ { "claimFreeYears": 0, "discount": 0.00 },
                  { "claimFreeYears": 1, "discount": 0.10 },
                  { "claimFreeYears": 2, "discount": 0.15 },
                  { "claimFreeYears": 3, "discount": 0.20 },
                  { "claimFreeYears": 4, "discount": 0.25 } ],
    "commissionRate": 0.10
  },
  "levies": {
    "trainingLevy": { "label": "Training Levy", "rate": 0.0025 },
    "pcfLevy":      { "label": "Policyholders Compensation Fund Levy", "rate": 0.0025 },
    "stampDuty":    { "label": "Stamp Duty", "flat": 40 }
  },
  "checklists": {
    "MOTOR_PRIVATE": {
      "new_business": [
        { "key": "proposal_form", "label": "Proposal form (signed)", "required": true },
        { "key": "logbook",       "label": "Logbook / certificate of registration", "required": true },
        { "key": "kra_pin",       "label": "KRA PIN certificate", "required": true },
        { "key": "national_id",   "label": "National ID / company registration", "required": true },
        { "key": "valuation",     "label": "Valuation report", "required": false,
          "requiredWhen": { "field": "vehicle.estimatedValue", "op": ">", "value": 2000000 } },
        { "key": "anti_theft",    "label": "Anti-theft / tracking certificate", "required": false }
      ],
      "renewal": [
        { "key": "risk_note",     "label": "Risk note", "required": true },
        { "key": "logbook",       "label": "Logbook / certificate of registration", "required": true },
        { "key": "prior_policy",  "label": "Prior policy / NCD proof", "required": false }
      ]
    },
    "CLAIM": [
      { "key": "police_abstract",  "label": "Police abstract", "required": true },
      { "key": "damage_photos",    "label": "Photographs of damage", "required": true },
      { "key": "driving_licence",  "label": "Driving licence", "required": true },
      { "key": "repair_quotation", "label": "Repair quotation", "required": false }
    ]
  },
  "thresholds": {
    "confidenceReviewBelow": 0.90,
    "confidenceBlockBelow": 0.70,
    "makerCheckerSumInsuredAbove": 3000000,
    "makerCheckerPremiumAbove": 200000,
    "completenessIsHardGate": false,          // spec §13 open item — advisory by default
    "claimAuthorityLimit": 250000
  },
  "sla": {
    "extractionMinutes": 10, "underwritingMinutes": 240,
    "quoteMinutes": 120, "claimAssessmentHours": 72, "serviceRequestHours": 24
  },
  "demo": {
    "stepFloorMs": 300,
    "simulateCoreLatencyMs": [400, 1200],
    "injectCoreErrorRate": 0.0,
    "injectPaymentFailure": false
  }
}
```

---

## 3. Seed data

`store/seed.py` runs when `data/` is empty, and `scripts/reset_demo.py` restores it on demand.
Seed enough history that every chart and table has something real to show:

- The 2 users, 1 broker organisation, 1 customer (Ameya), plus **8 further customers** so the
  portfolio and reports look plausible.
- **24 cases** spread across statuses — 3 awaiting the broker, 4 in underwriting, 2 awaiting
  customer approval, 12 issued, 2 rejected, 1 withdrawn. Spread `createdAt` over the last
  10 weeks so trend charts have a curve.
- **18 policies**: 14 active, 2 due for renewal within 60 days, 1 lapsed, 1 cancelled.
- **4 claims**: 1 awaiting documents, 1 under assessment, 1 approved, 1 settled.
- **12 debit notes** with a realistic mix of settled, part-settled, outstanding and 2 overdue.
- **10 payments** across both legs and all three methods, including 1 failed and 1 pending match
  so the reconciliation exception queue is not empty.
- **6 service request tickets**, one of them SLA-breached.
- Notifications and messages consistent with all of the above.
- **Ameya starts with 1 active policy and 1 policy due for renewal**, so his portal is not empty
  on first login, and he can still run the full new-business journey live in the demo.

Seeded documents: generate small placeholder PDFs/PNGs at seed time (reportlab/pillow) so
document links in seeded cases actually open. Mark them `"seeded": true`. **The live demo
journey uses genuinely uploaded files and genuine Vertex extraction** — never a seeded
extraction.

Keep every seeded name, registration number, PIN and phone number obviously fictitious, and
show a `Demo data` chip in the header so nobody mistakes it for live business.


## Case fields added for the proposal review and quote generation (Dec 2026)

```jsonc
"proposal": {                       // set when the broker reviews the proposal form (gate 3)
  "reviewedAt": "2026-12-07T06:22:27Z", "reviewedBy": "USR-001",
  "fingerprint": "3f1c9a0b7d2e4a11",  // of the form's values; a later edit makes the review stale
  "snapshot": { "sections": [ ... ] }, // the form exactly as reviewed: what the underwriter reads
  "pdf": "generated/proposals/SUB-2026-004128-proposal.pdf",
  "submittedAt": "2026-12-07T06:23:02Z" // stamped when gate 3 is approved
},
"quoteDraft": {                     // set when the underwriter presses Generate quotes (gate 4)
  "options": [ ... ], "ruleBookVersion": "2026.11", "amended": false, "amendments": { ... },
  "makerChecker": { "required": false, "reasons": [] },
  "fingerprint": "a81d2c...",       // of the rating input + amendments; a change makes the draft stale
  "generatedAt": "...", "generatedBy": "USR-003"
}
```

The seed (`app/store/seed_life.py`) adds eight Life cases, one at each stage, after all the Motor data so Motor references do not
move. None belongs to the customer login. The two issued ones carry real wording, the four rendered PDFs, a rule-based briefing,
the customer's quote explanation and both message threads.
