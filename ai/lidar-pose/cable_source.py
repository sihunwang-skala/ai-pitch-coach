"""Read the companion app's loopback stream via the Mac's built-in USB device service."""

import plistlib
import socket
import struct
import threading
import time

from iphone_source import MAX_AGE, MAX_PACKET, decode_frame
from record3d_source import DeviceUnavailable


PHONE_PORT = 47363
MUX_PATH = "/var/run/usbmuxd"


def _read_exact(sock, size):
    output = bytearray(size)
    remaining = memoryview(output)
    while remaining:
        count = sock.recv_into(remaining)
        if count == 0:
            raise EOFError("아이폰이 USB 전송을 종료했습니다.")
        remaining = remaining[count:]
    return output


def _request(sock, message):
    body = plistlib.dumps({**message, "ProgName": "RehearsalLiDAR", "ClientVersionString": "1.0"})
    sock.sendall(struct.pack("<4I", 16 + len(body), 1, 8, 1) + body)
    length, version, kind, tag = struct.unpack("<4I", _read_exact(sock, 16))
    if not (16 < length < 4 * 1024 * 1024 and (version, kind, tag) == (1, 8, 1)):
        raise OSError("Mac의 USB 서비스가 예상과 다른 응답을 보냈습니다.")
    return plistlib.loads(bytes(_read_exact(sock, length - 16)))


def _mux_socket():
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.settimeout(4)
        sock.connect(MUX_PATH)
    except OSError:
        sock.close()
        raise
    return sock


def connect_phone(device_index):
    with _mux_socket() as mux:
        result = _request(mux, {"MessageType": "ListDevices"})
    devices = [
        entry["DeviceID"] for entry in result.get("DeviceList", [])
        if entry.get("Properties", {}).get("ConnectionType") == "USB"
    ]
    if not devices:
        raise DeviceUnavailable("아이폰을 데이터용 USB 케이블로 연결하고 ‘이 컴퓨터를 신뢰’를 눌러주세요.")
    if device_index is not None:
        if not 0 <= device_index < len(devices):
            raise DeviceUnavailable("선택한 번호의 USB 기기를 찾을 수 없습니다.")
        devices = [devices[device_index]]
    for device in devices:
        sock = _mux_socket()
        try:
            result = _request(sock, {"MessageType": "Connect", "DeviceID": device,
                                     "PortNumber": socket.htons(PHONE_PORT)})
        except Exception:
            sock.close()
            raise
        if result.get("MessageType") == "Result" and result.get("Number") == 0:
            return sock
        sock.close()
    raise DeviceUnavailable("USB 기기를 찾았습니다. 아이폰에서 ‘리허설 LiDAR’ 앱을 열고 USB → 전송 시작을 누르세요.")


class CableSource:
    def __init__(self, device_index=None):
        self.device_index = device_index
        self.changed = threading.Condition()
        self.latest = self.failure = self.socket = self.thread = None
        self.closed = False

    def start(self):
        self.socket = connect_phone(self.device_index)
        self.thread = threading.Thread(target=self._receive, daemon=True)
        self.thread.start()

    def _receive(self):
        try:
            while not self.closed:
                length, = struct.unpack("<I", _read_exact(self.socket, 4))
                arrival = time.monotonic()
                if not 8 < length <= MAX_PACKET:
                    raise ValueError("USB 프레임 크기를 확인할 수 없습니다.")
                frame = decode_frame(_read_exact(self.socket, length), arrival)
                with self.changed:
                    self.latest = frame
                    self.changed.notify_all()
        except (OSError, EOFError, ValueError) as exc:
            with self.changed:
                self.failure = exc
                self.latest = None
                self.changed.notify_all()

    def read(self, timeout=0.25):
        with self.changed:
            self.changed.wait_for(lambda: self.latest is not None or self.failure or self.closed, timeout)
            if self.failure:
                raise DeviceUnavailable("USB 전송이 중단됐습니다. 아이폰 앱과 연결을 다시 확인하세요.") from self.failure
            frame, self.latest = self.latest, None
            if frame is not None and time.monotonic() - frame.timestamp < MAX_AGE:
                return frame
            return None

    def close(self):
        with self.changed:
            self.closed = True
            self.latest = None
            self.changed.notify_all()
        if self.socket:
            try:
                self.socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            if self.thread:
                self.thread.join(timeout=2)
            self.socket.close()
