"""The four documents a policy produces, as real printable PDFs: schedule, policy document, certificate and debit note.

Every figure printed here comes from the policy record (itself built from the accepted quote); the wording is the prose with its
tokens already replaced. Nothing is computed in this module.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.ai.wording import dmy, rs
from app.products import LIFE, LIFE_PLAN_LABEL, product_of, vehicle_type_label

Rec = dict[str, Any]

NAVY = colors.HexColor("#12305f")
ORANGE = colors.HexColor("#c4470f")
INK = colors.HexColor("#1b2430")
MUTED = colors.HexColor("#5b6675")
RULE = colors.HexColor("#d5dbe3")
SOFT = colors.HexColor("#f2f5f9")

_base = getSampleStyleSheet()
BODY = ParagraphStyle("body", parent=_base["BodyText"], fontName="Helvetica", fontSize=9.6, leading=13.4, textColor=INK, spaceAfter=5)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8, leading=10.5, textColor=MUTED)
H1 = ParagraphStyle("h1", parent=BODY, fontName="Helvetica-Bold", fontSize=17, leading=21, textColor=NAVY, spaceAfter=2)
H2 = ParagraphStyle("h2", parent=BODY, fontName="Helvetica-Bold", fontSize=10.5, leading=14, textColor=NAVY, spaceBefore=9, spaceAfter=4)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=9, leading=12, spaceAfter=0)
CELLB = ParagraphStyle("cellb", parent=CELL, fontName="Helvetica-Bold")
CENTER = ParagraphStyle("center", parent=BODY, alignment=TA_CENTER)


def _esc(s: Any) -> str:
    return str(s if s is not None else "—").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _doc(path: Path, title: str, policy_no: str) -> tuple[SimpleDocTemplate, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=34 * mm, bottomMargin=20 * mm,
                            title=f"{title} {policy_no}", author="ACMA Insurance")

    def chrome(canvas: Any, d: Any) -> None:
        w, h = A4
        canvas.saveState()
        canvas.setFillColor(NAVY)
        canvas.rect(0, h - 26 * mm, w, 26 * mm, stroke=0, fill=1)
        canvas.setFillColor(ORANGE)
        canvas.rect(0, h - 27.2 * mm, w, 1.2 * mm, stroke=0, fill=1)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 15)
        canvas.drawString(18 * mm, h - 14 * mm, "ACMA Insurance")
        canvas.setFont("Helvetica", 8.5)
        canvas.drawString(18 * mm, h - 19.5 * mm, "ACMA Insurance  ·  India")
        canvas.setFont("Helvetica-Bold", 10.5)
        canvas.drawRightString(w - 18 * mm, h - 14 * mm, title.upper())
        canvas.setFont("Helvetica", 8.5)
        canvas.drawRightString(w - 18 * mm, h - 19.5 * mm, policy_no)
        canvas.setFillColor(MUTED)
        canvas.setFont("Helvetica", 7.5)
        canvas.drawString(18 * mm, 11 * mm, f"{title}  ·  {policy_no}  ·  Issued through ACMA One Hub")
        canvas.drawRightString(w - 18 * mm, 11 * mm, f"Page {d.page}")
        canvas.setStrokeColor(RULE)
        canvas.line(18 * mm, 15 * mm, w - 18 * mm, 15 * mm)
        canvas.restoreState()

    return doc, chrome


def _kv(rows: list[tuple[str, Any]], widths: tuple[float, float] = (48 * mm, 126 * mm)) -> Table:
    t = Table([[Paragraph(_esc(k), SMALL), Paragraph(_esc(v), CELLB)] for k, v in rows if v not in (None, "")], colWidths=widths)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
                           ("TOPPADDING", (0, 0), (-1, -1), 3.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5), ("LEFTPADDING", (0, 0), (-1, -1), 2)]))
    return t


def _grid(head: list[str], rows: list[list[Any]], widths: list[float], right: tuple[int, ...] = ()) -> Table:
    data = [[Paragraph(f"<b>{_esc(h)}</b>", CELL) for h in head]] + [[Paragraph(_esc(c), CELL) for c in r] for r in rows]
    t = Table(data, colWidths=widths, repeatRows=1)
    style = [("BACKGROUND", (0, 0), (-1, 0), SOFT), ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("TOPPADDING", (0, 0), (-1, -1), 3.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5)]
    for c in right:
        style.append(("ALIGN", (c, 0), (c, -1), "RIGHT"))
    t.setStyle(TableStyle(style))
    return t


def _premium_table(b: Rec, *, internal: bool = False) -> Table:
    life = "idv" not in b
    rows: list[list[Any]] = []
    if life or b.get("basicPremium"):
        rows.append(["Basic premium" if life else "Own damage premium (IDV x OD rate)", rs(b["basicPremium"])])
    for l in b.get("loadings", []):
        amt = int(l["amount"])
        rows.append([l["label"], f"- {rs(-amt)}" if amt < 0 else rs(amt)])
    if (b.get("ncd") or {}).get("amount"):
        rows.append([f"No Claim Bonus ({b['ncd']['rate'] * 100:g}%)" if not life else "No-claim discount", f"- {rs(b['ncd']['amount'])}"])
    rows += [[e["label"], rs(e["amount"])] for e in b.get("extras", [])]
    rows.append(["Net premium", rs(b["subtotal"])])
    rows += [[l["label"], rs(l["amount"])] for l in b.get("levies", [])]
    rows.append(["TOTAL PAYABLE", rs(b["totalPayable"])])
    if internal:
        rows += [["Suggested broker payout (paid by APA after the premium is received)", rs(b["commission"])], ["APA'S SHARE", rs(b["netToInsurer"])]]
    t = _grid(["Premium", "Amount"], rows, [128 * mm, 46 * mm], right=(1,))
    bold = [i + 1 for i, r in enumerate(rows) if str(r[0]).isupper() or r[0] == "Net premium"]
    t.setStyle(TableStyle([("FONTNAME", (0, i), (-1, i), "Helvetica-Bold") for i in bold] + [("BACKGROUND", (0, i), (-1, i), SOFT) for i in bold]))
    return t


def _insured_block(policy: Rec, party: Rec) -> list[tuple[str, Any]]:
    return [("Policy number", policy["id"]), ("Insured", party["customerName"]), ("Address", party.get("address")),
            ("PAN", party.get("kraPin")), ("Intermediary", party["brokerName"]),
            ("Period of insurance", f"{dmy(policy['periodFrom'])} to {dmy(policy['periodTo'])}"), ("Date of issue", dmy(policy.get("issuedAt") or policy.get("draftedAt")))]


def _benefit_text(policy: Rec) -> list[tuple[str, Any]]:
    life = policy.get("life") or {}
    return [("Plan", LIFE_PLAN_LABEL.get(str(life.get("planType")), "Life plan")), ("Sum assured (death benefit)", rs(policy["sumInsured"])),
            ("Term", f"{life['termYears']} years" if life.get("termYears") else "As stated in the plan"),
            ("Premium frequency", str(life.get("premiumFrequency") or "annual").replace("_", " ").title())]


# ---------------------------------------------------------------------------
# 1 · Schedule
# ---------------------------------------------------------------------------

def render_schedule(path: Path, policy: Rec, party: Rec, wording: Rec) -> None:
    doc, chrome = _doc(path, "Policy Schedule", policy["id"])
    life = product_of(policy) == LIFE
    el: list[Any] = [Paragraph("Policy Schedule" if not life else "Life Policy Schedule", H1),
                     Paragraph(_esc(wording["preamble"]), BODY), Spacer(1, 3)]
    el += [Paragraph("The Insured and the policy", H2), _kv(_insured_block(policy, party))]
    if life:
        el += [Paragraph("The cover", H2), _kv(_benefit_text(policy))]
        bens = (policy.get("life") or {}).get("beneficiaries") or []
        el += [Paragraph("Beneficiaries", H2)]
        el += [_grid(["Name", "Relationship", "Share"], [[x.get("fullName"), x.get("relationship"), f"{x.get('share')}%"] for x in bens], [80 * mm, 60 * mm, 34 * mm], right=(2,))
               if bens else Paragraph("No beneficiary has been nominated yet. The Insured can name one through the intermediary at any time.", BODY)]
        if policy.get("extrasLabels"):
            el += [Paragraph("Riders in force", H2), Paragraph(_esc(", ".join(policy["extrasLabels"])), BODY)]
    else:
        v = policy.get("vehicle") or {}
        el += [Paragraph("The vehicle", H2), _kv([
            ("Type of vehicle", vehicle_type_label(v.get("vehicleType"))), ("Registration number", v.get("registrationNo")),
            ("Make and model", " ".join(filter(None, [v.get("make"), v.get("model")]))), ("Body type", v.get("bodyType")),
            ("Year of manufacture", v.get("yearOfManufacture")), ("Chassis number", v.get("chassisNo")), ("Engine number", v.get("engineNo")),
            ("Engine capacity", f"{v['cubicCapacity']} cc" if v.get("cubicCapacity") else None)])]
        el += [Paragraph("The cover", H2), _kv([("Cover", policy.get("optionName") or policy.get("coverType")),
                                               ("Insured Declared Value (IDV)", rs(policy["sumInsured"]) if policy["sumInsured"] else "Not applicable (third-party only)")])]
        names = {"idv": "Own damage, up to the IDV", "thirdPartyProperty": "Third-party property damage", "ownerDriverPA": "Compulsory PA (owner-driver)"}
        lim = policy.get("limits") or {}
        rows = [[names.get(k, k), rs(val) if isinstance(val, (int, float)) else str(val)] for k, val in lim.items() if k != "thirdPartyInjury"]
        if "thirdPartyInjury" in lim:
            rows.append(["Third-party death and bodily injury", "Unlimited (Motor Vehicles Act 1988)"])
        el += [Paragraph("Limits of liability", H2), _grid(["Limit", "Amount"], rows, [128 * mm, 46 * mm], right=(1,))]
        exc = policy.get("excesses") or {}
        if exc:
            el += [Paragraph("Deductions on an own-damage claim", H2), _kv([("Compulsory deductible", str(exc.get("compulsoryDeductible", "")).replace("₹", "Rs. ") or None),
                                                                           ("Depreciation on parts", exc.get("partsDepreciation"))])]
    el += [Paragraph("Premium", H2), _premium_table(policy["breakdown"])]
    if policy.get("clauses"):
        el += [Paragraph("Clauses and extensions that apply", H2)]
        el += [Paragraph("• " + _esc(c), BODY) for c in policy["clauses"]]
    el += [Spacer(1, 8), Paragraph(_esc(wording["statutoryNotice"]), SMALL), Paragraph(_esc(wording["intermediaryNotice"]), SMALL)]
    doc.build(el, onFirstPage=chrome, onLaterPages=chrome)


# ---------------------------------------------------------------------------
# 2 · Policy document
# ---------------------------------------------------------------------------

def render_policy(path: Path, policy: Rec, party: Rec, wording: Rec) -> None:
    doc, chrome = _doc(path, "Policy Document", policy["id"])
    el: list[Any] = [Paragraph("Policy Document", H1), Paragraph(f"Policy {policy['id']}  ·  {_esc(party['customerName'])}", SMALL), Spacer(1, 6),
                     Paragraph(_esc(wording["preamble"]), BODY), Paragraph("The cover", H2)]
    for para in str(wording["coverDescription"]).split("\n"):
        if para.strip():
            el.append(Paragraph(_esc(para), BODY))
    el.append(Paragraph("Clauses", H2))
    for i, c in enumerate(wording.get("clauses", []), 1):
        el.append(KeepTogether([Paragraph(f"<b>{i}. {_esc(c['title'])}</b>", BODY), Paragraph(_esc(c["body"]), BODY)]))
    el.append(Paragraph("Conditions precedent", H2))
    el += [Paragraph(f"{i}. {_esc(x)}", BODY) for i, x in enumerate(wording.get("conditionsPrecedent", []), 1)]
    el.append(Paragraph("General exceptions", H2))
    el += [Paragraph(f"{i}. {_esc(x)}", BODY) for i, x in enumerate(wording.get("generalExceptions", []), 1)]
    el += [Paragraph("Claims procedure", H2), Paragraph(_esc(wording["claimsProcedure"]), BODY),
           Paragraph("Statutory notice", H2), Paragraph(_esc(wording["statutoryNotice"]), BODY),
           Paragraph("Intermediary", H2), Paragraph(_esc(wording["intermediaryNotice"]), BODY), Spacer(1, 22),
           HRFlowable(width=60 * mm, thickness=0.6, color=INK, hAlign="LEFT"), Paragraph("Authorised signatory, ACMA Insurance", SMALL)]
    doc.build(el, onFirstPage=chrome, onLaterPages=chrome)


# ---------------------------------------------------------------------------
# 3 · Certificate (motor certificate of insurance, or life certificate of assurance)
# ---------------------------------------------------------------------------

def render_certificate(path: Path, policy: Rec, party: Rec, cert: Rec) -> None:
    life = product_of(policy) == LIFE
    doc, chrome = _doc(path, "Certificate of Assurance" if life else "Certificate of Insurance", policy["id"])
    el: list[Any] = [Paragraph("Certificate of Assurance" if life else "Certificate of Insurance", H1),
                     Paragraph("Life" if life else "Motor vehicle · compulsory insurance of road traffic risks", SMALL), Spacer(1, 8)]
    if life:
        el += [_kv([("Certificate / policy number", policy["id"]), ("Life assured", party["customerName"]), *_benefit_text(policy),
                    ("Commencement", dmy(policy["periodFrom"])), ("Next renewal", dmy(policy["periodTo"])), ("Intermediary", party["brokerName"])])]
        el += [Spacer(1, 10), Paragraph(_esc(cert["certificationStatement"]), BODY), Paragraph(_esc(cert["validityNote"]), BODY)]
    else:
        v = policy.get("vehicle") or {}
        el += [_kv([("Certificate / policy number", policy["id"]), ("Insured", party["customerName"]),
                    ("Registration number", v.get("registrationNo")), ("Make and model", " ".join(filter(None, [v.get("make"), v.get("model")]))),
                    ("Chassis number", v.get("chassisNo")), ("Engine number", v.get("engineNo")), ("Type of vehicle", vehicle_type_label(v.get("vehicleType"))),
                    ("Effective from", dmy(policy["periodFrom"])), ("Expires on", dmy(policy["periodTo"])),
                    ("IIB / VAHAN reference", (policy.get("documents", {}).get("certificate") or {}).get("dmvicRef") or policy.get("dmvicRef"))])]
        el += [Paragraph("Persons or classes of persons entitled to drive", H2), Paragraph(_esc(cert["personsEntitledToDrive"]), BODY),
               Paragraph("Limitations as to use", H2), Paragraph(_esc(cert["limitationsAsToUse"]), BODY),
               Paragraph("Certification", H2), Paragraph(_esc(cert["certificationStatement"]), BODY), Paragraph(_esc(cert["validityNote"]), BODY)]
        if cert.get("dmvicNote"):
            el.append(Paragraph(_esc(cert["dmvicNote"]), BODY))
    el += [Spacer(1, 18), Paragraph(_esc(cert["fraudWarning"]), SMALL), Spacer(1, 18),
           HRFlowable(width=60 * mm, thickness=0.6, color=INK, hAlign="LEFT"), Paragraph("Authorised signatory, ACMA Insurance", SMALL)]
    doc.build(el, onFirstPage=chrome, onLaterPages=chrome)


# ---------------------------------------------------------------------------
# 4 · Debit note
# ---------------------------------------------------------------------------

def render_debit_note(path: Path, policy: Rec, note: Rec, party: Rec) -> None:
    doc, chrome = _doc(path, "Debit Note", note["id"])
    el: list[Any] = [Paragraph("Debit Note", H1), Paragraph(f"Raised on {dmy(note['issuedAt'])}", SMALL), Spacer(1, 6),
                     _kv([("Debit note", note["id"]), ("Payable to", "ACMA Insurance (directly, through APA's payment link)"), ("Policy", policy["id"]),
                          ("Insured", party["customerName"]), ("Intermediary", party["brokerName"]),
                          ("Narration", note["narration"]), ("Premium due by", dmy(note["dueDate"]))]),
                     Paragraph("What is owed", H2), _premium_table(policy["breakdown"], internal=True), Spacer(1, 8),
                     Paragraph("The customer pays the total, including GST, to ACMA Insurance directly. No risk is assumed until the premium is received "
                               "(Insurance Act 1938, section 64VB). APA then decides and pays the intermediary's payout.", SMALL)]
    doc.build(el, onFirstPage=chrome, onLaterPages=chrome)


def render_receipt(path: Path, payment: Rec, rows: list[Rec], method_label: str, claim: Rec | None = None) -> None:
    """The receipt for a confirmed payment: either leg; for a claim settlement, the payment advice. Every figure is the record's own."""
    payout_leg = payment["leg"] == "insurer_to_broker"
    if claim is not None:
        s = claim.get("settlement") or {}
        doc, chrome = _doc(path, "Payment Advice", payment.get("receiptNo") or payment["id"])
        detail = payment.get("methodDetail") or {}
        how = method_label + (f" · {detail['vpa']}" if detail.get("vpa") else f" · {detail['reference']}" if detail.get("reference") else "")
        lines = [["Assessed amount", rs(s.get("assessedAmount", 0))], ["Less depreciation and compulsory deductible", f"- {rs(s.get('excess', 0))}"]]
        if s.get("salvage"):
            lines.append(["Less salvage retained", f"- {rs(s['salvage'])}"])
        lines.append(["NET SETTLEMENT PAID", rs(payment["amount"])])
        t = _grid(["Settlement", "Amount"], lines, [128 * mm, 46 * mm], right=(1,))
        t.setStyle(TableStyle([("FONTNAME", (0, len(lines)), (-1, len(lines)), "Helvetica-Bold"), ("BACKGROUND", (0, len(lines)), (-1, len(lines)), SOFT)]))
        el = [Paragraph("Claim payment advice", H1), Paragraph(f"Paid on {dmy(payment.get('confirmedAt'))}", SMALL), Spacer(1, 6),
              _kv([("Advice", payment.get("receiptNo")), ("Payment", payment["id"]), ("Claim", claim["id"]), ("Policy", claim.get("policyId")),
                   ("Paid to", payment.get("payeeLabel")), ("Paid by", payment.get("payerLabel")), ("Method", how), ("Gateway reference", payment.get("gatewayRef"))]),
              Paragraph("How the amount was worked out", H2), t, Spacer(1, 8),
              Paragraph("Settlement equals the assessed loss less depreciation on parts and the compulsory deductible, less any salvage retained (rule MP-CLM-02). "
                        "This advice confirms the payment in full and final settlement of the claim above.", SMALL)]
        doc.build(el, onFirstPage=chrome, onLaterPages=chrome)
        return
    doc, chrome = _doc(path, "Receipt", payment.get("receiptNo") or payment["id"])
    detail = payment.get("methodDetail") or {}
    how = method_label + (f" · {detail['vpa']}" if detail.get("vpa") else f" · {detail['reference']}" if detail.get("reference") else "")
    el: list[Any] = [
        Paragraph("Payout advice" if payout_leg else "Premium receipt", H1),
        Paragraph(f"Received on {dmy(payment.get('confirmedAt'))}", SMALL), Spacer(1, 6),
        _kv([("Receipt" if not payout_leg else "Advice", payment.get("receiptNo")), ("Payment", payment["id"]), ("Paid by", payment.get("payerLabel")),
             ("Paid to", payment.get("payeeLabel")), ("Method", how), ("Gateway reference", payment.get("gatewayRef")),
             ("Amount", rs(payment["amount"]))]),
        Paragraph("Applied to", H2),
    ]
    if payout_leg:
        el.append(_grid(["Debit note", "Policy", "Insured", "Premium received", "Payout"],
                        [[r["debitNote"], r["policy"], r["insured"], rs(r["gross"]), rs(r.get("payout") if r.get("payout") is not None else r["commission"])] for r in rows],
                        [28 * mm, 32 * mm, 44 * mm, 36 * mm, 34 * mm], right=(3, 4)))
        el.append(Spacer(1, 6))
        el.append(Paragraph("ACMA Insurance pays the intermediary the payout it decided on each premium received, by bank transfer.", SMALL))
    else:
        el.append(_grid(["Debit note", "Policy", "Cover", "Amount"],
                        [[r["debitNote"], r["policy"], r["subject"], rs(r["gross"])] for r in rows],
                        [32 * mm, 36 * mm, 66 * mm, 40 * mm], right=(3,)))
        el.append(Spacer(1, 6))
        el.append(Paragraph("Premium, including GST, received by ACMA Insurance directly (Insurance Act 1938, section 64VB). The policy is in force from the date "
                            "of this receipt for the period shown on the schedule.", SMALL))
    doc.build(el, onFirstPage=chrome, onLaterPages=chrome)


