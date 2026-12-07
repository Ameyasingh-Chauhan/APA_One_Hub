"""Sample SUPPORTING documents for the live demo, matching the current document sets.

    python scripts/make_demo_documents_v2.py [output_root]      (default: ../demo_documents)

Writes, for the demo customer Ameya Chauhan (all details fictitious):

  motor/   1_registration_certificate_KDJ483S.jpg   the RC (logbook)
           2_national_id.jpg                         the KYC document
           3_driving_licence.jpg                     driving licence
           4_electricity_bill.pdf                    address proof (a KPLC bill)
           5_vehicle_purchase_invoice.pdf            OPTIONAL bill of purchase
           6_operating_permit.pdf                    only for a commercial / passenger vehicle
  life/    1_national_id.jpg                         the KYC document
           2_electricity_bill.pdf                    address proof
           3_birth_certificate.jpg                   birth certificate
           4_payslips_last_3_months.pdf              income proof, three payslips on three pages

These are drawings made with Pillow and reportlab, not real documents.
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

PERSON, CAR = base.PERSON, base.CAR
font, photographify = base.font, base.photographify
ADDRESS = "Apt 4B, Riverside Drive, Westlands, Nairobi"


def driving_licence(path: Path) -> None:
    W, H = 1020, 640
    img = Image.new("RGB", (W, H), (214, 226, 238))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 90], fill=(120, 40, 40))
    d.text((W / 2, 30), "REPUBLIC OF KENYA", font=font("arialbd.ttf", 30), fill="white", anchor="mm")
    d.text((W / 2, 64), "DRIVING LICENCE", font=font("arialbd.ttf", 22), fill="white", anchor="mm")
    d.rectangle([50, 130, 300, 440], fill=(170, 170, 170), outline=(90, 90, 90), width=3)
    d.ellipse([110, 160, 240, 290], fill=(120, 120, 120))
    d.rectangle([90, 300, 260, 440], fill=(120, 120, 120))
    rows = [("LICENCE NO.", "DL-4829155"), ("NAME", PERSON["name"]), ("DATE OF BIRTH", PERSON["dob"]), ("CLASS", "BCE"),
            ("DATE OF ISSUE", "14/09/2019"), ("DATE OF EXPIRY", "13/09/2029")]
    y = 130
    for label, value in rows:
        d.text((340, y), label, font=font("arial.ttf", 18), fill=(70, 70, 70))
        d.text((340, y + 22), value, font=font("arialbd.ttf", 30), fill=(15, 15, 15))
        y += 74
    photographify(img, -1.2, shadow=0.2).save(path, "JPEG", quality=85)


def electricity_bill(path: Path) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setFillColor(HexColor("#f4c20d"))
    c.rect(0, h - 90, w, 90, stroke=0, fill=1)
    c.setFillColor(HexColor("#111111"))
    c.setFont("Helvetica-Bold", 22)
    c.drawString(40, h - 45, "KENYA POWER")
    c.setFont("Helvetica", 11)
    c.drawString(40, h - 66, "Kenya Power and Lighting Company PLC  |  Electricity bill")
    c.setFont("Helvetica", 11)
    rows = [("Customer name", PERSON["name"]), ("Service address", ADDRESS), ("Account number", "5418830-02"), ("Meter number", "37002281944"),
            ("Bill date", "05/11/2026"), ("Billing period", "01/10/2026 to 31/10/2026"), ("Units consumed", "284 kWh"),
            ("Amount due", "Rs. 6,420.00"), ("Due date", "25/11/2026")]
    y = h - 140
    for label, value in rows:
        c.setFillColor(HexColor("#555555"))
        c.drawString(40, y, label)
        c.setFillColor(HexColor("#111111"))
        c.setFont("Helvetica-Bold", 12)
        c.drawString(200, y, value)
        c.setFont("Helvetica", 11)
        y -= 28
    c.setFillColor(HexColor("#555555"))
    c.setFont("Helvetica", 8)
    c.drawString(40, 40, "Demo document: fictitious data.")
    c.showPage()
    c.save()


def purchase_invoice(path: Path) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setFont("Helvetica-Bold", 20)
    c.drawString(40, h - 60, "TOYOTA KENYA LTD")
    c.setFont("Helvetica", 11)
    c.drawString(40, h - 80, "Sales invoice and vehicle sale agreement  |  Nairobi")
    c.line(40, h - 92, w - 40, h - 92)
    rows = [("Invoice no.", "INV-2018-04417"), ("Invoice date", "08/06/2018"), ("Seller", "Toyota Kenya Ltd"),
            ("Buyer", PERSON["name_title"]), ("Vehicle", f"{CAR['make']} {CAR['model']} {CAR['year']}"),
            ("Registration no.", CAR["reg"]), ("Chassis no.", CAR["chassis"]), ("Engine no.", CAR["engine"]),
            ("Purchase price", f"Rs. {CAR['value']}"), ("Payment", "Paid in full, bank transfer")]
    y = h - 130
    for label, value in rows:
        c.setFont("Helvetica", 11)
        c.setFillColor(HexColor("#555555"))
        c.drawString(40, y, label)
        c.setFillColor(HexColor("#111111"))
        c.setFont("Helvetica-Bold", 12)
        c.drawString(200, y, value)
        y -= 28
    c.setFont("Helvetica", 8)
    c.setFillColor(HexColor("#555555"))
    c.drawString(40, 40, "Demo document: fictitious data.")
    c.showPage()
    c.save()


def operating_permit(path: Path) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setFont("Helvetica-Bold", 18)
    c.drawString(40, h - 60, "NATIONAL TRANSPORT AND SAFETY AUTHORITY")
    c.setFont("Helvetica-Bold", 14)
    c.drawString(40, h - 86, "COMMERCIAL VEHICLE OPERATING PERMIT AND FITNESS CERTIFICATE")
    c.line(40, h - 98, w - 40, h - 98)
    rows = [("Permit number", "NTSA/GV/2026/088412"), ("Permit type", "Goods vehicle licence"), ("Owner", PERSON["name"]),
            ("Registration no.", CAR["reg"]), ("Date issued", "03/01/2026"), ("Expiry date", "02/01/2027")]
    y = h - 140
    for label, value in rows:
        c.setFont("Helvetica", 11)
        c.drawString(40, y, label)
        c.setFont("Helvetica-Bold", 12)
        c.drawString(200, y, value)
        y -= 28
    c.setFont("Helvetica", 8)
    c.drawString(40, 40, "Demo document: fictitious data.")
    c.showPage()
    c.save()


def birth_certificate(path: Path) -> None:
    W, H = 1100, 780
    img = Image.new("RGB", (W, H), (240, 232, 210))
    d = ImageDraw.Draw(img)
    d.rectangle([16, 16, W - 16, H - 16], outline=(110, 80, 40), width=5)
    d.text((W / 2, 56), "REPUBLIC OF KENYA", font=font("arialbd.ttf", 34), fill=(90, 60, 20), anchor="mm")
    d.text((W / 2, 98), "THE BIRTHS AND DEATHS REGISTRATION ACT", font=font("arial.ttf", 20), fill=(90, 60, 20), anchor="mm")
    d.text((W / 2, 136), "CERTIFICATE OF BIRTH", font=font("arialbd.ttf", 30), fill=(130, 30, 30), anchor="mm")
    rows = [("CERTIFICATE NO.", "BC/1991/0048213"), ("NAME", PERSON["name"]), ("DATE OF BIRTH", PERSON["dob"]), ("SEX", "MALE"),
            ("PLACE OF BIRTH", "NAIROBI HOSPITAL, NAIROBI"), ("FATHER", "RAJESH CHAUHAN"), ("MOTHER", "MEENA CHAUHAN"),
            ("DATE OF REGISTRATION", "02/05/1991")]
    y = 190
    for label, value in rows:
        d.text((70, y), label, font=font("arial.ttf", 20), fill=(70, 60, 40))
        d.text((420, y - 3), value, font=font("cour.ttf", 28), fill=(15, 15, 15))
        d.line([(420, y + 30), (W - 70, y + 30)], fill=(160, 140, 100), width=1)
        y += 62
    d.ellipse([800, 620, 1010, 740], outline=(150, 30, 30), width=3)
    d.text((905, 680), "REGISTRAR\nNAIROBI", font=font("arialbd.ttf", 20), fill=(150, 30, 30), anchor="mm", align="center")
    photographify(img, 1.6).convert("RGB").save(path, "JPEG", quality=84)


def payslips(path: Path) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    for month, gross, net in (("August 2026", 300000, 231400), ("September 2026", 300000, 231400), ("October 2026", 300000, 231400)):
        c.setFont("Helvetica-Bold", 18)
        c.drawString(40, h - 60, "SAVANNA DIGITAL LTD")
        c.setFont("Helvetica", 11)
        c.drawString(40, h - 80, f"Payslip for {month}")
        c.line(40, h - 92, w - 40, h - 92)
        rows = [("Employee", PERSON["name_title"]), ("Job title", PERSON["occupation"]), ("KRA PIN", PERSON["pin"]), ("Pay period", month),
                ("Basic salary", "Rs. 260,000"), ("House allowance", "Rs. 40,000"), ("Gross pay", f"Rs. {gross:,}"),
                ("PAYE", "Rs. 52,300"), ("NSSF", "Rs. 2,160"), ("SHIF", "Rs. 8,250"), ("Housing levy", "Rs. 4,500"),
                ("Other deductions", "Rs. 1,390"), ("Net pay", f"Rs. {net:,}")]
        y = h - 130
        for label, value in rows:
            c.setFont("Helvetica", 11)
            c.setFillColor(HexColor("#555555"))
            c.drawString(40, y, label)
            c.setFillColor(HexColor("#111111"))
            c.setFont("Helvetica-Bold", 12)
            c.drawString(220, y, value)
            y -= 26
        c.setFont("Helvetica", 8)
        c.setFillColor(HexColor("#555555"))
        c.drawString(40, 40, "Demo document: fictitious data.")
        c.showPage()
    c.save()


def main() -> None:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else Path(__file__).resolve().parents[2] / "demo_documents"
    motor, life = root / "motor", root / "life"
    motor.mkdir(parents=True, exist_ok=True)
    life.mkdir(parents=True, exist_ok=True)
    base.logbook(motor / "1_registration_certificate_KDJ483S.jpg")
    base.national_id(motor / "2_national_id.jpg")
    driving_licence(motor / "3_driving_licence.jpg")
    electricity_bill(motor / "4_electricity_bill.pdf")
    purchase_invoice(motor / "5_vehicle_purchase_invoice.pdf")
    operating_permit(motor / "6_operating_permit.pdf")
    base.national_id(life / "1_national_id.jpg")
    electricity_bill(life / "2_electricity_bill.pdf")
    birth_certificate(life / "3_birth_certificate.jpg")
    payslips(life / "4_payslips_last_3_months.pdf")
    print(f"Wrote 6 motor and 4 life supporting documents under {root}")


if __name__ == "__main__":
    main()
