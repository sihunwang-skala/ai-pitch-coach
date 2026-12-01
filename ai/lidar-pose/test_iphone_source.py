"""Companion-app binary protocol and authenticated LAN ingress regression tests."""

import http.client
import io
import json
import struct
import time
import unittest
import uuid
from dataclasses import replace

import numpy as np
from PIL import Image

from iphone_source import MAX_PACKET, IPhoneSource, decode_frame


def sample_packet(confidence=True, overrides=None):
    width, height = 24, 18
    color = io.BytesIO()
    Image.new("RGB", (96, 72), (255, 0, 0)).save(color, format="JPEG")
    depth = np.full((height, width), 1.75, dtype="<f4")
    depth[0, 0] = np.nan
    levels = bytes([2]) * (width*height) if confidence else b""
    meta = dict(width=width, height=height, fx=22, fy=22, cx=width/2, cy=height/2,
                jpegBytes=len(color.getvalue()), depthBytes=depth.nbytes, confidenceBytes=len(levels))
    meta.update(overrides or {})
    metadata = json.dumps(meta).encode()
    return b"LDR1" + struct.pack("<I", len(metadata)) + metadata + color.getvalue() + depth.tobytes() + levels


class PacketTests(unittest.TestCase):
    def test_registered_rgb_and_metric_depth(self):
        frame = decode_frame(sample_packet(), 1.25)
        self.assertEqual(frame.rgb.shape, (72, 96, 3))
        self.assertGreater(frame.rgb[0, 0, 0], 250)
        self.assertLess(frame.rgb[0, 0, 2], 5)
        self.assertTrue(np.isnan(frame.depth[0, 0]))
        self.assertEqual(frame.depth[0, 1], 1.75)
        self.assertEqual(frame.confidence[0, 0], 2)
        self.assertEqual(frame.intrinsics, (22, 22, 12, 9))
        self.assertEqual(frame.timestamp, 1.25)
        self.assertIsNone(decode_frame(sample_packet(False), 2).confidence)

    def test_invalid_lengths_intrinsics_confidence_and_jpeg(self):
        packet = sample_packet()
        jpeg_index = 8 + struct.unpack_from("<I", packet, 4)[0]
        cases = [b"BAD1" + packet[4:], packet[:-1], packet + b"x",
                 b"LDR1" + struct.pack("<I", 999999) + packet[8:],
                 packet[:-1] + bytes([3]), sample_packet(overrides={"fx": float("nan")}),
                 sample_packet(overrides={"width": True}), sample_packet(overrides={"cy": -1}),
                 packet[:jpeg_index] + b"xxxx" + packet[jpeg_index+4:]]
        for i, bad in enumerate(cases):
            with self.subTest(case=i), self.assertRaises(ValueError):
                decode_frame(bad, 1)

    def test_latest_only_stale_or_retired_sessions(self):
        source = IPhoneSource("127.0.0.1", 0)
        now = time.monotonic()
        frame = decode_frame(sample_packet(), now - 2, "first")
        source._publish(frame)
        self.assertIsNone(source.read(0))
        source._publish(replace(frame, timestamp=now))
        source._publish(replace(frame, timestamp=now - 1))
        self.assertEqual(source.read(0).timestamp, now)
        source._publish(replace(frame, timestamp=now + 0.001, stream_id="new"))
        source._publish(replace(frame, timestamp=now + 0.002))
        self.assertEqual(source.read(0).stream_id, "new")
        self.assertIsNone(source.read(0))
        source.close()


class LanTests(unittest.TestCase):
    def setUp(self):
        self.source = IPhoneSource("127.0.0.1", 0)
        self.source.start()
        self.addCleanup(self.source.close)
        self.token = self.source.pair_url.split("/")[-1]

    def request(self, path="/api/frame", data=None, **headers):
        conn = http.client.HTTPConnection(self.source.host, self.source.port, timeout=2)
        try:
            conn.request("GET" if data is None else "POST", path, body=data, headers=headers)
            return conn.getresponse().status
        finally:
            conn.close()

    def test_real_post_and_viewer_isolation(self):
        data = sample_packet()
        auth = {"Authorization": "Bearer " + self.token}
        self.assertEqual(self.request(path="/api/status"), 404)
        self.assertEqual(self.request(data=data), 401)
        self.assertEqual(self.request(data=data, Authorization="Bearer wrong"), 401)
        self.assertEqual(self.request(data=b"", **auth), 413)
        self.assertEqual(self.request(data=b"x", **auth, **{"Content-Length": str(MAX_PACKET + 1)}), 413)
        self.assertEqual(self.request(data=b"bad", **auth), 400)
        self.assertEqual(self.request(data=data, **auth, **{"X-Lidar-Session": "invalid"}), 400)
        session_id = str(uuid.uuid4())
        self.assertEqual(self.request(data=data, **auth, **{"X-Lidar-Session": session_id}), 204)
        self.assertEqual(self.source.read(0.25).stream_id, session_id)
        self.assertEqual(self.request(data=data, **auth), 204)
        self.assertIsNone(self.source.read(0.25).stream_id)


if __name__ == "__main__":
    unittest.main()
