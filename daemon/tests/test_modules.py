import json
import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import modules  # noqa: E402
from modules import bambu, mqtt_lite  # noqa: E402
from modules import calendar as cal  # noqa: E402
import clawticker_daemon as d  # noqa: E402
import discovery  # noqa: E402


class Enabled(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(modules.enabled({"modules": "calendar, Bambu"}), ["calendar", "bambu"])

    def test_unknown_and_empty_ignored(self):
        self.assertEqual(modules.enabled({"modules": "nope,,calendar"}), ["calendar"])
        self.assertEqual(modules.enabled({"modules": ""}), [])

    def test_payload_has_no_blocks_by_default(self):
        cfg = d.read_config("/nonexistent")
        p = d.build_payload(cfg, None, None, [], mods=[])
        self.assertNotIn("cal", p)
        self.assertNotIn("bm", p)


class LunarCalendar(unittest.TestCase):
    def test_tet_dates(self):
        self.assertEqual(cal.solar_to_lunar(29, 1, 2025)[:2], (1, 1))
        self.assertEqual(cal.solar_to_lunar(17, 2, 2026)[:2], (1, 1))
        self.assertEqual(cal.solar_to_lunar(6, 2, 2027)[:2], (1, 1))

    def test_leap_month_2023(self):
        # 2023 had a leap lunar month 2 (starting 22 Mar 2023)
        day, month, _y, leap = cal.solar_to_lunar(22, 3, 2023)
        self.assertEqual((day, month, leap), (1, 2, 1))

    def test_counts(self):
        rm, tet = cal.lunar_counts(date(2026, 11, 29))
        self.assertEqual(tet, (date(2027, 2, 6) - date(2026, 11, 29)).days)
        self.assertTrue(0 <= rm <= 30)

    def test_can_chi(self):
        self.assertEqual(cal.lunar_info(date(2026, 3, 1))["cc"], "Binh Ngo")

    def test_bucket(self):
        self.assertEqual([cal._bucket(c) for c in (0, 2, 3, 45, 61, 95, 73, 999)], [0, 1, 2, 3, 4, 5, 6, 2])

    def test_location_defaults_and_override(self):
        self.assertEqual(cal.location({}), (10.78, 106.70))
        self.assertEqual(cal.location({"calendar_lat": "21.03", "calendar_lon": "105.85"}), (21.03, 105.85))
        self.assertEqual(cal.location({"calendar_lat": "x"}), (10.78, 106.70))


class BambuState(unittest.TestCase):
    def test_merge_partial_updates(self):
        st = {}
        self.assertTrue(bambu.merge_report(st, json.dumps({"print": {"gcode_state": "RUNNING", "mc_percent": 10}}).encode()))
        self.assertTrue(bambu.merge_report(st, json.dumps({"print": {"mc_percent": 42}}).encode()))
        self.assertEqual((st["gcode_state"], st["mc_percent"]), ("RUNNING", 42))

    def test_ignores_other_messages(self):
        st = {}
        self.assertFalse(bambu.merge_report(st, b"not json"))
        self.assertFalse(bambu.merge_report(st, json.dumps({"info": {}}).encode()))
        self.assertEqual(st, {})

    def test_block(self):
        st = {"gcode_state": "RUNNING", "mc_percent": "42", "mc_remaining_time": 83, "layer_num": 120,
              "total_layer_num": 340, "nozzle_temper": 219.96, "nozzle_target_temper": 220,
              "bed_temper": 60.2, "bed_target_temper": 60, "subtask_name": "benchy.gcode.3mf"}
        b = bambu.block_from_state(st, True)
        self.assertEqual(b, {"ok": True, "st": "RUNNING", "pct": 42, "eta": 83, "ly": 120, "lt": 340,
                             "nz": 220.0, "nzt": 220, "bed": 60.2, "bedt": 60, "name": "benchy.gcode"})

    def test_block_empty_and_clamped(self):
        self.assertIsNone(bambu.block_from_state({}, True))
        self.assertEqual(bambu.block_from_state({"mc_percent": 250}, False), {"ok": False, "pct": 100})


class MqttPackets(unittest.TestCase):
    def test_remaining_length(self):
        self.assertEqual(mqtt_lite.encode_length(0), b"\x00")
        self.assertEqual(mqtt_lite.encode_length(127), b"\x7f")
        self.assertEqual(mqtt_lite.encode_length(128), b"\x80\x01")
        self.assertEqual(mqtt_lite.encode_length(16384), b"\x80\x80\x01")

    def test_connect_packet(self):
        p = mqtt_lite.connect_packet("id", "bblp", "secret", 30)
        self.assertEqual(p[0], 0x10)
        self.assertIn(b"\x00\x04MQTT\x04\xc2\x00\x1e", p)
        self.assertTrue(p.endswith(b"\x00\x06secret"))

    def test_publish_roundtrip(self):
        p = mqtt_lite.publish_packet("a/b", b"hello")
        self.assertEqual(p[0] >> 4, 3)
        self.assertEqual(mqtt_lite.parse_publish(p[0] & 15, p[2:]), ("a/b", b"hello"))

    def test_parse_publish_skips_packet_id_for_qos1(self):
        body = b"\x00\x01t" + b"\x00\x07" + b"data"
        self.assertEqual(mqtt_lite.parse_publish(0b0010, body), ("t", b"data"))


class Discovery(unittest.TestCase):
    def test_reply(self):
        self.assertEqual(discovery.reply_for(b"CLAWTICKER?", 8799), b"CLAWTICKER 1 8799")
        self.assertEqual(discovery.reply_for(b"CLAWTICKER?\n", 8787), b"CLAWTICKER 1 8787")
        self.assertIsNone(discovery.reply_for(b"hello", 8787))

    def test_over_udp(self):
        import socket, threading
        srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        srv.bind(("127.0.0.1", 0))
        port = srv.getsockname()[1]
        srv.close()
        threading.Thread(target=discovery.serve, args=(8799, ("127.0.0.1", port)), daemon=True).start()
        import time
        time.sleep(0.2)
        c = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        c.settimeout(2)
        c.sendto(b"CLAWTICKER?", ("127.0.0.1", port))
        self.assertEqual(c.recvfrom(64)[0], b"CLAWTICKER 1 8799")


if __name__ == "__main__":
    unittest.main()
