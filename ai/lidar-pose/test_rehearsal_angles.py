import http.client
import json
import threading
import unittest
from http.server import ThreadingHTTPServer

from viewer import Session, handler_for, synthetic_input


class RehearsalAngleTests(unittest.TestCase):
    def setUp(self):
        self.session = Session("cable")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), None)
        self.server.RequestHandlerClass = handler_for(self.session, self.server.server_port)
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
                                               calibration="needed", tracking=False, angles=None, movement=None,
                                               receiver_run_id=self.session.receiver_run_id,
                                               frame_seq=None, frame_age_ms=None))
        for path in ("/api/status", "/frame.jpg", "/depth.jpg", "/pair.png"):
            self.assertIsNone(self.get(path, site)[1])
        status, origin, _ = self.get("/api/rehearsal/angles", "https://other.example")
        self.assertEqual((status, origin), (403, None))

    def test_receiver_id_survives_usb_reconnect_but_changes_on_restart(self):
        run_id = self.session.status()["receiver_run_id"]
        self.assertTrue(run_id)
        self.session.update(*synthetic_input(0))
        self.session.change_connection("waiting", "USB")
        self.session.update(*synthetic_input(0))
        reconnected = self.session.status()
        self.assertEqual((reconnected["receiver_run_id"], reconnected["frame_seq"]), (run_id, 2))
        self.assertNotEqual(Session("cable").status()["receiver_run_id"], run_id)

    def test_api_returns_partial_angles_and_actionable_arm_reason(self):
        self.session.update(*synthetic_input(0))
        self.assertTrue(self.session.command("calibrate"))
        for _ in range(12):
            self.session.update(*synthetic_input(0))
        frame, points = synthetic_input(2)
        points["left_wrist"].update(x=1.2, visibility=0.1)
        points["left_hip"]["visibility"] = 0
        self.session.update(frame, points)
        status, _, data = self.get("/api/rehearsal/angles", "http://127.0.0.1:8017")
        self.assertEqual(status, 200)
        result = json.loads(data)
        self.assertEqual(result["frame_seq"], 14)
        self.assertGreaterEqual(result["frame_age_ms"], 0)
        self.assertIsNotNone(result["angles"]["shoulder"])
        self.assertIsNone(result["angles"]["hip"])
        self.assertIsNone(result["movement"]["hip_advance_cm"])
        self.assertEqual(result["movement"]["arm_issues"]["left"], {"joint": "wrist", "reason": "out_of_frame"})
