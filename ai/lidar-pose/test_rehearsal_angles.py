import http.client
import json
import threading
import unittest
from http.server import ThreadingHTTPServer

from viewer import Session, handler_for


class RehearsalAngleTests(unittest.TestCase):
    def setUp(self):
        session = Session("cable")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), None)
        self.server.RequestHandlerClass = handler_for(session, self.server.server_port)
        worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(self.server.shutdown)

    def get(self, path, origin):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=2)
        try:
            conn.request("GET", path, headers={"Origin": origin})
            res = conn.getresponse()
            return res.status, res.getheader("Access-Control-Allow-Origin"), res.read()
        finally:
            conn.close()

    def test_demo_can_read_only_angle_fields(self):
        site = "https://g3-1.skala-gj.com"
        status, origin, data = self.get("/api/rehearsal/angles", site)
        self.assertEqual((status, origin), (200, site))
        self.assertEqual(json.loads(data), dict(source="cable", connection="waiting",
                                               calibration="needed", tracking=False, angles=None, movement=None))
        for path in ("/api/status", "/frame.jpg", "/depth.jpg", "/pair.png"):
            self.assertIsNone(self.get(path, site)[1])
        status, origin, _ = self.get("/api/rehearsal/angles", "https://other.example")
        self.assertEqual((status, origin), (403, None))
