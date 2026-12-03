"""기존 발표 건의 같은 장표를 한 번만 다시 읽고 회차 간 대본과 최신 장표를 지키는지 확인한다."""
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server
from analysis import document_worker, slide_reference
from test_slides_replace import make_pdf, make_pptx


class RefreshSlidesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        projects = patch.object(server, "PROJECTS", Path(temp.name))
        projects.start()
        self.addCleanup(projects.stop)
        self.client = TestClient(server.app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)
        pid = "1234abcd"
        server.save_project({"id": pid, "title": "기존 제안", "created": "2026-11-27",
                             "slides_text": "깨진 본문", "slide_titles": "?", "script_text": "직접 편집한 대본"})
        self.url = f"/api/projects/{pid}"

    def upload(self, name="slides.pdf", content=None, query="?refresh_only=true"):
        return self.client.post(self.url + "/slides" + query,
                                files={"file": (name, make_pdf() if content is None else content)})

    def project(self):
        return self.client.get(self.url).json()

    def test_same_document_refreshed_only_once(self):
        self.assertTrue(self.client.put(self.url, json={"title": "새 회차"}).json()["slides_reextract_required"])
        # 이미 등록된 같은 문서를 두 회차가 동시에 요청해도 파일 해석은 한 번만 한다.
        with patch.object(server, "_run_document_worker", wraps=server._run_document_worker) as parse:
            with ThreadPoolExecutor(2) as pool:
                statuses = list(pool.map(lambda _: self.upload().status_code, range(2)))
            self.assertCountEqual(statuses, [200, 204])
            self.assertEqual(parse.call_count, 1)
        current = self.project()
        self.assertFalse(current["slides_reextract_required"])
        self.assertEqual(current["script_text"], "직접 편집한 대본")
        self.assertNotIn("깨진 본문", current["slides_text"])
        self.assertEqual(self.upload(content=b"late old file").status_code, 204)
        self.assertEqual(self.project(), current)

    def test_normal_replacement_wins_and_clear_is_remembered(self):
        pptx = make_pptx([("다음 버전", "새 대본")])
        self.assertEqual(self.upload("slides.pptx", pptx, "?replace_script=true").status_code, 200)
        self.assertEqual(self.upload().status_code, 204)
        self.assertIn("다음 버전", self.project()["slides_text"])
        self.assertIn("새 대본", self.project()["script_text"])
        self.client.put(self.url, json={"slides_text": "", "slide_titles": ""}).raise_for_status()
        self.assertEqual(self.upload().status_code, 204)
        self.assertEqual(self.project()["slides_text"], "")

    def test_version_one_pdf_refreshes_visual_refs_and_replacements_invalidate_them(self):
        pid = "1234abcd"
        project = server.load_project(pid)
        project["slide_extractor_version"] = 1
        server.save_project(project)
        self.assertTrue(self.project()["slides_reextract_required"])
        with patch.object(slide_reference, "pdf_references", return_value=["sample"]), \
                patch.object(server, "_run_document_worker", document_worker.process):
            self.upload().raise_for_status()
            self.assertEqual(server.load_project(pid)["slide_visual_refs"], ["sample"])
            self.assertNotIn("slide_visual_refs", self.project())
            self.assertEqual(self.project()["script_text"], "직접 편집한 대본")
            self.assertEqual(self.upload().status_code, 204)
            self.client.put(self.url, json={"slides_text": "교체된 본문"}).raise_for_status()
            self.assertNotIn("slide_visual_refs", server.load_project(pid))
            self.upload(query="").raise_for_status()
            self.upload("new.pptx", make_pptx([("새 장", None)]), "").raise_for_status()
            self.assertNotIn("slide_visual_refs", server.load_project(pid))

    def test_unreadable_source_clears_stale_body_but_preserves_script(self):
        self.assertEqual(self.upload(content=make_pdf(blank=True)).status_code, 400)
        project = self.project()
        self.assertEqual((project["slides_text"], project["slide_titles"], project["script_text"]),
                         ("", "", "직접 편집한 대본"))
        self.assertFalse(project["slides_reextract_required"])

    def test_retry_after_transient_error_preserves_empty_script(self):
        old = self.client.put(self.url, json={"script_text": ""}).json()
        with patch.object(server.M, "load_slides", side_effect=OSError("temporary read error")), \
                patch.object(server, "_run_document_worker", document_worker.process):
            self.assertEqual(self.upload().status_code, 503)
        self.assertEqual(self.project(), old)
        pptx = make_pptx([("현 버전", "노트가 있어도 대본은 그대로")])
        self.assertEqual(self.upload("slides.pptx", pptx).status_code, 200)
        self.assertFalse(self.project()["slides_reextract_required"])
        self.assertEqual(self.project()["script_text"], "")


if __name__ == "__main__":
    unittest.main()
