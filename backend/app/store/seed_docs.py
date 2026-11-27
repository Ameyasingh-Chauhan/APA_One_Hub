"""Placeholder documents for seeded history (docs/03 §3).

Small, obviously-fake PDFs and PNGs so every document link in a seeded case opens.
Each carries a "DEMO PLACEHOLDER" banner. The live demo journey never uses these.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

# Brand colours for print artefacts (PDFs are not themed by tokens.css).
_ORANGE = "#F26522"
_NAVY = "#0F2E52"
_GREY = "#4A5668"


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in ("arial.ttf", "DejaVuSans.ttf", "Helvetica.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def make_pdf(path: Path, title: str, lines: list[tuple[str, str]], subtitle: str = "") -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setFillColor(HexColor(_NAVY))
    c.rect(0, h - 70, w, 70, fill=1, stroke=0)
    c.setFillColor(HexColor("#FFFFFF"))
    c.setFont("Helvetica-Bold", 16)
    c.drawString(40, h - 42, title)
    if subtitle:
        c.setFont("Helvetica", 10)
        c.drawString(40, h - 58, subtitle)
    c.setFillColor(HexColor(_ORANGE))
    c.rect(40, h - 104, w - 80, 22, fill=1, stroke=0)
    c.setFillColor(HexColor("#FFFFFF"))
    c.setFont("Helvetica-Bold", 10)
    c.drawString(48, h - 97, "DEMO PLACEHOLDER — seeded history, fictitious data, not a real document")
    y = h - 140
    for label, value in lines:
        c.setFillColor(HexColor(_GREY))
        c.setFont("Helvetica", 9)
        c.drawString(40, y, label.upper())
        c.setFillColor(HexColor("#12161D"))
        c.setFont("Helvetica", 12)
        c.drawString(220, y, str(value))
        y -= 24
    c.setFillColor(HexColor(_GREY))
    c.setFont("Helvetica", 8)
    c.drawString(40, 30, "ACMA One Hub demo · generated at seed time")
    c.showPage()
    c.save()
    return path.stat().st_size


def make_image(path: Path, title: str, lines: list[tuple[str, str]], size: tuple[int, int] = (1000, 640)) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", size, "#F4EFE6")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, size[0], 70], fill=_NAVY)
    d.text((30, 20), title, fill="#FFFFFF", font=_font(30))
    d.rectangle([30, 90, size[0] - 30, 124], fill=_ORANGE)
    d.text((40, 96), "DEMO PLACEHOLDER — fictitious data", fill="#FFFFFF", font=_font(20))
    y = 150
    for label, value in lines:
        d.text((40, y), label.upper(), fill=_GREY, font=_font(16))
        d.text((330, y - 2), str(value), fill="#12161D", font=_font(24))
        y += 44
    fmt = "JPEG" if path.suffix.lower() in (".jpg", ".jpeg") else "PNG"
    img.save(path, fmt, quality=82)
    return path.stat().st_size


def make_thumb(path: Path, title: str, kind: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (240, 320), "#FFFFFF")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 240, 44], fill=_NAVY)
    d.text((12, 12), kind.replace("_", " ").title()[:22], fill="#FFFFFF", font=_font(16))
    d.rectangle([12, 56, 228, 70], fill=_ORANGE)
    for i in range(9):
        y = 90 + i * 22
        d.rectangle([12, y, 12 + (200 if i % 3 else 120), y + 8], fill="#E4E7EC")
    d.text((12, 292), title[:28], fill=_GREY, font=_font(12))
    img.save(path, "PNG")
