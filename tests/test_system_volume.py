"""
tests/test_system_volume.py — Test suite for System Volume, Media Controller, and Intent Routing.
Verifies real system volume changes (20%, 50%, 80%, mute, unmute) and Gatekeeper compliance.
"""

import unittest
from core.system_volume import SystemVolume, get_system_volume
from core.media_controller import get_media_controller
from core.intent_router import get_intent_router
from actions.computer_settings import computer_settings, volume_get, volume_is_muted
from core import gatekeeper
from core.gatekeeper import PolicyVerdict


class TestSystemVolumeReal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sv = get_system_volume()
        # Save initial volume and mute state to restore after tests
        cls.init_info = cls.sv.get_volume_info()

    @classmethod
    def tearDownClass(cls):
        # Restore initial volume
        cls.sv.set_volume(cls.init_info.get("raw_volume", 50))
        cls.sv.set_mute(cls.init_info.get("muted", False))

    def test_01_active_sink_detection(self):
        sink = self.sv.get_active_sink()
        self.assertIsNotNone(sink)
        self.assertTrue(len(sink) > 0)
        print(f"[TEST] Active audio sink detected: {sink}")

    def test_02_set_volume_20(self):
        res = self.sv.set_volume(20)
        self.assertTrue(res.get("success"))
        info = self.sv.get_volume_info()
        self.assertEqual(info["raw_volume"], 20)
        self.assertFalse(info["muted"])
        print(f"[TEST] 20% Volume Verified: raw={info['raw_volume']} muted={info['muted']}")

    def test_03_set_volume_50(self):
        res = self.sv.set_volume(50)
        self.assertTrue(res.get("success"))
        info = self.sv.get_volume_info()
        self.assertEqual(info["raw_volume"], 50)
        self.assertFalse(info["muted"])
        print(f"[TEST] 50% Volume Verified: raw={info['raw_volume']} muted={info['muted']}")

    def test_04_set_volume_80(self):
        res = self.sv.set_volume(80)
        self.assertTrue(res.get("success"))
        info = self.sv.get_volume_info()
        self.assertEqual(info["raw_volume"], 80)
        self.assertFalse(info["muted"])
        print(f"[TEST] 80% Volume Verified: raw={info['raw_volume']} muted={info['muted']}")

    def test_05_set_mute(self):
        res = self.sv.set_mute(True)
        self.assertTrue(res.get("success"))
        self.assertTrue(self.sv.is_muted())
        print(f"[TEST] Mute Verified: is_muted={self.sv.is_muted()}")

    def test_06_set_unmute(self):
        res = self.sv.set_mute(False)
        self.assertTrue(res.get("success"))
        self.assertFalse(self.sv.is_muted())
        self.assertEqual(self.sv.get_raw_volume(), 80)
        print(f"[TEST] Unmute Verified: is_muted={self.sv.is_muted()} raw_vol={self.sv.get_raw_volume()}")

    def test_07_relative_adjustments(self):
        self.sv.set_volume(50)
        # Volume Up (+10) -> 60
        res_up = self.sv.change_volume(10)
        self.assertEqual(self.sv.get_raw_volume(), 60)

        # Volume Down (-10) -> 50
        res_down = self.sv.change_volume(-10)
        self.assertEqual(self.sv.get_raw_volume(), 50)


class TestComputerSettingsVolumeAction(unittest.TestCase):
    def test_volume_set_via_computer_settings(self):
        for val in [20, 50, 80]:
            outcome_str = computer_settings({"action": "volume_set", "value": val})
            self.assertIn("status=done", outcome_str)
            self.assertIn(f"volume={val}", outcome_str)
            self.assertIn("verified=true", outcome_str)
            self.assertEqual(volume_get(), val)

    def test_mute_and_unmute_via_computer_settings(self):
        # Mute
        m_outcome = computer_settings({"action": "mute"})
        self.assertIn("status=done", m_outcome)
        self.assertIn("muted=true", m_outcome)
        self.assertTrue(volume_is_muted())

        # Unmute
        um_outcome = computer_settings({"action": "unmute"})
        self.assertIn("status=done", um_outcome)
        self.assertIn("muted=false", um_outcome)
        self.assertFalse(volume_is_muted())


class TestMediaControllerVolume(unittest.TestCase):
    def setUp(self):
        self.mc = get_media_controller()

    def test_mc_volume_levels(self):
        for val in [20, 50, 80]:
            res = self.mc.set_volume(f"{val}%")
            self.assertTrue(res.get("success"))
            self.assertEqual(res.get("volume"), val)
            self.assertEqual(self.mc.get_volume(), val)

    def test_mc_mute_and_unmute(self):
        res_m = self.mc.set_volume("mute")
        self.assertTrue(res_m.get("success"))
        self.assertEqual(res_m.get("volume"), 0)

        res_um = self.mc.set_volume("unmute")
        self.assertTrue(res_um.get("success"))
        self.assertGreater(res_um.get("volume"), 0)


class TestIntentRouterVolumeCommands(unittest.TestCase):
    def setUp(self):
        self.router = get_intent_router()

    def test_local_volume_handling(self):
        test_queries = [
            ("volume 20%", "set"),
            ("volume 50 karo", "set"),
            ("set volume to 80", "set"),
            ("volume thoda kam karo", "down"),
            ("awaaz badhao", "up"),
            ("mute", "mute"),
            ("mute karo", "mute"),
            ("audio mute kar do", "mute"),
            ("unmute", "unmute"),
            ("unmute karo", "unmute"),
            ("awaaz wapas chalao", "unmute"),
        ]

        for q, expected_action in test_queries:
            handled, msg, meta = self.router.route(q)
            self.assertTrue(handled, f"Query '{q}' must be handled locally without calling Gemini")
            self.assertEqual(meta.get("type"), "media_volume")
            self.assertEqual(meta.get("action"), expected_action)


class TestGatekeeperVolumeCompliance(unittest.TestCase):
    def test_volume_actions_allowed_by_gatekeeper(self):
        gk = gatekeeper
        for act in ["volume_up", "volume_down", "volume_set", "volume_mute", "unmute", "toggle_mute"]:
            dec = gk.evaluate_action("computer_settings", {"action": act, "value": 50})
            self.assertEqual(dec.verdict, PolicyVerdict.ALLOW, f"Action '{act}' must be permitted by Gatekeeper")


if __name__ == "__main__":
    unittest.main()