def _proposal_value(row: Rec) -> str:
    v = row.get("value")
    if v in (None, ""):
        return "—"
    if row.get("display"):
        return str(row["display"])
    if row.get("kind") == "money":
        try:
            return rs(v)
        except (TypeError, ValueError):
            return str(v)
    if row.get("kind") == "date":
        try:
            return dmy(str(v))
        except ValueError:
            return str(v)
    return str(v)


def _proposal_source(row: Rec) -> str:
    s = row.get("source") or {}
    if s.get("kind") == "document":
        conf = s.get("confidence")
        tail = f" ({conf * 100:.0f}%)" if isinstance(conf, (int, float)) else ""
        return f"{s.get('docLabel', 'Document')}{tail}{', corrected' if s.get('corrected') else ''}"
    return {"intake": "Declared on the application", "broker": "Entered by the broker", "empty": "—"}.get(str(s.get("kind")), "—")


def render_proposal(path: Path, case: Rec, form: Rec, customer: Rec, org: Rec, *, reviewed_by: str, reviewed_at: str) -> None:
    """The completed proposal form the broker submits to the insurer: every answer, and where it came from. No price."""
    doc, chrome = _doc(path, "Proposal form", case["id"])
    story: list[Any] = [
        Paragraph(f"{_esc(form.get('productLabel', 'Insurance'))} insurance proposal", H1),
        Paragraph(f"{'Renewal' if form.get('businessType') == 'renewal' else 'New business'}  ·  Proposer: {_esc(customer.get('fullName'))}"
                  f"  ·  Intermediary: {_esc(org.get('name'))}", SMALL),
        Spacer(1, 4),
    ]
    for sec in form.get("sections", []):
        rows = [[Paragraph(_esc(r["label"] + (" *" if r.get("required") else "")), SMALL), Paragraph(_esc(_proposal_value(r)), CELLB),
                 Paragraph(_esc(_proposal_source(r)), SMALL)] for r in sec["fields"]]
        t = Table(rows, colWidths=[52 * mm, 70 * mm, 52 * mm])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
                               ("TOPPADDING", (0, 0), (-1, -1), 3.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.2),
                               ("LEFTPADDING", (0, 0), (-1, -1), 2)]))
        story += [KeepTogether([Paragraph(_esc(sec["title"]), H2), t])]
    story += [
        Spacer(1, 8), HRFlowable(width="100%", thickness=0.5, color=RULE), Spacer(1, 4),
        Paragraph("* Required by the insurer. No premium is shown: the insurer prices the risk after underwriting.", SMALL),
        Paragraph(f"Reviewed and submitted by {_esc(reviewed_by)} ({_esc(org.get('name'))}) on {dmy(reviewed_at)}. "
                  f"Fingerprint {form.get('fingerprint', '')}.", SMALL),
    ]
    doc.build(story, onFirstPage=chrome, onLaterPages=chrome)
