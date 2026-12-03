"""pdf_text: 한 쪽에서 글 뽑기가 실패해도 나머지 쪽 글은 돌려준다 (12/3 배포 질의응답 막힘)."""

from io import BytesIO
from pathlib import Path
import sys
import unittest
from unittest import mock

from fastapi.testclient import TestClient
from pypdf import PdfReader, PdfWriter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402
from analysis import pdf_fonts, document_worker  # noqa: E402


def blank_pdf(pages):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def three_page_reader():
    return PdfReader(BytesIO(blank_pdf(3)))


def extract(pdf_bytes, fake_extract):
    client = TestClient(server.app)
    with mock.patch.object(pdf_fonts, "extract_page_text", side_effect=fake_extract), \
            mock.patch.object(server.M, "hangul_garbled", return_value=None), \
            mock.patch.object(server, "_run_document_worker", document_worker.process):
        return client.post("/api/extract", files={"file": ("document.pdf", pdf_bytes, "application/pdf")})


class PdfPageSkipTest(unittest.TestCase):
    def test_failed_page_is_skipped(self):
        reader = three_page_reader()
        texts = iter(["첫 쪽", None, "셋째 쪽"])

        def fake_extract(page):
            value = next(texts)
            if value is None:
                raise RuntimeError("Reached maximum number of tokens per stream.")
            return value

        with mock.patch.object(pdf_fonts, "extract_page_text", side_effect=fake_extract), \
                self.assertLogs(level="WARNING"):
            self.assertEqual(server.pdf_text(reader), "첫 쪽\n\n\n\n셋째 쪽")

    def test_all_pages_failed_gives_empty_text(self):
        reader = three_page_reader()
        with mock.patch.object(pdf_fonts, "extract_page_text", side_effect=ValueError("broken")), \
                self.assertLogs(level="WARNING"):
            self.assertEqual(server.pdf_text(reader), "")


    def test_extract_reports_skipped_pages(self):
        # 20쪽 중 1쪽 실패 → 200, skipped_pages로 알림
        def fake_extract(page, count=iter(range(20))):
            if next(count) == 6:
                raise RuntimeError("Reached maximum number of tokens per stream.")
            return "제안서 본문 내용입니다 " * 3

        with self.assertLogs(level="WARNING"):
            response = extract(blank_pdf(20), fake_extract)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["skipped_pages"], [7])

    def test_extract_rejects_when_too_many_pages_fail(self):
        # 10쪽 중 6쪽(60%) 실패 → 400. 남은 4쪽 글도 쪽당 20자 기준은 넘게 길게
        def fake_extract(page, count=iter(range(10))):
            if next(count) in (0, 1, 2, 3, 4, 5):
                raise RuntimeError("broken")
            return "제안서 본문 내용입니다 " * 10

        with self.assertLogs(level="WARNING"):
            response = extract(blank_pdf(10), fake_extract)
        self.assertEqual(response.status_code, 400)
        self.assertIn("6쪽에서 글을 읽지 못함", response.json()["detail"])


    def test_extract_keeps_text_when_under_half_fail(self):
        # 9쪽 중 1쪽 실패 → 예전(10%)엔 400이라 백엔드가 빈 글로 넣었음. 이제 8쪽 글을 살림 (#307 승민 님)
        def fake_extract(page, count=iter(range(9))):
            if next(count) == 3:
                raise RuntimeError("Reached maximum number of tokens per stream.")
            return "제안서 본문 내용입니다 " * 3

        with self.assertLogs(level="WARNING"):
            response = extract(blank_pdf(9), fake_extract)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["skipped_pages"], [4])


if __name__ == "__main__":
    unittest.main()
