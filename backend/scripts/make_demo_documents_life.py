"""Sample LIFE documents for the live demo and for testing Life extraction.

    python scripts/make_demo_documents_life.py [output_dir]      (default: ../demo_documents/life)

Writes, for the demo customer Ameya Chauhan (all details fictitious):
  1_life_proposal_form_signed.jpg   a HANDWRITTEN, photographed Life proposal form, signed
  2_medical_report.pdf              a doctor's medical examination report
  3_beneficiary_form.jpg            a beneficiary / nominee form
  4_national_id.jpg                 the national ID (same card as the motor set)
  5_kra_pin_certificate.pdf         the KRA PIN certificate (same as the motor set)
  6_life_renewal_notice.pdf         a premium / renewal notice for his existing education plan (renewal demo)
By default the proposal form declares a weight of 82 kg where the doctor measured 87 kg, so the
cross-check has a real discrepancy to find (use --no-discrepancy to remove it).

These are drawings made with Pillow/reportlab, not real documents.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_demo_documents as base  # noqa: E402

PERSON = base.PERSON
font, scribble, photographify, rng = base.font, base.scribble, base.photographify, base.rng


def _form(title: str, discrepancy: bool = False):
    W, H = 1240, 1754
    img = Image.new("RGB", (W, H), (250, 248, 241))
    d = ImageDraw.Draw(img)
    printed, bold = font("arial.ttf", 22), font("arialbd.ttf", 24)
    ink = (22, 36, 120)
    hand = font("Inkfree.ttf", 34)

    def field(label: str, value: str, x: int, y: int, w: int) -> None:
        d.text((x, y), label, font=printed, fill=(70, 70, 70))
        lw = int(d.textlength(label, font=printed)) + 14
        d.line([(x + lw, y + 30), (x + w, y + 30)], fill=(120, 120, 120), width=1)
        d.text((x + lw + 6 + rng.randint(-2, 2), y - 8 + rng.randint(-3, 3)), value, font=hand, fill=ink)

    def tick(x: int, y: int, on: bool) -> None:
        d.rectangle([x, y, x + 26, y + 26], outline=(70, 70, 70), width=2)
        if on:
            d.line([(x + 4, y + 14), (x + 11, y + 22), (x + 24, y + 2)], fill=ink, width=4)

    def head(text: str, y: int) -> None:
        d.text((60, y), text, font=bold, fill=(30, 30, 30))

    d.rectangle([40, 40, W - 40, 130], fill=(190, 40, 70))
    d.text((W / 2, 70), "APA LIFE ASSURANCE", font=font("arialbd.ttf", 38), fill="white", anchor="mm")
    d.text((W / 2, 110), title, font=bold, fill="white", anchor="mm")
    return img, d, field, tick, head, printed, hand, ink


def proposal(path: Path, discrepancy: bool) -> None:
    img, d, field, tick, head, printed, _hand, _ink = _form("LIFE INSURANCE PROPOSAL FORM")
    head("SECTION 1 · PARTICULARS OF PROPOSER", 160)
    field("Full Name:", PERSON["name_title"], 60, 205, 1180)
    field("Date of Birth:", PERSON["dob"], 60, 255, 600)
    field("Sex:", "Male", 680, 255, 500)
    field("Marital Status:", "Married", 60, 305, 600)
    field("Nationality:", "Kenyan", 680, 305, 500)
    field("National ID No:", PERSON["id"], 60, 355, 600)
    field("KRA PIN:", PERSON["pin"], 680, 355, 500)
    field("Occupation:", PERSON["occupation"], 60, 405, 600)
    field("Employer:", "Savanna Digital Ltd", 680, 405, 500)
    field("Annual Income (Rs.):", "3,600,000", 60, 455, 600)
    field("Tel (Mobile):", PERSON["phone"], 680, 455, 500)
    field("Email:", PERSON["email"], 60, 505, 600)
    field("Postal Address:", f"{PERSON['box']}  {PERSON['code']}  {PERSON['town']}", 680, 505, 560)

    head("SECTION 2 · PLAN APPLIED FOR", 580)
    d.text((60, 630), "Plan:", font=printed, fill=(70, 70, 70))
    for i, (lab, on) in enumerate((("Term Life", True), ("Whole Life", False), ("Endowment", False), ("Education", False))):
        x = 150 + i * 270
        tick(x, 626, on)
        d.text((x + 36, 628), lab, font=printed, fill=(70, 70, 70))
    field("Sum Assured (Rs.):", "5,000,000", 60, 690, 600)
    field("Term (years):", "20", 680, 690, 500)
    field("Premium frequency:", "Monthly", 60, 740, 600)
    field("Commencement Date:", "01/12/2026", 680, 740, 560)

    head("SECTION 3 · LIFESTYLE", 820)
    field("Height (cm):", "178", 60, 868, 600)
    field("Weight (kg):", "82" if discrepancy else "87", 680, 868, 500)
    d.text((60, 920), "Do you smoke?   Yes", font=printed, fill=(70, 70, 70))
    tick(300, 916, False)
    d.text((360, 920), "No", font=printed, fill=(70, 70, 70))
    tick(400, 916, True)
    field("Alcohol:", "Social", 680, 916, 500)
    field("Hazardous pursuits:", "None", 60, 970, 1120)

    head("SECTION 4 · HEALTH", 1050)
    field("Existing conditions:", "None", 60, 1098, 1120)
    field("Current medication:", "None", 60, 1148, 1120)
    field("Family history:", "Father: hypertension", 60, 1198, 1120)
    d.text((60, 1250), "Ever declined, postponed or rated up by an insurer?   Yes", font=printed, fill=(70, 70, 70))
    tick(760, 1246, False)
    d.text((820, 1250), "No", font=printed, fill=(70, 70, 70))
    tick(860, 1246, True)

    head("SECTION 5 · BENEFICIARIES", 1330)
    field("1. Name:", "Meera Chauhan", 60, 1378, 560)
    field("Relationship:", "Spouse", 640, 1378, 360)
    field("Share %:", "70", 1020, 1378, 200)
    field("2. Name:", "Aarav Chauhan", 60, 1428, 560)
    field("Relationship:", "Child", 640, 1428, 360)
    field("Share %:", "30", 1020, 1428, 200)

    head("DECLARATION", 1510)
    d.text((60, 1550), "I declare that the above statements are true and complete to the best of my knowledge.",
           font=font("arial.ttf", 20), fill=(70, 70, 70))
    field("Signature:", "", 60, 1620, 600)
    scribble(d, 230, 1620, 300)
    field("Date:", "13/11/2026", 700, 1620, 480)
    photographify(img, 0.9, shadow=0.2, noise=8).save(path, "JPEG", quality=86)


def beneficiary_form(path: Path) -> None:
    img, d, field, _tick, head, _printed, _hand, _ink = _form("BENEFICIARY / NOMINEE FORM")
    head("POLICY HOLDER", 160)
    field("Name:", PERSON["name_title"], 60, 205, 1180)
    field("National ID No:", PERSON["id"], 60, 255, 1180)
    head("NOMINATED BENEFICIARIES", 340)
    rows = [("Meera Chauhan", "Spouse", "14/02/1992", "29876543", "70"), ("Aarav Chauhan", "Child", "03/09/2019", "-", "30")]
    y = 390
    for i, (n, rel, dob, idn, share) in enumerate(rows, 1):
        field(f"{i}. Full name:", n, 60, y, 1180)
        field("Relationship:", rel, 60, y + 50, 560)
        field("Date of birth:", dob, 640, y + 50, 560)
        field("ID number:", idn, 60, y + 100, 560)
        field("Share (%):", share, 640, y + 100, 560)
        y += 200
    head("SIGNATURE", 900)
    field("Signed:", "", 60, 950, 600)
    scribble(d, 200, 950, 300)
    field("Date:", "13/11/2026", 700, 950, 480)
    photographify(img, -0.7, shadow=0.18, noise=7).save(path, "JPEG", quality=86)


def medical_report(path: Path, discrepancy: bool) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setFillColor(HexColor("#0E6E6E"))
    c.rect(0, h - 90, w, 90, fill=1, stroke=0)
    c.setFillColor(HexColor("#FFFFFF"))
    c.setFont("Helvetica-Bold", 20)
    c.drawString(40, h - 45, "NAIROBI WELLNESS CLINIC")
    c.setFont("Helvetica", 12)
    c.drawString(40, h - 68, "Medical Examination Report for Life Insurance")
    c.setFillColor(HexColor("#111111"))
    rows = [("Patient name", PERSON["name"]), ("Date of birth", PERSON["dob"]), ("National ID", PERSON["id"]),
            ("Examination date", "10/11/2026"), ("Examining doctor", "Dr. Wanjiku Mwangi"), ("Facility", "Nairobi Wellness Clinic, Kilimani"),
            ("Height (cm)", "178"), ("Weight (kg)", "87" if discrepancy else "87"), ("BMI", "27.5"), ("Blood pressure", "128/82"),
            ("Pulse", "72 bpm"), ("Urinalysis", "Normal"), ("Conditions found", "None"),
            ("Recommendation", "Acceptable at standard rates")]
    y = h - 140
    for k, v in rows:
        c.setFont("Helvetica", 11)
        c.setFillColor(HexColor("#555555"))
        c.drawString(40, y, k)
        c.setFont("Helvetica-Bold", 12)
        c.setFillColor(HexColor("#111111"))
        c.drawString(210, y, v)
        c.line(40, y - 8, w - 40, y - 8)
        y -= 32
    c.setFont("Helvetica", 10)
    c.drawString(40, y - 24, "Examiner signature:")
    c.setStrokeColor(HexColor("#1B2A78"))
    c.setLineWidth(1.6)
    p = c.beginPath()
    p.moveTo(160, y - 26)
    for i in range(1, 30):
        p.lineTo(160 + i * 4, y - 26 + (10 if i % 2 else -6) * (1 - i / 40))
    c.drawPath(p, stroke=1, fill=0)
    c.setStrokeColor(HexColor("#0E6E6E"))
    c.circle(w - 120, y - 20, 34, stroke=1, fill=0)
    c.setFont("Helvetica-Bold", 8)
    c.drawCentredString(w - 120, y - 18, "NAIROBI WELLNESS")
    c.drawCentredString(w - 120, y - 28, "CLINIC")
    c.setFillColor(HexColor("#555555"))
    c.setFont("Helvetica", 8)
    c.drawString(40, 40, "Demo document: fictitious data.")
    c.showPage()
    c.save()


def renewal_notice(path: Path) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setFillColor(HexColor("#B8284A"))
    c.rect(0, h - 90, w, 90, fill=1, stroke=0)
    c.setFillColor(HexColor("#FFFFFF"))
    c.setFont("Helvetica-Bold", 20)
    c.drawString(40, h - 45, "APA LIFE ASSURANCE")
    c.setFont("Helvetica", 12)
    c.drawString(40, h - 68, "Premium & Renewal Notice")
    c.setFillColor(HexColor("#111111"))
    rows = [("Policy holder", PERSON["name"]), ("Policy number", "P/LF/25/00001"), ("Plan", "Education Plan"),
            ("Sum assured (Rs.)", "1,500,000"), ("Term (years)", "12"), ("Renewal date", "08/12/2026"),
            ("Premium due (Rs.)", "22,500"), ("Premium frequency", "Annual"), ("Beneficiary 1", "Aarav Chauhan, Child, 100%"),
            ("Any change in health since last renewal?", "No")]
    y = h - 140
    for k, v in rows:
        c.setFont("Helvetica", 11)
        c.setFillColor(HexColor("#555555"))
        c.drawString(40, y, k)
        c.setFont("Helvetica-Bold", 12)
        c.setFillColor(HexColor("#111111"))
        c.drawString(260, y, v)
        c.line(40, y - 8, w - 40, y - 8)
        y -= 32
    c.setFont("Helvetica", 11)
    c.drawString(40, y - 24, "Signed by policy holder:")
    c.setStrokeColor(HexColor("#1B2A78"))
    c.setLineWidth(1.6)
    p = c.beginPath()
    p.moveTo(200, y - 26)
    for i in range(1, 30):
        p.lineTo(200 + i * 4, y - 26 + (10 if i % 2 else -6) * (1 - i / 40))
    c.drawPath(p, stroke=1, fill=0)
    c.drawString(40, y - 60, "Date: 13/11/2026")
    c.setFillColor(HexColor("#555555"))
    c.setFont("Helvetica", 8)
    c.drawString(40, 40, "Demo document: fictitious data.")
    c.showPage()
    c.save()


def main() -> None:
    default = Path(__file__).resolve().parents[2] / "demo_documents" / "life"
    out = Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else default
    out.mkdir(parents=True, exist_ok=True)
    discrepancy = "--no-discrepancy" not in sys.argv
    proposal(out / "1_life_proposal_form_signed.jpg", discrepancy)
    medical_report(out / "2_medical_report.pdf", discrepancy)
    beneficiary_form(out / "3_beneficiary_form.jpg")
    base.national_id(out / "4_national_id.jpg")
    base.kra_pin(out / "5_kra_pin_certificate.pdf")
    renewal_notice(out / "6_life_renewal_notice.pdf")
    print(f"Wrote 6 sample life documents to {out}")
    print("  discrepancy: proposal form weight 82 kg, medical report 87 kg" if discrepancy else "  no planted discrepancy")


if __name__ == "__main__":
    main()
