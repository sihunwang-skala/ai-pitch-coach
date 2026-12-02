"""Type0 PDF regression: recover standard Korean CIDs without changing other maps."""

from io import BytesIO
from pathlib import Path
import sys
import tempfile
import unittest

from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject, NumberObject, TextStringObject

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import messages, pdf_fonts  # noqa: E402


def make_pdf(ordering="Korea1", *, mapped=False, form=False):
    writer = PdfWriter()
    page = writer.add_blank_page(width=200, height=200)
    font = DictionaryObject({
        NameObject("/Subtype"): NameObject("/Type0"),
        NameObject("/Encoding"): NameObject("/Identity-H"),
        NameObject("/DescendantFonts"): ArrayObject([DictionaryObject({
            NameObject("/Subtype"): NameObject("/CIDFontType0"),
            NameObject("/CIDSystemInfo"): DictionaryObject({
                NameObject("/Registry"): TextStringObject("Adobe"),
                NameObject("/Ordering"): TextStringObject(ordering),
                NameObject("/Supplement"): NumberObject(0),
            }),
        })]),
    })
    if mapped:
        cmap = DecodedStreamObject()
        cmap.set_data(b"1 beginbfchar\n<043e> <0041>\nendbfchar")
        font[NameObject("/ToUnicode")] = writer._add_object(cmap)
    resources = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    text = DecodedStreamObject()
    text.set_data(b"BT /F1 12 Tf 20 30 Td <043e> Tj ET" if mapped else b"BT /F1 12 Tf 20 30 Td <043e056105ee> Tj ET")
    if form:
        text[NameObject("/Subtype")] = NameObject("/Form")
        text[NameObject("/Resources")] = resources
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/XObject"): DictionaryObject({NameObject("/Form1"): writer._add_object(text)}),
        })
        content = DecodedStreamObject()
        content.set_data(b"q /Form1 Do Q")
    else:
        page[NameObject("/Resources")] = resources
        content = text
    page[NameObject("/Contents")] = writer._add_object(content)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


class KoreanPdfCmapTest(unittest.TestCase):
    def test_unmapped_korean_pdf_slides(self):
        source = make_pdf()
        self.assertNotIn("가나다", PdfReader(BytesIO(source)).pages[0].extract_text())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "slides.pdf"
            path.write_bytes(source)
            self.assertEqual(messages.load_slides(path), [{"n": 1, "text": "가나다"}])
            self.assertEqual(path.read_bytes(), source)

    def test_nested_form(self):
        reader = PdfReader(BytesIO(make_pdf(form=True)))
        pdf_fonts.restore_korean_cmaps(reader)
        self.assertEqual(reader.pages[0].extract_text().strip(), "가나다")

    def test_document_text_uses_restored_map(self):
        from server import pdf_text

        self.assertEqual(pdf_text(PdfReader(BytesIO(make_pdf()))), "가나다")

    def test_existing_map_and_other_collection_are_preserved(self):
        existing = PdfReader(BytesIO(make_pdf(mapped=True)))
        pdf_fonts.restore_korean_cmaps(existing)
        self.assertEqual(existing.pages[0].extract_text().strip(), "A")

        other = PdfReader(BytesIO(make_pdf(ordering="Identity")))
        before = other.pages[0].extract_text()
        pdf_fonts.restore_korean_cmaps(other)
        self.assertEqual(other.pages[0].extract_text(), before)


if __name__ == "__main__":
    unittest.main()
