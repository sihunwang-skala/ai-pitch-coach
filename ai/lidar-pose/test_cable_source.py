"""USB device selection, usbmuxd plist requests and framed TCP stream checks."""

import plistlib
import socket
import struct
import unittest
from unittest.mock import patch

from cable_source import CableSource, DeviceUnavailable, PHONE_PORT, connect_phone
from iphone_source import MAX_PACKET
from test_iphone_source import sample_packet


class CableTests(unittest.TestCase):
    def mux_exchange(self, response):
        """Prepare one duplex socketpair with a real plist reply and capture its request."""
        client, device = socket.socketpair()
        client.settimeout(1)
        device.settimeout(1)
        self.addCleanup(client.close)
        self.addCleanup(device.close)
        body = plistlib.dumps(response)
        device.sendall(struct.pack("<4I", 16 + len(body), 1, 8, 1) + body)
        return client, device

    def request_sent_to(self, device):
        with device.makefile("rb") as reader:
            length, version, kind, tag = struct.unpack("<4I", reader.read(16))
            self.assertEqual((version, kind, tag), (1, 8, 1))
            return plistlib.loads(reader.read(length - 16))

    def new_session(self):
        devices = {"DeviceList": [
            {"DeviceID": 1, "Properties": {"ConnectionType": "Network"}},
            {"DeviceID": 2, "Properties": {"ConnectionType": "USB"}},
            {"DeviceID": 3, "Properties": {"ConnectionType": "USB"}},
        ]}
        listing, manager = self.mux_exchange(devices)
        refused, other_phone = self.mux_exchange({"MessageType": "Result", "Number": 3})
        cable, paired_phone = self.mux_exchange({"MessageType": "Result", "Number": 0})
        source = CableSource()
        self.addCleanup(source.close)
        with patch("cable_source._mux_socket", side_effect=[listing, refused, cable]):
            source.start()
        self.assertEqual(self.request_sent_to(manager)["MessageType"], "ListDevices")
        for device, expected_id in [(other_phone, 2), (paired_phone, 3)]:
            request = self.request_sent_to(device)
            self.assertEqual(request["MessageType"], "Connect")
            self.assertEqual(request["DeviceID"], expected_id)
            self.assertEqual(request["PortNumber"], socket.htons(PHONE_PORT))
        self.assertEqual(refused.fileno(), -1)
        return source, paired_phone

    def test_fragmented_frame_unplug_and_new_session(self):
        packet = sample_packet()
        length = struct.pack("<I", len(packet))
        for run in range(2):
            with self.subTest(run=run):
                source, phone = self.new_session()
                phone.sendall(length[:2])
                self.assertIsNone(source.read(0.02))
                phone.sendall(length[2:] + packet[:37])
                self.assertIsNone(source.read(0.02))
                phone.sendall(packet[37:])
                frame = source.read(1)
                self.assertIsNotNone(frame)
                self.assertEqual(frame.rgb.shape, (72, 96, 3))
                self.assertEqual(frame.depth[8, 8], 1.75)
                self.assertEqual(frame.confidence[8, 8], 2)
                phone.close()
                with self.assertRaises(DeviceUnavailable):
                    source.read(1)
                source.close()
                self.assertFalse(source.thread.is_alive())
                self.assertEqual(source.socket.fileno(), -1)

    def test_network_only_device_is_ignored(self):
        listing, server = self.mux_exchange({"DeviceList": [
            {"DeviceID": 1, "Properties": {"ConnectionType": "Network"}},
        ]})
        with patch("cable_source._mux_socket", side_effect=[listing]) as new_socket:
            with self.assertRaises(DeviceUnavailable):
                connect_phone(None)
        self.assertEqual(new_socket.call_count, 1)
        self.assertEqual(self.request_sent_to(server)["MessageType"], "ListDevices")

    def test_oversized_frame_fails_without_waiting_for_body(self):
        source, phone = self.new_session()
        phone.sendall(struct.pack("<I", MAX_PACKET + 1))
        with self.assertRaises(DeviceUnavailable):
            source.read(1)
        source.close()
        self.assertFalse(source.thread.is_alive())


if __name__ == "__main__":
    unittest.main()
