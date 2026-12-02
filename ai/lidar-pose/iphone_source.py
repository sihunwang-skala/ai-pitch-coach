"""Receive registered RGB, LiDAR and camera intrinsics from the companion iPhone app."""

from __future__ import annotations

import io
import ipaddress
import json
import math
import re
import secrets
import struct
import subprocess
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
from PIL import Image

from record3d_source import RGBDFrame


MAX_PACKET = 6 * 1024 * 1024
MAX_HEADER = 4096
MAX_AGE = 1.5
LAN_RANGES = tuple(ipaddress.ip_network(prefix) for prefix in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16",
))


@dataclass(frozen=True)
class IPhoneFrame(RGBDFrame):
    stream_id: str | None


def discover_lan_ipv4() -> list[str]:
    """List active physical/bridge LAN addresses without DNS or a network probe."""
    try:
        result = subprocess.run(
            ["/sbin/ifconfig", "-a", "inet"], capture_output=True, text=True, timeout=3, check=True
        )
    except (OSError, subprocess.SubprocessError):
        return []
    candidates = []
    for block in re.split(r"(?m)(?=^\w[\w.-]*: flags=)", result.stdout):
        header = re.match(r"(en\d+|bridge\d+): flags=\d+<([^>]+)>", block)
        if not header or "UP" not in header[2].split(",") or "status: inactive" in block:
            continue
        for addr in re.findall(r"(?m)^\s+inet ([0-9.]+)\s", block):
            address = ipaddress.IPv4Address(addr)
            if any(address in network for network in LAN_RANGES):
                # en0 is usually the Mac's built-in Wi-Fi. Expose the rest to callers too.
                priority = (address.is_link_local, header[1] != "en0", header[1].startswith("bridge"))
                candidates.append((priority, addr))
    return list(dict.fromkeys(addr for _, addr in sorted(candidates)))


def decode_frame(packet: bytes, received_at: float, stream_id: str | None = None) -> IPhoneFrame:
    """Decode one LDR1 frame. Float depth stores axial metres, with missing pixels allowed."""
    if not 8 < len(packet) <= MAX_PACKET or packet[:4] != b"LDR1":
        raise ValueError("Invalid frame signature or size")
    header_size = struct.unpack_from("<I", packet, 4)[0]
    if not 0 < header_size <= min(MAX_HEADER, len(packet) - 8):
        raise ValueError("Invalid metadata length")
    offset = 8 + header_size
    try:
        meta = json.loads(packet[8:offset].decode("utf-8"))
        ints = [meta[key] for key in ("width", "height", "jpegBytes", "depthBytes", "confidenceBytes")]
        intrinsics = tuple(meta[key] for key in ("fx", "fy", "cx", "cy"))
    except (LookupError, UnicodeError, ValueError, TypeError, RecursionError) as exc:
        raise ValueError("Invalid camera metadata") from exc
    if any(type(value) is not int for value in ints):
        raise ValueError("Invalid image sizes")
    w, h, jpeg_size, depth_size, confidence_size = ints
    if not (1 <= w <= 1024 and 1 <= h <= 1024 and jpeg_size > 0
            and depth_size == w*h*4 and confidence_size in (0, w*h)
            and offset + jpeg_size + depth_size + confidence_size == len(packet)):
        raise ValueError("Inconsistent payload lengths")
    if not all(type(value) in (float, int) and -1e7 <= value <= 1e7 and math.isfinite(value)
               for value in intrinsics):
        raise ValueError("Invalid camera calibration values")
    fx, fy, cx, cy = intrinsics
    if not (fx > 0 and fy > 0 and 0 <= cx <= w and 0 <= cy <= h):
        raise ValueError("Invalid focal lengths or principal point")

    try:
        with Image.open(io.BytesIO(packet[offset:offset + jpeg_size]), formats=("JPEG",)) as image:
            # Inspect the JPEG header BEFORE allocating a raster. Both streams share one FOV.
            if image.width * image.height > 4096 * 3072 or max(image.size) > 4096:
                raise ValueError("RGB image is too large")
            if abs(image.width*h - image.height*w) > 2*max(w, h):
                raise ValueError("Unsupported RGB/depth aspect ratio")
            rgb = np.asarray(image.convert("RGB"))
    except (OSError, Image.DecompressionBombError, SyntaxError) as exc:
        raise ValueError("Invalid JPEG") from exc
    offset += jpeg_size
    depth = np.frombuffer(packet, dtype="<f4", count=w*h, offset=offset).reshape(h, w)
    confidence = None
    if confidence_size:
        confidence = np.frombuffer(packet, np.uint8, count=w*h, offset=offset + depth_size).reshape(h, w)
        if confidence.max() > 2:
            raise ValueError("Invalid LiDAR confidence level")
    return IPhoneFrame(rgb, depth, confidence, intrinsics, received_at, stream_id)


