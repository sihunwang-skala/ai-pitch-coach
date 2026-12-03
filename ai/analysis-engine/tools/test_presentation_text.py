"""장표의 XML 이름공간, 제목, 문단/줄바꿈, 노트, PDF 제목 회귀 시험."""
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis import messages as M  # noqa: E402

NS = ('xmlns:s="http://schemas.openxmlformats.org/presentationml/2006/main" '
      'xmlns:d="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
RELS = 'xmlns="http://schemas.openxmlformats.org/package/2006/relationships"'
PARA = '<d:p xmlns:d="http://schemas.openxmlformats.org/drawingml/2006/main">'


def shape(runs, ph=""):
    return (f'<s:sp><s:nvSpPr><s:nvPr>{ph}</s:nvPr></s:nvSpPr>'
            f'<s:txBody>{PARA}{runs}</d:p></s:txBody></s:sp>')


def text_box(text, size, y, ph=""):
    box = shape(f'<d:r><d:rPr sz="{size}"/><d:t>{text}</d:t></d:r>', ph)
    return box.replace(
        '<s:txBody>',
        f'<s:spPr><d:xfrm><d:off x="500000" y="{y}"/></d:xfrm></s:spPr><s:txBody>',
    )


class PresentationTextTest(unittest.TestCase):
    def test_namespace_attributes_order_hidden_and_notes(self):
        body = shape('<d:r><d:t xml:space="preserve">하루 </d:t></d:r><d:r><d:t>370통</d:t></d:r>'
                     '<d:br/><d:r><d:t>R&amp;D</d:t></d:r>')
        title = shape('<d:r><d:t>문제와 해결</d:t></d:r>', '<s:ph type="title"/>')
        note = shape('<d:r><d:t>발표자 노트</d:t></d:r>', '<s:ph type="body"/>')
        time = shape('<d:r><d:t>날짜</d:t></d:r>', '<s:ph type="dt"/>')
        with tempfile.TemporaryDirectory() as folder:
            deck = Path(folder) / 'slides.pptx'
            with zipfile.ZipFile(deck, 'w') as z:
                z.writestr('ppt/presentation.xml', f'<s:presentation {NS}><s:sldIdLst>'
                           '<s:sldId id="99" r:id="b"/><s:sldId id="100" r:id="a"/></s:sldIdLst></s:presentation>')
                z.writestr('ppt/_rels/presentation.xml.rels', f'<Relationships {RELS}>'
                           '<Relationship Id="a" Target="/ppt/slides/slide1.xml"/>'
                           '<Relationship Id="b" Target="/ppt/slides/slide2.xml"/></Relationships>')
                z.writestr('ppt/slides/slide1.xml', f'<s:sld {NS} show="false">{body}</s:sld>')
                z.writestr('ppt/slides/slide2.xml', f'<s:sld {NS}>{body}{title}</s:sld>')
                z.writestr('ppt/slides/_rels/slide2.xml.rels', f'<Relationships {RELS}>'
                           '<Relationship Id="n" Target="../notesSlides/notesSlide1.xml"/></Relationships>')
                z.writestr('ppt/notesSlides/notesSlide1.xml', f'<s:notes {NS}>{time}{note}</s:notes>')
            self.assertEqual([s['hidden'] for s in M.pptx_slides(deck)], [False, True])
            shown = M.load_slides(deck)
            self.assertEqual(len(shown), 1)
            self.assertEqual(shown[0]['text'], '하루 370통\nR&D\n문제와 해결')
            self.assertEqual(shown[0]['notes'], '발표자 노트')
            self.assertEqual(M.slide_titles(shown), ['문제와 해결'])

    def test_pptx_titles_ignore_large_kpis_and_body_cards(self):
        cover = text_box('제안 발표', 6500, 2200000) + text_box('리허설 코칭', 6500, 3200000)
        pages = [
            cover + text_box('중간점검', 1700, 600000),
            text_box('시민은 기다리고, 상담사는 같은 답을 반복합니다', 2400, 900000)
            + text_box('1,200통', 6500, 2700000) + text_box('1년 집계', 1800, 3600000),
            text_box('350명', 7000, 2300000) + text_box('6개월, 결과를 확인하고 넓힙니다', 2800, 800000)
            + text_box('참여 기준', 1600, 3700000),
            text_box('기본과정', 4500, 2300000) + text_box('교육 운영 계획', 3100, 900000)
            + text_box('참여 기준', 2000, 3300000),
            text_box('350명', 3100, 900000, '<s:ph type="title"/>') + text_box('참여 인원', 1800, 1300000),
        ]
        with tempfile.TemporaryDirectory() as folder:
            deck = Path(folder) / 'slides.pptx'
            with zipfile.ZipFile(deck, 'w') as z:
                z.writestr('ppt/presentation.xml', f'<s:presentation {NS}><s:sldSz cy="8000000"/></s:presentation>')
                for number, body in enumerate(pages, 1):
                    z.writestr(f'ppt/slides/slide{number}.xml', f'<s:sld {NS}>{body}</s:sld>')
            slides = M.load_slides(deck)
        self.assertEqual(M.slide_titles(slides), [
            '제안 발표 리허설 코칭',
            '시민은 기다리고, 상담사는 같은 답을 반복합니다',
            '6개월, 결과를 확인하고 넓힙니다',
            '교육 운영 계획',
            '350명',
        ])
        for slide, body_text in zip(slides[1:4], ['1,200통', '350명', '기본과정']):
            self.assertIn(body_text, slide['text'])

    def test_pdf_title_can_span_runs_above_body(self):
        pdf = PdfWriter()
        page = pdf.add_blank_page(width=600, height=400)
        font = DictionaryObject({NameObject('/Type'): NameObject('/Font'),
                                 NameObject('/Subtype'): NameObject('/Type1'),
                                 NameObject('/BaseFont'): NameObject('/Helvetica')})
        page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({NameObject('/F'): font})})
        text = DecodedStreamObject()
        text.set_data(b'BT /F 10 Tf 1 0 0 1 32 370 Tm (Team header) Tj ET\n'
                      b'BT /F 30 Tf 1 0 0 1 32 315 Tm (WBS and ) Tj ET\n'
                      b'BT /F 30 Tf 1 0 0 1 165 315 Tm (milestones) Tj ET\n'
                      b'BT /F 30 Tf 1 0 0 1 32 280 Tm (350 users) Tj ET\n'
                      b'BT /F 52 Tf 1 0 0 1 32 245 Tm (1,200 calls) Tj ET\n'
                      b'BT /F 12 Tf 1 0 0 1 32 220 Tm (Schedule) Tj ET')
        page[NameObject('/Contents')] = pdf._add_object(text)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'slides.pdf'
            pdf.write(path)
            self.assertEqual(M.slide_titles(M.load_slides(path)), ['WBS and milestones'])

    def test_text_only_title_fallback(self):
        slides = [{'text': t} for t in ('공통 머리글\n요청 사항', '공통 머리글\n기술 평가', '03\n기대 효과')]
        self.assertEqual(M.slide_titles(slides), ['요청 사항', '기술 평가', '기대 효과'])
        self.assertEqual(M.slide_titles([{'text': '1,200통\n350명\n2026년 운영 계획'}]), ['2026년 운영 계획'])


if __name__ == '__main__':
    unittest.main()
