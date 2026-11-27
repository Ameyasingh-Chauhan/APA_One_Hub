"""Turn Word and Excel uploads into text Gemini can read (docs/04 §4: "convert .docx/.xlsx
first"). Pure standard library — a .docx/.xlsx is a zip of XML — so no Office install or
extra dependency is needed. PDFs and images go to Gemini as-is."""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def docx_text(path: Path) -> str:
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
    paras: list[str] = []
    for p in root.iter(f"{_W}p"):
        text = "".join(t.text or "" for t in p.iter(f"{_W}t"))
        if text.strip():
            paras.append(text)
    return "\n".join(paras)


def xlsx_text(path: Path, max_rows: int = 400) -> str:
    out: list[str] = []
    with zipfile.ZipFile(path) as z:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(f"{_S}si"):
                shared.append("".join(t.text or "" for t in si.iter(f"{_S}t")))
        sheets = sorted(n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n))
        for idx, name in enumerate(sheets, 1):
            out.append(f"--- Sheet {idx} ---")
            for n, row in enumerate(ET.fromstring(z.read(name)).iter(f"{_S}row")):
                if n >= max_rows:
                    out.append("(truncated)")
                    break
                cells = []
                for c in row.iter(f"{_S}c"):
                    v = c.find(f"{_S}v")
                    if v is None or v.text is None:
                        continue
                    cells.append(shared[int(v.text)] if c.get("t") == "s" and int(v.text) < len(shared) else v.text)
                if cells:
                    out.append(" | ".join(cells))
    return "\n".join(out)


def office_to_text(path: Path, ext: str) -> str:
    return docx_text(path) if ext == "docx" else xlsx_text(path)
