"""Local torso-angle viewer for the companion iPhone app or a Record3D source."""

import argparse
import json
import math
import os
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

import cv2
import numpy as np

from body_motion import measure_motion
from pose_angles import LANDMARK_IDS, NeutralCalibration, estimate_yaw
from record3d_source import RGBDFrame, Record3DSource, DeviceUnavailable
from cable_source import CableSource
from iphone_source import IPhoneSource, discover_lan_ipv4


HERE = Path(__file__).resolve().parent
MODEL = HERE / "models" / "pose_landmarker.task"
STALE_SECONDS = 1.5
REHEARSAL_ORIGINS = {
    "https://g3-1.skala-gj.com",
    "http://localhost:8000", "http://127.0.0.1:8000",
    "http://localhost:8017", "http://127.0.0.1:8017",
}


class PoseDetector:
    def __init__(self, model_path):
        # Delay MediaPipe initialization until real frames arrive.
        import mediapipe as mp

        self.mp = mp
        vision = mp.tasks.vision
        options = vision.PoseLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(model_path),
                                             delegate=mp.tasks.BaseOptions.Delegate.CPU),
            running_mode=vision.RunningMode.VIDEO,
            num_poses=1,
        )
        self.model = vision.PoseLandmarker.create_from_options(options)
        self.last_ms = -1

    def detect(self, frame):
        rgb = frame.rgb
        scale = min(1.0, 800 / max(rgb.shape[:2]))
        if scale < 1:
            rgb = cv2.resize(rgb, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        image = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        self.last_ms = max(self.last_ms + 1, round(frame.timestamp * 1000))
        poses = self.model.detect_for_video(image, self.last_ms).pose_landmarks
        if not poses:
            return {}
        return {
            name: {"x": poses[0][i].x, "y": poses[0][i].y, "visibility": poses[0][i].visibility}
            for name, i in LANDMARK_IDS.items()
        }

    def close(self):
        self.model.close()


def preview_images(frame, points, estimate):
    h, w = frame.rgb.shape[:2]
    size = min(1.0, 800 / max(h, w))
    image = cv2.resize(frame.rgb, (max(1, round(w * size)), max(1, round(h * size))))
    image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
    depth = frame.depth
    valid = np.isfinite(depth) & (depth > 0)
    if frame.confidence is not None:
        valid &= frame.confidence >= 1
    # Keep the display scale fixed across frames; hue changes then reflect motion.
    levels = np.zeros(depth.shape, np.uint8)
    levels[valid] = (255 * np.clip((4.0 - depth[valid]) / 3.5, 0, 1)).astype(np.uint8)
    depth_image = cv2.applyColorMap(levels, cv2.COLORMAP_TURBO)
    depth_image[~valid] = 0
    for canvas in (image, depth_image):
        height, width = canvas.shape[:2]
        pixels = {}
        for name, point in points.items():
            if estimate.joints[name].xyz is not None:
                pixels[name] = (round(point["x"] * (width - 1)), round(point["y"] * (height - 1)))
        for pair, color in (("shoulder", (120, 240, 95)), ("hip", (35, 215, 255))):
            left, right = pixels.get("left_" + pair), pixels.get("right_" + pair)
            if left and right:
                cv2.line(canvas, left, right, color, 2, cv2.LINE_AA)
            for point in (left, right):
                if point:
                    cv2.circle(canvas, point, 4, color, -1, cv2.LINE_AA)
    return tuple(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()
                 for img in (image, depth_image))


class Session:
    """Current frame and reference posture are updated under one lock."""

    def __init__(self, source):
        self.lock = threading.Lock()
        self.source = source
        self.pair_url = None
        self.pair_qr = None
        self.reference = NeutralCalibration()
        self.receiver_run_id = uuid4().hex
        self.frame_seq = 0
        self.change_connection("waiting", "입력 장치를 확인하고 있습니다.")

    def set_pairing(self, url):
        png = None
        if url:
            qr = cv2.QRCodeEncoder_create().encode(url)
            qr = cv2.copyMakeBorder(qr, 4, 4, 4, 4, cv2.BORDER_CONSTANT, value=255)
            qr = cv2.resize(qr, None, fx=6, fy=6, interpolation=cv2.INTER_NEAREST)
            png = cv2.imencode(".png", qr)[1].tobytes()
        with self.lock:
            self.pair_url, self.pair_qr = url, png

    def change_connection(self, connection, message):
        with self.lock:
            self.connection = connection
            self.message = message
            self.captured = 0
            self.images = (None, None)
            self.tracking = False
            self.angles = None
            self.movement = None
            self.calibration = "needed"
            self.reference.reset()

    def fresh(self):
        return self.connection == "connected" and time.monotonic() - self.captured < STALE_SECONDS

    def update(self, frame, points):
        estimate = estimate_yaw(points, frame.depth, frame.intrinsics, frame.confidence)
        images = preview_images(frame, points, estimate)
        tracking = estimate.shoulder is not None and estimate.hip is not None
        with self.lock:
            if self.calibration == "collecting" and self.reference.observe(estimate):
                self.calibration = "ready"
            self.connection = "connected"
            self.captured = frame.timestamp
            self.frame_seq += 1
            self.images = images
            self.tracking = tracking
            self.message = "" if tracking else "양쪽 어깨와 골반 전체가 보이게 서세요. 네 지점의 깊이가 필요합니다."
            self.angles = None
            self.movement = None
            if self.reference.ready and (estimate.shoulder is not None or estimate.hip is not None):
                angles = self.reference.angles(estimate)
                self.angles = {key: round(value, 1) if value is not None else None
                               for key, value in zip(("shoulder", "hip", "twist"), angles)}
                self.movement = measure_motion(estimate, self.reference.motion_reference)
                if not tracking:
                    self.message = ("골반도 보이게 서세요." if estimate.hip is None else "어깨도 보이게 서세요.")

    def command(self, action):
        with self.lock:
            if not self.fresh() or (action == "calibrate" and not self.tracking):
                return False
            self.reference.reset()
            self.calibration = "collecting" if action == "calibrate" else "needed"
            self.angles = None
            self.movement = None
            return True

    def status(self):
        with self.lock:
            fresh = self.fresh()
            stalled = not fresh and self.connection == "connected"
            return {
                "app": "record3d-torso", "source": self.source,
                "pairUrl": self.pair_url,
                "connection": "waiting" if stalled else self.connection,
                "message": "새 프레임을 기다리고 있습니다." if stalled else self.message,
                "tracking": fresh and self.tracking,
                "receiver_run_id": self.receiver_run_id,
                "frame_seq": self.frame_seq if fresh else None,
                "frame_age_ms": round((time.monotonic() - self.captured) * 1000) if fresh else None,
                "angles": self.angles if fresh else None,
                "movement": self.movement if fresh else None,
                "calibration": self.calibration,
                "progress": self.reference.progress / self.reference.required,
            }

    def image(self, index):
        with self.lock:
            return self.images[index] if self.fresh() else None


def capture_device(session, stop, args):
    model_path = args.model
    if not model_path.is_file():
        session.change_connection("error", f"자세 모델을 찾지 못했습니다. 모델 경로를 확인하세요: {model_path}")
        return
    while not stop.is_set():
        source = detector = None
        try:
            if session.source == "wifi":
                addresses = [args.listen] if args.listen else discover_lan_ipv4()
                if not addresses:
                    raise DeviceUnavailable("맥북을 아이폰과 같은 Wi-Fi에 연결하세요.")
                source = IPhoneSource(addresses[0], args.input_port)
                instruction = "아이폰 앱에서 Wi-Fi를 선택하고 맥북 연결 QR을 스캔하세요."
            elif session.source == "cable":
                source = CableSource(args.device_index)
                instruction = "아이폰의 첫 LiDAR 프레임을 기다리고 있습니다."
            else:
                source = Record3DSource(device_index=args.device_index or 0)
                instruction = "Record3D에서 후면 LiDAR를 선택하고 녹화 버튼을 누르세요."
            source.start()
            if session.source == "wifi":
                session.set_pairing(source.pair_url)
            session.change_connection("waiting", instruction)
            last_received = stream_id = None
            while not stop.is_set():
                frame = source.read(timeout=0.25)
                if frame is None:
                    if last_received is not None and time.monotonic() - last_received > STALE_SECONDS:
                        session.change_connection("waiting", "새 LiDAR 프레임을 기다립니다. 앱의 전송 상태를 확인하세요.")
                        last_received = None
                        if detector:
                            detector.close()
                            detector = None
                    continue
                sender = getattr(frame, "stream_id", None)
                if last_received is not None and (stream_id != sender or frame.timestamp - last_received > STALE_SECONDS):
                    session.change_connection("waiting", "새 전송이 시작됐습니다. 정면 기준을 다시 잡으세요.")
                    detector.close()
                    detector = None
                if detector is None:
                    detector = PoseDetector(model_path)
                session.update(frame, detector.detect(frame))
                last_received, stream_id = frame.timestamp, sender
        except DeviceUnavailable as exc:
            session.change_connection("waiting", str(exc))
        except (RuntimeError, ValueError, OSError, ImportError) as exc:
            session.change_connection("error", str(exc))
        finally:
            if source:
                source.close()
            if detector:
                detector.close()
            if session.source == "wifi":
                session.set_pairing(None)
        stop.wait(2)


def synthetic_input(seconds):
    """Project a repeating advance, lean, forward reach and side reach into RGB-D."""
    w, h, focal = 480, 360, 420.0
    rgb = np.full((h, w, 3), (25, 42, 55), np.uint8)
    depth = np.full((h, w), np.nan, np.float32)
    phase = int(seconds // 4) % 4
    pulse = math.sin(math.pi * (seconds % 4) / 4) ** 2
    advance = 0.22 * pulse if phase == 0 else 0
    lean = 0.20 * pulse if phase == 1 else 0
    positions = {}
    for pair, y, half_width, amplitude in (("shoulder", -0.28, 0.23, 34), ("hip", 0.30, 0.17, 11)):
        yaw = math.radians(amplitude * math.sin(seconds * 0.7))
        for side, sign in (("left", 1), ("right", -1)):
            across = np.array((math.cos(yaw), 0, -math.sin(yaw)))
            front = np.array((-math.sin(yaw), 0, -math.cos(yaw)))
            centre = np.array((0, y, 1.95 - advance))
            if pair == "shoulder":
                centre += lean * front
            joint = centre + sign * half_width * across
            positions[f"{side}_{pair}"] = joint
            if pair == "shoulder":
                segment = sign * 0.10 * across + np.array((0, 0.24, 0))
                if phase == 2 and side == "left":
                    segment = (1 - pulse) * segment + pulse * (0.25 * front + 0.06 * across + (0, 0.07, 0))
                if phase == 3 and side == "right":
                    segment = (1 - pulse) * segment + pulse * (-0.25 * across + (0, 0.07, 0))
                positions[f"{side}_elbow"] = joint + segment
                positions[f"{side}_wrist"] = joint + 2 * segment
    points = {}
    for name, (x, y, z) in sorted(positions.items(), key=lambda item: -item[1][2]):
        u, v = w / 2 + x * focal / z, h / 2 + y * focal / z
        points[name] = {"x": u / w, "y": v / h, "visibility": 1.0}
        pixel = (round(u), round(v))
        cv2.circle(depth, pixel, 5, z, -1)
        cv2.circle(rgb, pixel, 5, (80, 160, 170), -1)
    frame = RGBDFrame(rgb, depth, None, (focal, focal, w / 2, h / 2), time.monotonic())
    return frame, points


def capture_demo(session, stop):
    start = time.monotonic()
    while not stop.is_set():
        if session.status()["calibration"] != "ready":
            start = time.monotonic()
        session.update(*synthetic_input(time.monotonic() - start))
        stop.wait(0.07)


def handler_for(session, port):
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def send_data(self, code, mime="", data=b"", *, origin=None):
            self.send_response(code)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if origin is not None:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            if mime:
                self.send_header("Content-Type", mime)
            self.end_headers()
            if data:
                try:
                    self.wfile.write(data)
                except (ConnectionResetError, BrokenPipeError):
                    pass

        def do_GET(self):
            if self.headers.get("Host") not in hosts:
                return self.send_data(403)
            if self.path == "/":
                return self.send_data(200, "text/html; charset=utf-8", (HERE / "index.html").read_bytes())
            if self.path == "/api/status":
                data = json.dumps(session.status(), ensure_ascii=False, allow_nan=False).encode()
                return self.send_data(200, "application/json; charset=utf-8", data)
            if self.path == "/api/rehearsal/angles":
                origin = self.headers.get("Origin")
                if origin is not None and origin not in REHEARSAL_ORIGINS:
                    return self.send_data(403)
                # The full status can contain a Wi-Fi pairing URL. Export only the display fields.
                status = session.status()
                values = {k: status[k] for k in ("source", "connection", "tracking", "calibration", "angles",
                                                  "movement", "receiver_run_id", "frame_seq", "frame_age_ms")}
                if status["source"] not in ("cable", "demo"):
                    values["angles"] = None
                    values["movement"] = None
                return self.send_data(200, "application/json", json.dumps(values, allow_nan=False).encode(), origin=origin)
            if self.path.partition("?")[0] == "/pair.png":
                with session.lock:
                    image = session.pair_qr
                return self.send_data(200, "image/png", image) if image else self.send_data(404)
            if self.path in ("/frame.jpg", "/depth.jpg"):
                image = session.image(int(self.path == "/depth.jpg"))
                return self.send_data(200, "image/jpeg", image) if image else self.send_data(204)
            return self.send_data(404)

        def do_POST(self):
            host = self.headers.get("Host")
            if host not in hosts or self.headers.get("Origin") != f"http://{host}":
                return self.send_data(403)
            if self.path not in ("/api/calibrate", "/api/reset"):
                return self.send_data(404)
            self.send_data(204 if session.command(self.path.split("/")[-1]) else 409)

    return Handler


def main():
    parser = argparse.ArgumentParser(description="리허설 LiDAR 몸통 회전 측정")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", dest="source", action="store_const", const="demo", help="합성 데이터로 측정 확인")
    mode.add_argument("--wifi", dest="source", action="store_const", const="wifi", help="자체 앱을 같은 Wi-Fi로 연결")
    mode.add_argument("--record3d", dest="source", action="store_const", const="usb", help="기존 Record3D USB 입력")
    parser.set_defaults(source="cable")
    parser.add_argument("--open", action="store_true", help="브라우저에서 측정 화면 열기")
    parser.add_argument("--port", type=int, default=8734)
    parser.add_argument("--device-index", type=int)
    parser.add_argument("--listen", help="Wi-Fi 입력에 사용할 맥북의 로컬 IPv4 주소")
    parser.add_argument("--input-port", type=int, default=8736, help="Wi-Fi 입력 포트")
    parser.add_argument("--model", type=Path, default=MODEL)
    args = parser.parse_args()
    os.environ.setdefault("MPLCONFIGDIR", str(HERE / ".cache/matplotlib"))
    session = Session(args.source)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler_for(session, args.port))
    stop = threading.Event()
    target, params = ((capture_demo, (session, stop)) if args.source == "demo" else
                      (capture_device, (session, stop, args)))
    worker = threading.Thread(target=target, args=params, daemon=True)
    worker.start()
    url = f"http://127.0.0.1:{args.port}/"
    print(f"측정 화면 {url}  ·  종료 Ctrl+C", flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        stop.set()
        worker.join(timeout=3)


if __name__ == "__main__":
    main()