class _FrameServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class IPhoneSource:
    """Time-bounded latest-frame buffer served by a single interface and a fresh pairing token."""

    def __init__(self, host: str, port: int = 8736):
        addr = ipaddress.IPv4Address(host)
        if not (addr.is_loopback or any(addr in network for network in LAN_RANGES)):
            raise ValueError("아이폰과 연결된 Mac의 LAN IPv4 주소를 선택하세요.")
        self.host = str(addr)
        self.port = port
        self._token = secrets.token_urlsafe(24)
        self._condition = threading.Condition()
        self._server = None
        self._thread = None
        self._closed = False
        self._latest = None
        self._newest_timestamp = -math.inf
        self._stream_id = None
        self._retired_sessions = deque(maxlen=16)
        self._uploads = threading.BoundedSemaphore(2)

    @property
    def pair_url(self) -> str:
        return f"http://{self.host}:{self.port}/pair/{self._token}"

    def start(self) -> None:
        if self._closed or self._server is not None:
            raise RuntimeError("Create a new iPhone source for a new listener")
        source = self

        class Receiver(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            timeout = 4

            def log_message(self, *_):
                pass

            def reply(self, code):
                self.send_response(code)
                self.send_header("Content-Length", "0")
                self.send_header("Cache-Control", "no-store")
                if code != 204:
                    self.close_connection = True
                    self.send_header("Connection", "close")
                self.end_headers()

            def do_GET(self):
                self.reply(404)

            def do_POST(self):
                if self.path != "/api/frame":
                    return self.reply(404)
                auth = self.headers.get("Authorization", "").encode("latin-1")
                if not secrets.compare_digest(auth, ("Bearer " + source._token).encode("ascii")):
                    return self.reply(401)
                session_header = self.headers.get("X-Lidar-Session")
                try:
                    stream_id = str(uuid.UUID(session_header)) if session_header is not None else None
                except ValueError:
                    return self.reply(400)
                lengths = self.headers.get_all("Content-Length") or []
                if (self.headers.get("Transfer-Encoding") or len(lengths) != 1
                        or not re.fullmatch(r"[0-9]+", lengths[0])):
                    return self.reply(400)
                if len(lengths[0]) > 8 or not 0 < int(lengths[0]) <= MAX_PACKET:
                    return self.reply(413)
                if not source._uploads.acquire(blocking=False):
                    return self.reply(429)
                try:
                    captured = time.monotonic()
                    packet = self.rfile.read(int(lengths[0]))
                    if len(packet) != int(lengths[0]):
                        return self.reply(400)
                    source._publish(decode_frame(packet, captured, stream_id))
                    self.reply(204)
                except ValueError:
                    self.reply(400)
                except (ConnectionError, TimeoutError):
                    self.close_connection = True
                finally:
                    source._uploads.release()

        self._server = _FrameServer((self.host, self.port), Receiver)
        self.port = self._server.server_port
        self._thread = threading.Thread(target=self._server.serve_forever, args=(0.1,), daemon=True)
        self._thread.start()

    def _publish(self, frame):
        with self._condition:
            if self._closed or frame.timestamp <= self._newest_timestamp or frame.stream_id in self._retired_sessions:
                return
            if frame.stream_id != self._stream_id:
                if self._stream_id is not None:
                    self._retired_sessions.append(self._stream_id)
                self._stream_id = frame.stream_id
            self._newest_timestamp = frame.timestamp
            self._latest = frame
            self._condition.notify()

    def read(self, timeout=0.25) -> RGBDFrame | None:
        with self._condition:
            self._condition.wait_for(lambda: self._latest is not None or self._closed, timeout)
            frame, self._latest = self._latest, None
            if frame is not None and time.monotonic() - frame.timestamp < MAX_AGE:
                return frame
            return None

    def close(self) -> None:
        with self._condition:
            self._closed = True
            self._latest = None
            self._condition.notify_all()
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._thread.join()
            self._server = self._thread = None
