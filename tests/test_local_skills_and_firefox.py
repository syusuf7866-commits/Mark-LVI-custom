"""
tests/test_local_skills_and_firefox.py — Unit Tests for Local Skills, Media Controller & Firefox Integration.
"""

import unittest
from pathlib import Path

from core.local_skills import calculate_expression, convert_units, get_system_diagnostics
from core.media_controller import get_media_controller
from core.firefox_controller import get_firefox_controller, is_firefox_running, get_firefox_profile_path
from core.intent_router import get_intent_router
from core.language_manager import (
    get_current_language,
    set_language,
    is_hindi,
    is_english,
    get_startup_greeting,
    LANG_HINDI,
    LANG_ENGLISH
)


class TestLocalSkills(unittest.TestCase):
    def test_calculator_basic(self):
        self.assertEqual(calculate_expression("25 * 4"), 100)
        self.assertEqual(calculate_expression("120 + 35 - 15"), 140)
        self.assertEqual(calculate_expression("500 / 20"), 25)

    def test_calculator_percentage(self):
        self.assertAlmostEqual(calculate_expression("15% of 1200"), 180.0)
        self.assertAlmostEqual(calculate_expression("20 percent of 50"), 10.0)

    def test_calculator_safe_functions(self):
        self.assertEqual(calculate_expression("sqrt(144)"), 12.0)
        self.assertEqual(calculate_expression("abs(-42)"), 42)

    def test_calculator_security_blocks(self):
        # Must block code execution, system calls, and arbitrary syntax
        self.assertIsNone(calculate_expression("__import__('os').system('ls')"))
        self.assertIsNone(calculate_expression("open('/etc/passwd').read()"))

    def test_unit_conversions(self):
        self.assertIn("6.21 miles", convert_units("10 km to miles"))
        self.assertIn("16.09 kilometers", convert_units("10 miles to km"))
        self.assertIn("212.0°F", convert_units("100 c to f"))
        self.assertIn("0.0°C", convert_units("32 f to c"))
        self.assertIn("11.02 pounds", convert_units("5 kg to lbs"))

    def test_system_diagnostics(self):
        diag = get_system_diagnostics()
        self.assertIn("cpu_percent", diag)
        self.assertIn("ram_percent", diag)
        self.assertIn("summary", diag)
        self.assertGreater(diag["ram_total_gb"], 0)


class TestMediaController(unittest.TestCase):
    def setUp(self):
        self.mc = get_media_controller()

    def test_volume_control(self):
        # Set absolute volume
        res = self.mc.set_volume("40%")
        self.assertTrue(res.get("success"))
        self.assertEqual(res.get("volume"), 40)

        # Set relative volume up
        res_up = self.mc.set_volume("up")
        self.assertTrue(res_up.get("success"))
        self.assertGreaterEqual(res_up.get("volume"), 40)

        # Set relative volume down
        res_down = self.mc.set_volume("down")
        self.assertTrue(res_down.get("success"))

    def test_playback_lifecycle(self):
        pause_res = self.mc.pause()
        self.assertTrue(pause_res.get("success"))
        self.assertEqual(pause_res.get("status"), "paused")

        resume_res = self.mc.resume()
        self.assertTrue(resume_res.get("success"))
        self.assertEqual(resume_res.get("status"), "playing")

        track = self.mc.get_current_track()
        self.assertIn("title", track)
        self.assertIn("status", track)


class TestFirefoxController(unittest.TestCase):
    def setUp(self):
        self.fc = get_firefox_controller()

    def test_is_running(self):
        # Firefox was verified running on system
        self.assertTrue(is_firefox_running())

    def test_profile_path(self):
        profile = get_firefox_profile_path()
        self.assertIsNotNone(profile)
        self.assertTrue(Path(profile).exists())

    def test_youtube_track_lookup(self):
        res = self.fc.play_youtube_track("relaxing lo-fi music")
        self.assertTrue(res.get("success"))
        self.assertTrue(res.get("verified"))
        self.assertIn("youtube.com", res.get("url"))


class TestIntentRouter(unittest.TestCase):
    def setUp(self):
        self.router = get_intent_router()

    def test_local_routing(self):
        queries = [
            ("hello", "greeting"),
            ("what time is it", "time_date"),
            ("what is 50 * 2", "math"),
            ("convert 100 c to f", "unit_conversion"),
            ("check cpu", "system_info"),
            ("volume thoda kam karo", "media_volume"),
            ("next song", "media_control"),
            ("pause", "media_control"),
            ("search for mars rovers", "browser_search"),
            ("search youtube for relaxing music", "youtube_search"),
        ]
        for q, expected_type in queries:
            handled, reply, meta = self.router.route(q)
            self.assertTrue(handled, f"Query '{q}' should be handled locally")
            self.assertEqual(meta.get("type"), expected_type)

    def test_hindi_and_media_commands(self):
        hindi_queries = [
            ("speak in english", "language_switch"),
            ("hindi mein bolo", "language_switch"),
            ("arijit singh ka song chalao", "media_play"),
            ("isko pause karo", "media_control"),
            ("wapas chalao", "media_control"),
            ("ab next song play karo", "media_control"),
            ("thoda scroll down karo", "scroll"),
            ("fullscreen karo", "fullscreen"),
        ]
        for q, expected_type in hindi_queries:
            handled, reply, meta = self.router.route(q)
            self.assertTrue(handled, f"Hindi query '{q}' should be handled locally")
            self.assertEqual(meta.get("type"), expected_type)

    def test_complex_fallback_to_gemini(self):
        complex_queries = [
            "Write a python script that implements a red-black tree with deletion",
            "Can you explain the philosophical differences between Nietzsche and Schopenhauer?",
            "Review this architecture diagram and suggest microservice splits"
        ]
        for q in complex_queries:
            handled, reply, meta = self.router.route(q)
            self.assertFalse(handled, f"Query '{q}' should NOT be handled locally (must pass to Gemini)")


class TestLanguageManager(unittest.TestCase):
    def setUp(self):
        # Reset to default Hindi before each test
        set_language(LANG_HINDI)

    def tearDown(self):
        # Always leave in Hindi
        set_language(LANG_HINDI)

    def test_default_is_hindi(self):
        self.assertEqual(get_current_language(), LANG_HINDI)
        self.assertTrue(is_hindi())
        self.assertFalse(is_english())

    def test_switch_to_english_and_back(self):
        # Switch to English
        ok_en, _ = set_language(LANG_ENGLISH)
        self.assertTrue(ok_en)
        self.assertTrue(is_english())
        self.assertFalse(is_hindi())

        # Switch back to Hindi
        ok_hi, _ = set_language(LANG_HINDI)
        self.assertTrue(ok_hi)
        self.assertTrue(is_hindi())
        self.assertFalse(is_english())

    def test_reject_unsupported_languages(self):
        # Unsupported languages like Korean, Turkish, Spanish must be rejected
        ok_ko, _ = set_language("Korean")
        self.assertFalse(ok_ko)
        self.assertEqual(get_current_language(), LANG_HINDI)

        ok_tr, _ = set_language("Turkish")
        self.assertFalse(ok_tr)
        self.assertEqual(get_current_language(), LANG_HINDI)

    def test_startup_greeting(self):
        greeting_hi = get_startup_greeting()
        self.assertIn("Namaste", greeting_hi)
        self.assertIn("Mark", greeting_hi)

        set_language(LANG_ENGLISH)
        greeting_en = get_startup_greeting()
        self.assertIn("Mark", greeting_en)
        self.assertTrue("Hello" in greeting_en or "assist" in greeting_en)


if __name__ == "__main__":
    unittest.main()
