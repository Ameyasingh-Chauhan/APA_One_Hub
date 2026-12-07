"""Sample CLAIM documents for the live demo (Phase 8), for Ameya Chauhan's Mazda CX-5, KDA 771P (policy P/MP/26/00408).

    python scripts/make_claim_documents.py [output_root]      (default: ../demo_documents)

Writes claim/1_police_abstract.pdf, 2_damage_photo_rear.jpg, 3_driving_licence.jpg, 4_repair_quotation.pdf for a rear-end
collision on Ngong Road on 10 Nov 2026. The quotation totals Rs. 1,85,600 including GST. All details are fictitious drawings.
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
import make_demo_documents_v2 as v2  # noqa: E402

PERSON = base.PERSON
REG, CAR = "KDA 771P", "Mazda CX-5"
DATE, PLACE = "10/11/2026", "Ngong Road, near Adams Arcade, Nairobi"


def _footer(c: canvas.Canvas) -> None:
    c.setFillColor(HexColor("#555555"))
    c.setFont("Helvetica", 8)
    c.drawString(40, 40, "Demo document: fictitious data.")


def police_abstract(path: Path) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setFillColor(HexColor("#1d2b4f"))
    c.rect(0, h - 80, w, 80, stroke=0, fill=1)
    c.setFillColor(HexColor("#ffffff"))
    c.setFont("Helvetica-Bold", 18)
    c.drawString(40, h - 42, "NATIONAL POLICE SERVICE")
    c.setFont("Helvetica", 11)
    c.drawString(40, h - 62, "Police Abstract  |  Road Traffic Accident")
    rows = [("OB number", "OB 42/10/11/2026"), ("Police station", "Kilimani Police Station"), ("Division", "Kilimani, Nairobi County"),
            ("Date of incident", DATE), ("Time of incident", "18:40 hrs"), ("Place of incident", PLACE), ("Date reported", "11/11/2026"),
            ("Reported by", PERSON["name"]), ("Vehicle 1", f"{REG}  {CAR}  driver {PERSON['name']}  licence DL-4829155"),
            ("Vehicle 2", "KCZ 204M  Toyota Probox  driver J. Otieno"), ("Injuries", "None reported")]
    y = h - 120
    for label, value in rows:
        c.setFillColor(HexColor("#555555"))
        c.setFont("Helvetica", 10)
        c.drawString(40, y, label)
        c.setFillColor(HexColor("#111111"))
        c.setFont("Helvetica-Bold", 11)
        c.drawString(170, y, value)
        y -= 24
    c.setFont("Helvetica-Bold", 11)
    c.drawString(40, y - 10, "Brief facts")
    c.setFont("Helvetica", 10.5)
    text = c.beginText(40, y - 30)
    for line in ["Vehicle 1 was stationary at the traffic lights when it was hit from behind by Vehicle 2.",
                 "Damage to the rear bumper, boot lid and tail lamps of Vehicle 1. Driver of Vehicle 2 cautioned.",
                 "Matter pending investigation."]:
        text.textLine(line)
    c.drawText(text)
    c.setFont("Helvetica", 10)
    c.drawString(40, 150, "Investigating officer: PC M. Wekesa   Service no. 88421")
    c.drawString(40, 120, "Signature of officer:")
    c.setStrokeColor(HexColor("#1b3a8a"))
    c.setLineWidth(1.4)
    path = c.beginPath()
    path.moveTo(160, 118)
    for x, y in ((175, 132), (188, 112), (204, 130), (220, 114), (236, 128), (260, 116)):
        path.lineTo(x, y)
    c.drawPath(path, stroke=1, fill=0)
    c.setStrokeColor(HexColor("#1d2b4f"))
    c.setLineWidth(1.5)
    c.circle(w - 120, 150, 42, stroke=1, fill=0)
    c.circle(w - 120, 150, 34, stroke=1, fill=0)
    c.setFont("Helvetica-Bold", 7)
    c.drawCentredString(w - 120, 156, "KILIMANI POLICE")
    c.drawCentredString(w - 120, 147, "STATION")
    c.drawCentredString(w - 120, 138, "11 NOV 2026")
    _footer(c)
    c.showPage()
    c.save()


def damage_photo(path: Path) -> None:
    W, H = 1200, 800
    img = Image.new("RGB", (W, H), (96, 104, 112))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 560, W, H], fill=(60, 62, 66))
    d.rounded_rectangle([220, 230, 980, 560], radius=60, fill=(150, 20, 28))
    d.rounded_rectangle([300, 140, 900, 300], radius=50, fill=(130, 18, 24))
    d.rectangle([340, 170, 860, 280], fill=(40, 50, 60))
    d.rectangle([250, 470, 950, 540], fill=(40, 40, 40))
    d.polygon([(560, 470), (640, 430), (700, 500), (620, 540)], fill=(90, 90, 92))
    d.line([(520, 330), (600, 420), (680, 360), (760, 440)], fill=(30, 30, 30), width=6)
    d.ellipse([260, 520, 400, 660], fill=(20, 20, 20))
    d.ellipse([800, 520, 940, 660], fill=(20, 20, 20))
    d.rectangle([520, 480, 680, 520], fill=(235, 220, 60))
    d.text((600, 500), REG, font=base.font("arialbd.ttf", 30), fill=(10, 10, 10), anchor="mm")
    d.text((40, 40), "Rear damage, 10/11/2026", font=base.font("arial.ttf", 26), fill=(240, 240, 240))
    base.photographify(img, 0.8, shadow=0.15).save(path, "JPEG", quality=85)


def repair_quotation(path: Path) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setFont("Helvetica-Bold", 18)
    c.drawString(40, h - 60, "WESTLANDS AUTO BODY LTD")
    c.setFont("Helvetica", 10)
    c.drawString(40, h - 78, "Panel beating, spray painting, mechanical  |  PIN P051234567X  |  0722 400 300")
    c.setFont("Helvetica-Bold", 14)
    c.drawString(40, h - 115, "QUOTATION  QTN-2026-3381")
    c.setFont("Helvetica", 10.5)
    for i, (k, v) in enumerate([("Date", "12/11/2026"), ("Valid until", "12/12/2026"), ("Customer", PERSON["name"]), ("Vehicle", f"{REG}  {CAR}"),
                                ("Mileage", "48,210 km")]):
        c.drawString(40, h - 140 - i * 16, f"{k}: {v}")
    items = [("Rear bumper assembly (genuine)", "part", 1, 58000), ("Boot lid panel repair", "labour", 1, 24000), ("Tail lamp, left (genuine)", "part", 1, 21500),
             ("Tail lamp, right (genuine)", "part", 1, 21500), ("Spray painting, rear section", "paint", 1, 18000), ("Labour: strip, fit and align", "labour", 1, 17000)]
    y = h - 250
    c.setFont("Helvetica-Bold", 10)
    c.drawString(40, y, "Description")
    c.drawString(330, y, "Type")
    c.drawRightString(w - 40, y, "Amount (Rs.)")
    c.setFont("Helvetica", 10)
    subtotal = 0
    for desc, kind, qty, amt in items:
        y -= 20
        c.drawString(40, y, desc)
        c.drawString(330, y, kind)
        c.drawRightString(w - 40, y, f"{amt * qty:,}")
        subtotal += amt * qty
    vat = round(subtotal * 0.16)
    total = subtotal + vat
    for label, val in (("Subtotal", subtotal), ("VAT 16%", vat), ("TOTAL", total)):
        y -= 24
        c.setFont("Helvetica-Bold" if label == "TOTAL" else "Helvetica", 11)
        c.drawString(330, y, label)
        c.drawRightString(w - 40, y, f"{val:,}")
    c.setFont("Helvetica", 10)
    c.drawString(40, y - 40, "Estimated repair time: 6 working days. Parts: genuine.")
    _footer(c)
    c.showPage()
    c.save()
    assert total == 185600, total


def main() -> None:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "demo_documents"
    out = root / "claim"
    out.mkdir(parents=True, exist_ok=True)
    police_abstract(out / "1_police_abstract.pdf")
    damage_photo(out / "2_damage_photo_rear.jpg")
    v2.driving_licence(out / "3_driving_licence.jpg")
    repair_quotation(out / "4_repair_quotation.pdf")
    print(f"Wrote 4 claim documents under {out}")


if __name__ == "__main__":
    main()
