"""Read synchronized, unmirrored rear LiDAR frames from Record3D over USB."""

from __future__ import annotations

import multiprocessing
import os
from dataclasses import dataclass
from math import isfinite
from threading import Condition, RLock
from time import monotonic

import numpy as np


@dataclass(frozen=True)
class RGBDFrame:
    # Registered RGB and depth cover the same view but may have different sizes.
    rgb: np.ndarray
    depth: np.ndarray  # Optical-axis depth in meters on the native depth grid.
    confidence: np.ndarray | None  # 0/1/2 = low/medium/high, on the depth grid.
    intrinsics: tuple[float, float, float, float]  # fx, fy, cx, cy on depth grid.
    timestamp: float  # Mac monotonic time when this frame arrived.


def _capture_frame(stream) -> RGBDFrame:
    received = monotonic()
    if stream.get_device_type() != 1:
        raise ValueError("Record3D에서 후면 LiDAR 카메라를 선택하세요.")

    # Each binding call makes a copy. Read all of them in the SDK's callback
    # before the USB reader can replace any buffer with a newer frame.
    rgb = stream.get_rgb_frame()
    depth = stream.get_depth_frame()
    confidence = stream.get_confidence_frame()
    calibration = stream.get_intrinsic_mat()
    if rgb.ndim != 3 or rgb.shape[2] != 3 or depth.ndim != 2 or not rgb.size or not depth.size:
        raise ValueError("Record3D 영상 또는 깊이 프레임을 읽을 수 없습니다.")
    if confidence.size == 0:
        confidence = None
    elif confidence.shape != depth.shape:
        raise ValueError("Record3D 깊이와 신뢰도 영상의 해상도가 일치하지 않습니다.")

    # Record3D reports K for RGB, even when the depth map is lower resolution.
    scale_x = depth.shape[1] / rgb.shape[1]
    scale_y = depth.shape[0] / rgb.shape[0]
    intrinsics = (
        calibration.fx * scale_x,
        calibration.fy * scale_y,
        calibration.tx * scale_x,
        calibration.ty * scale_y,
    )
    if not all(map(isfinite, intrinsics)) or min(intrinsics[:2]) <= 0:
        raise ValueError("아이폰의 카메라 보정값을 읽을 수 없습니다.")
    return RGBDFrame(rgb, depth, confidence, intrinsics, received)


class DeviceUnavailable(RuntimeError):
    """No accessible Record3D USB stream. The caller may retry discovery."""


def _find_device(device_index):
    from record3d import Record3DStream

    devices = Record3DStream.get_connected_devices()
    if not 0 <= device_index < len(devices):
        raise DeviceUnavailable("USB 아이폰을 찾지 못했습니다. 데이터 케이블과 ‘이 컴퓨터를 신뢰’를 확인하세요.")
    return devices[device_index]


def _serve_stream(connection, device_index):
    from record3d import Record3DStream

    device = _find_device(device_index)
    stream = Record3DStream()
    changed = Condition()
    latest = None
    failure = None

    def receive_frame():
        nonlocal latest, failure
        with changed:
            if failure:
                return
            try:
                latest = _capture_frame(stream)
            except Exception as exc:
                # Contain errors on the SDK's native producer thread.
                failure = ("error", str(exc))
            changed.notify()

    def stream_stopped():
        nonlocal failure
        with changed:
            failure = failure or ("unavailable", "Record3D 전송이 중단됐습니다. USB 연결과 앱의 녹화 버튼을 확인하세요.")
            changed.notify()

    stream.on_new_frame = receive_frame
    stream.on_stream_stopped = stream_stopped
    if not stream.connect(device):
        raise DeviceUnavailable("아이폰에서 Record3D를 열고 USB Streaming을 켜세요.")
    connection.send(("ready", None))

    while connection.recv() == "next":
        with changed:
            changed.wait_for(lambda: latest is not None or failure is not None, timeout=0.25)
            message = failure or ("frame", latest)
            latest = None
        connection.send(message)
        if message[0] != "frame":
            return


def _usb_worker(connection, device_index):
    try:
        _serve_stream(connection, device_index)
    except DeviceUnavailable as exc:
        connection.send(("unavailable", str(exc)))
    except (EOFError, BrokenPipeError):
        pass
    except Exception as exc:
        connection.send(("error", str(exc)))
    finally:
        connection.close()
        # SDK 1.4.1's detached USB thread has no join/shutdown operation. The
        # child owns this socket and exits without destroying an active stream.
        os._exit(0)


class Record3DSource:
    """Single-consumer capture with one outstanding frame and bounded shutdown."""

    def __init__(self, device_index: int = 0):
        self.device_index = device_index
        self._lock = RLock()
        self._worker = None
        self._connection = None
        self._pending = False

    def _receive(self):
        try:
            kind, value = self._connection.recv()
        except (EOFError, ConnectionError) as exc:
            raise DeviceUnavailable("Record3D USB 수신이 끝났습니다.") from exc
        if kind == "error":
            raise RuntimeError(value)
        if kind == "unavailable":
            raise DeviceUnavailable(value)
        return value

    def start(self) -> None:
        with self._lock:
            if self._worker is not None:
                raise RuntimeError("이미 Record3D에 연결되어 있습니다.")
            try:
                _find_device(self.device_index)
            except ImportError as exc:
                raise RuntimeError("Record3D 수신 라이브러리를 불러오지 못했습니다.") from exc
            # Isolate the native SDK so unplugging, reconnecting or stopping
            # with a stalled USB read cannot leave a thread using freed memory.
            context = multiprocessing.get_context("spawn")
            self._connection, child_connection = context.Pipe()
            self._worker = context.Process(
                target=_usb_worker, args=(child_connection, self.device_index), daemon=True
            )
            try:
                self._worker.start()
                child_connection.close()
                if not self._connection.poll(6):
                    raise DeviceUnavailable("아이폰에서 Record3D의 USB Streaming 설정을 확인하세요.")
                self._receive()
            except BaseException:
                child_connection.close()
                self.close()
                raise

    def read(self, timeout: float = 0.1) -> RGBDFrame | None:
        with self._lock:
            if self._connection is None:
                raise DeviceUnavailable("Record3D가 연결되지 않았습니다.")
            if not self._pending:
                try:
                    self._connection.send("next")
                except ConnectionError as exc:
                    raise DeviceUnavailable("Record3D USB 수신이 끝났습니다.") from exc
                self._pending = True
            if not self._connection.poll(timeout):
                return None
            self._pending = False
            return self._receive()

    def close(self) -> None:
        with self._lock:
            if self._connection is not None:
                self._connection.close()
                self._connection = None
            if self._worker is not None:
                if self._worker.pid is not None:
                    if self._worker.is_alive():
                        self._worker.terminate()
                    self._worker.join(timeout=1)
                    if self._worker.is_alive():
                        self._worker.kill()
                        self._worker.join()
                self._worker.close()
                self._worker = None
            self._pending = False
