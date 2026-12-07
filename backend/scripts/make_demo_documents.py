"""Generate a realistic set of sample documents for the live demo and for testing extraction.

    python scripts/make_demo_documents.py [output_dir]      (default: ../demo_documents)

Writes, for the demo customer Ameya Chauhan (all details fictitious):
  1_logbook_KDJ483S.jpg          a phone photo of a logbook page, slightly rotated, shadow + noise
  2_national_id.jpg              the front of a national ID card
  3_kra_pin_certificate.pdf      a KRA PIN certificate (digital PDF)
  4_proposal_form_signed.jpg     a HANDWRITTEN, photographed proposal form, signed
and, with --discrepancy (the default), the proposal form's chassis number is written with a
"B" where the logbook has an "8" (NZE141-9108B12 vs NZE141-9108812) so the cross-check has a
real transcription discrepancy to find.

These are drawings made with Pillow/reportlab, not real documents. They exist so the extraction
pipeline can be exercised end to end; try real documents too.
"""

from __future__ import annotations

import math
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

FONTS = Path("C:/Windows/Fonts")
rng = random.Random(483)

PERSON = {
    "name": "AMEYA CHAUHAN", "name_title": "Ameya Chauhan", "id": "32145678", "pin": "A003491291Z", "dob": "18/04/1991",
    "phone": "0711 555 982", "email": "ameya.chauhan@example.com", "box": "P.O. Box 48292", "code": "00100", "town": "Nairobi",
    "occupation": "Software Consultant",
}
CAR = {
    "reg": "KDJ 483S", "chassis": "NZE141-9108812", "engine": "1NZ-5567891", "make": "TOYOTA", "model": "FIELDER",
    "body": "STATION WAGON", "year": "2018", "cc": "1500", "seats": "5", "colour": "SILVER", "value": "1,250,000",
}


