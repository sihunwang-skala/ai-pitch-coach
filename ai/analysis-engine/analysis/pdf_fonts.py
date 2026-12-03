"""Restore the standard Korean character map when a PDF omits it."""

import gzip
import re
from pathlib import Path

from pypdf import PdfReader
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject

# https://github.com/adobe-type-tools/mapping-resources-pdf
KOREA1_CMAP = Path(__file__).with_name("cmaps") / "Adobe-Korea1-UCS2.gz"


def clean_spacing(text):
    """Some exporters encode a word separator as a control character."""
    return re.sub(r"[\x00-\x08\x0b-\x0c\x0e-\x1f]", " ", text)


def extract_page_text(page, *, visitor_text=None):
    """Read one page, sharing whitespace recovery between slides and other documents."""
    text = (page.extract_text(visitor_text=visitor_text) if visitor_text else page.extract_text()) or ""
    text = clean_spacing(text)
    body = re.sub(r"\s", "", text)
    if body and text.count(" ") / len(body) < 0.05 and re.search(r"[가-힣]", text):
        parts = []
        last_y = None

        def collect(fragment, cm, tm, font, size):
            nonlocal last_y
            y = round(tm[4] * cm[1] + tm[5] * cm[3] + cm[5], 1)
            if last_y is not None and abs(y - last_y) > 1:
                parts.append("\n")
            last_y = y
            parts.append(clean_spacing(fragment))

        page.extract_text(visitor_text=collect)
        text = re.sub(r" *\n *", "\n", re.sub(r"[ \t]+", " ", "".join(parts)))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _dictionary(reference):
    value = reference.get_object() if reference is not None else None
    return value if isinstance(value, DictionaryObject) else {}


def restore_korean_cmaps(reader: PdfReader) -> None:
    """Supply ToUnicode in memory for Identity-H fonts declaring Adobe-Korea1.

    Some exports keep the glyphs and the standard CID collection but omit the
    Unicode table, so they render correctly while text extraction returns
    unrelated characters. Existing maps and other collections are kept as-is.
    """
    pending = [page.get("/Resources") for page in reader.pages]
    seen = set()
    cmap = None
    while pending:
        resources = _dictionary(pending.pop())
        if not resources or id(resources) in seen:
            continue
        seen.add(id(resources))
        for reference in _dictionary(resources.get("/Font")).values():
            font = _dictionary(reference)
            if (font.get("/Subtype") != "/Type0" or font.get("/Encoding") != "/Identity-H"
                    or "/ToUnicode" in font):
                continue
            descendants = font.get("/DescendantFonts")
            descendants = descendants.get_object() if descendants is not None else None
            if not isinstance(descendants, ArrayObject) or not descendants:
                continue
            cid = _dictionary(_dictionary(descendants[0]).get("/CIDSystemInfo"))
            if cid.get("/Registry") != "Adobe" or cid.get("/Ordering") != "Korea1":
                continue
            if cmap is None:
                cmap = DecodedStreamObject()
                cmap.set_data(gzip.decompress(KOREA1_CMAP.read_bytes()))
            font[NameObject("/ToUnicode")] = cmap

        for reference in _dictionary(resources.get("/XObject")).values():
            form = _dictionary(reference)
            if form.get("/Subtype") == "/Form":
                pending.append(form.get("/Resources"))
