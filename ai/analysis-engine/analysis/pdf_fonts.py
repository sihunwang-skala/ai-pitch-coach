"""Restore the standard Korean character map when a PDF omits it."""

import gzip
from pathlib import Path

from pypdf import PdfReader
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject

# https://github.com/adobe-type-tools/mapping-resources-pdf
KOREA1_CMAP = Path(__file__).with_name("cmaps") / "Adobe-Korea1-UCS2.gz"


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