def font(name: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in (name, "arial.ttf"):
        try:
            return ImageFont.truetype(str(FONTS / candidate), size)
        except OSError:
            continue
    return ImageFont.load_default()


def photographify(img: Image.Image, angle: float, shadow: float = 0.28, noise: int = 9) -> Image.Image:
    """Make a flat drawing look like a phone photo: tilt, uneven lighting, grain, a touch of blur."""
    w, h = img.size
    bg = Image.new("RGB", (w + 160, h + 160), (58, 52, 47))                 # a dark desk behind the page
    bg.paste(img, (80, 80))
    bg = bg.rotate(angle, resample=Image.BICUBIC, expand=False, fillcolor=(58, 52, 47))
    px = bg.load()
    bw, bh = bg.size
    for y in range(bh):
        for x in range(bw):
            r, g, b = px[x, y]
            light = 1 - shadow * (x / bw * 0.55 + y / bh * 0.45)           # darker toward the bottom-right
            n = rng.randint(-noise, noise)
            px[x, y] = (max(0, min(255, int(r * light) + n)), max(0, min(255, int(g * light) + n)), max(0, min(255, int(b * light) + n)))
    return bg.filter(ImageFilter.GaussianBlur(0.8))


def scribble(d: ImageDraw.ImageDraw, x: int, y: int, w: int, colour=(20, 30, 110)) -> None:
    """A plausible signature: a few loopy strokes."""
    pts = []
    for i in range(60):
        t = i / 59
        pts.append((x + t * w, y + math.sin(t * 17) * 16 * (1 - t * 0.5) + math.sin(t * 5) * 9))
    d.line(pts, fill=colour, width=3, joint="curve")
    d.line([(x + w * 0.1, y + 26), (x + w * 0.9, y + 8)], fill=colour, width=2)


# ---------------------------------------------------------------------------
def logbook(path: Path) -> None:
    W, H = 1100, 760
    img = Image.new("RGB", (W, H), (236, 226, 196))
    d = ImageDraw.Draw(img)
    d.rectangle([14, 14, W - 14, H - 14], outline=(70, 90, 70), width=4)
    d.text((W / 2, 52), "REPUBLIC OF KENYA", font=font("arialbd.ttf", 34), fill=(30, 60, 30), anchor="mm")
    d.text((W / 2, 92), "NATIONAL TRANSPORT AND SAFETY AUTHORITY", font=font("arialbd.ttf", 22), fill=(30, 60, 30), anchor="mm")
    d.text((W / 2, 128), "CERTIFICATE OF REGISTRATION (LOG BOOK)", font=font("arialbd.ttf", 26), fill=(120, 20, 20), anchor="mm")
    rows = [("REGISTRATION No.", CAR["reg"]), ("CHASSIS No.", CAR["chassis"]), ("ENGINE No.", CAR["engine"]),
            ("MAKE", CAR["make"]), ("MODEL", CAR["model"]), ("BODY TYPE", CAR["body"]), ("YEAR OF MANUFACTURE", CAR["year"]),
            ("ENGINE CAPACITY (CC)", CAR["cc"]), ("COLOUR", CAR["colour"]), ("REGISTERED OWNER", PERSON["name"]),
            ("OWNER KRA PIN", PERSON["pin"]), ("DATE OF REGISTRATION", "12/06/2018"), ("ENCUMBRANCE", "NONE")]
    y = 178
    for label, value in rows:
        d.text((60, y), label, font=font("arial.ttf", 20), fill=(60, 60, 60))
        d.text((430, y - 3), value, font=font("cour.ttf", 28), fill=(15, 15, 15))
        d.line([(430, y + 28), (W - 60, y + 28)], fill=(150, 140, 110), width=1)
        y += 44
    d.ellipse([820, 600, 1020, 720], outline=(150, 30, 30), width=3)                 # a registry stamp
    d.text((920, 660), "NTSA\nNAIROBI", font=font("arialbd.ttf", 22), fill=(150, 30, 30), anchor="mm", align="center")
    photographify(img, -2.2).convert("RGB").save(path, "JPEG", quality=84)


def national_id(path: Path) -> None:
    W, H = 1020, 640
    img = Image.new("RGB", (W, H), (222, 232, 214))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 86], fill=(30, 90, 40))
    d.text((W / 2, 28), "JAMHURI YA KENYA", font=font("arialbd.ttf", 30), fill="white", anchor="mm")
    d.text((W / 2, 62), "REPUBLIC OF KENYA · NATIONAL IDENTITY CARD", font=font("arialbd.ttf", 20), fill="white", anchor="mm")
    d.rectangle([50, 130, 300, 440], fill=(170, 170, 170), outline=(90, 90, 90), width=3)
    d.ellipse([110, 160, 240, 290], fill=(120, 120, 120))
    d.rectangle([90, 300, 260, 440], fill=(120, 120, 120))
    rows = [("ID NUMBER", PERSON["id"]), ("FULL NAMES", PERSON["name"]), ("DATE OF BIRTH", PERSON["dob"]), ("SEX", "MALE"),
            ("DISTRICT OF BIRTH", "NAIROBI"), ("PLACE OF ISSUE", "NAIROBI"), ("DATE OF ISSUE", "02/03/2012")]
    y = 130
    for label, value in rows:
        d.text((340, y), label, font=font("arial.ttf", 18), fill=(70, 70, 70))
        d.text((340, y + 22), value, font=font("arialbd.ttf", 30), fill=(15, 15, 15))
        y += 68
    photographify(img, 1.4, shadow=0.2).save(path, "JPEG", quality=85)


def kra_pin(path: Path) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setFillColor(HexColor("#B8001F"))
    c.rect(0, h - 90, w, 90, fill=1, stroke=0)
    c.setFillColor(HexColor("#FFFFFF"))
    c.setFont("Helvetica-Bold", 20)
    c.drawString(40, h - 45, "KENYA REVENUE AUTHORITY")
    c.setFont("Helvetica", 12)
    c.drawString(40, h - 68, "iTax · PIN Certificate")
    c.setFillColor(HexColor("#111111"))
    c.setFont("Helvetica-Bold", 14)
    c.drawString(40, h - 140, "Personal Identification Number (PIN) Certificate")
    rows = [("PIN", PERSON["pin"]), ("Taxpayer Name", PERSON["name"]), ("Taxpayer Type", "Individual"),
            ("Email Address", PERSON["email"]), ("Mobile Number", "0711555982"), ("Postal Address", f"{PERSON['box']} - {PERSON['code']}"),
            ("Station", "Nairobi South"), ("Registration Date", "14/08/2013")]
    y = h - 190
    for k, v in rows:
        c.setFont("Helvetica", 11)
        c.setFillColor(HexColor("#555555"))
        c.drawString(40, y, k)
        c.setFont("Helvetica-Bold", 12)
        c.setFillColor(HexColor("#111111"))
        c.drawString(210, y, v)
        c.line(40, y - 8, w - 40, y - 8)
        y -= 34
    c.setFont("Helvetica-Bold", 12)
    c.drawString(40, y - 10, "Tax Obligations")
    c.setFont("Helvetica", 11)
    c.drawString(60, y - 34, "1. Income Tax - Resident Individual   Active")
    c.drawString(60, y - 54, "2. Value Added Tax (VAT)   Not registered")
    c.setFont("Helvetica", 8)
    c.drawString(40, 40, "This is a system generated certificate and does not require a signature. (Demo document: fictitious data.)")
    c.showPage()
    c.save()


def proposal_form(path: Path, discrepancy: bool) -> None:
    W, H = 1240, 1754
    img = Image.new("RGB", (W, H), (250, 248, 241))
    d = ImageDraw.Draw(img)
    printed, bold = font("arial.ttf", 22), font("arialbd.ttf", 24)
    ink = (22, 36, 120)
    hand = font("Inkfree.ttf", 34)

    def line(x: int, y: int, w: int) -> None:
        d.line([(x, y), (x + w, y)], fill=(120, 120, 120), width=1)

    def field(label: str, value: str, x: int, y: int, w: int) -> None:
        d.text((x, y), label, font=printed, fill=(70, 70, 70))
        lw = int(d.textlength(label, font=printed)) + 14
        line(x + lw, y + 30, w - lw)
        d.text((x + lw + 6 + rng.randint(-2, 2), y - 8 + rng.randint(-3, 3)), value, font=hand, fill=ink)

    def tick(x: int, y: int, on: bool) -> None:
        d.rectangle([x, y, x + 26, y + 26], outline=(70, 70, 70), width=2)
        if on:
            d.line([(x + 4, y + 14), (x + 11, y + 22), (x + 24, y + 2)], fill=ink, width=4)

    d.rectangle([40, 40, W - 40, 130], fill=(240, 120, 40))
    d.text((W / 2, 70), "APA INSURANCE", font=font("arialbd.ttf", 38), fill="white", anchor="mm")
    d.text((W / 2, 110), "PRIVATE MOTOR VEHICLE PROPOSAL FORM", font=bold, fill="white", anchor="mm")
    d.text((60, 160), "SECTION 1 · PARTICULARS OF PROPOSER", font=bold, fill=(30, 30, 30))
    field("Full Name:", PERSON["name_title"], 60, 205, 1120)
    field("Postal Address:", f"{PERSON['box']}", 60, 255, 600)
    field("Postal Code:", PERSON["code"], 680, 255, 220)
    field("Town:", PERSON["town"], 930, 255, 250)
    field("Tel (Mobile):", PERSON["phone"], 60, 305, 560)
    field("Email:", PERSON["email"], 640, 305, 540)
    field("KRA PIN:", PERSON["pin"], 60, 355, 560)
    field("National ID No:", PERSON["id"], 640, 355, 540)
    field("Occupation:", PERSON["occupation"], 60, 405, 560)
    field("Age:", "35", 640, 405, 200)
    field("Period of Insurance From:", "20/11/2026", 60, 455, 560)
    field("To:", "19/11/2027", 640, 455, 540)
    d.text((60, 515), "Type of Cover:", font=printed, fill=(70, 70, 70))
    for i, (lab, on) in enumerate((("Comprehensive", True), ("Third Party, Fire & Theft", False), ("Third Party Only", False))):
        x = 270 + i * 300
        tick(x, 511, on)
        d.text((x + 36, 513), lab, font=printed, fill=(70, 70, 70))

    d.text((60, 580), "SECTION 2 · PARTICULARS OF VEHICLE", font=bold, fill=(30, 30, 30))
    field("Registration Marks:", CAR["reg"], 60, 625, 560)
    field("Make & Model:", "Toyota Fielder", 640, 625, 540)
    field("Body Type:", "Station Wagon", 60, 675, 560)
    field("Year of Manufacture:", CAR["year"], 640, 675, 540)
    field("Engine No:", CAR["engine"], 60, 725, 560)
    chassis = CAR["chassis"].replace("9108812", "9108B12") if discrepancy else CAR["chassis"]
    field("Chassis No:", chassis, 640, 725, 540)
    field("Engine CC:", CAR["cc"], 60, 775, 380)
    field("Seating Capacity:", CAR["seats"], 460, 775, 340)
    field("Est. Value incl. accessories (Rs.):", CAR["value"], 60, 825, 760)
    field("Anti-theft / tracking device:", "Tracker - Cartrack", 60, 875, 760)
    d.text((60, 935), "Overnight parking:", font=printed, fill=(70, 70, 70))
    for i, (lab, on) in enumerate((("Locked garage", True), ("Open compound", False), ("Street", False))):
        x = 330 + i * 240
        tick(x, 931, on)
        d.text((x + 36, 933), lab, font=printed, fill=(70, 70, 70))

    d.text((60, 1000), "SECTION 3 · DRIVERS AND USE", font=bold, fill=(30, 30, 30))
    field("Driver 1 Name:", PERSON["name_title"], 60, 1045, 760)
    field("Age:", "35", 840, 1045, 340)
    field("Occupation:", PERSON["occupation"], 60, 1095, 560)
    field("Licence issued:", "04/06/2012", 640, 1095, 540)
    d.text((60, 1160), "Use of vehicle:  Social, domestic & pleasure", font=printed, fill=(70, 70, 70))
    tick(560, 1156, True)
    d.text((620, 1160), "Carrying fare-paying passengers", font=printed, fill=(70, 70, 70))
    tick(1010, 1156, False)
    d.text((60, 1210), "Any convictions in the last 5 years?   Yes", font=printed, fill=(70, 70, 70))
    tick(560, 1206, False)
    d.text((620, 1210), "No", font=printed, fill=(70, 70, 70))
    tick(660, 1206, True)

    d.text((60, 1270), "SECTION 4 · EXTRA BENEFITS", font=bold, fill=(30, 30, 30))
    for i, (lab, on) in enumerate((("Windscreen", True), ("Radio / cassette", False), ("Political violence & terrorism", True))):
        x = 60 + i * 380
        tick(x, 1318, on)
        d.text((x + 36, 1320), lab, font=printed, fill=(70, 70, 70))

    d.text((60, 1400), "DECLARATION", font=bold, fill=(30, 30, 30))
    d.text((60, 1440), "I declare that the above statements are true and complete to the best of my knowledge.",
           font=font("arial.ttf", 20), fill=(70, 70, 70))
    field("Signature:", "", 60, 1520, 560)
    scribble(d, 230, 1520, 300)
    field("Date:", "13/11/2026", 700, 1520, 480)
    photographify(img, 1.1, shadow=0.22, noise=8).save(path, "JPEG", quality=86)


def main() -> None:
    default = Path(__file__).resolve().parents[2] / "demo_documents"
    out = Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else default
    out.mkdir(parents=True, exist_ok=True)
    discrepancy = "--no-discrepancy" not in sys.argv
    logbook(out / "1_logbook_KDJ483S.jpg")
    national_id(out / "2_national_id.jpg")
    kra_pin(out / "3_kra_pin_certificate.pdf")
    proposal_form(out / "4_proposal_form_signed.jpg", discrepancy)
    print(f"Wrote 4 sample documents to {out}")
    print("  discrepancy: proposal form chassis ends 9108B12, logbook ends 9108812" if discrepancy else "  no planted discrepancy")


if __name__ == "__main__":
    main()
