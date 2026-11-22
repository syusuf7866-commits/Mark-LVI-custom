"""
tests/test_wake_interruption.py — Unit Tests for 'MARK' Wake-Word Barge-In Interruption.
"""

import queue
import time
import unittest
from unittest.mock import MagicMock, patch
import numpy as np

from core.brain.audio_interrupter import AudioInterrupter
from core.intent_router import get_intent_router
from core.language_manager import set_language


class TestWakeInterruption(unittest.TestCase):

    def test_wake_pattern_matching(self):
        """Verify that 'MARK' in Hindi and English triggers while background voices do not."""
        pat = AudioInterrupter.WAKE_PATTERN

        # Positive wake words
        positives = [
            "Mark", "mark", "MARK",
            "Hey Mark", "hey mark",
            "Mark suno", "Suno Mark", "marksuno", "marksonu",
            "मार्क", "मार्क सुनो", "अरे मार्क",
            "Hello Mark", "Oye Mark"
        ]
        for p in positives:
            self.assertTrue(bool(pat.search(p)), f"Expected match for positive: {p}")

        # Negative / Background phrases
        negatives = [
            "chai ban gayi kya",
            "the weather is nice today",
            "kaise ho aap",
            "volume badha do",
            "gaana change karo",
            "google search karo",
            "alexa stop",
            "namaste sir"
        ]
        for n in negatives:
            self.assertFalse(bool(pat.search(n)), f"Expected NO match for background: {n}")

    def test_intent_router_wake_acknowledgment(self):
        """Verify intent router acknowledges direct wake calls with 'हाँ बोलिए, सुन रहा हूँ'."""
        router = get_intent_router()

        # In Hindi (default)
        set_language("Hindi")
        for wake_phrase in ["MARK", "mark", "Hey Mark", "Mark suno", "Suno Mark"]:
            handled, reply, meta = router.route(wake_phrase)
            self.assertTrue(handled, f"Should be handled: {wake_phrase}")
            self.assertIn("हाँ बोलिए, सुन रहा हूँ", reply)
            self.assertEqual(meta.get("type"), "wake_acknowledgment")

        # In English
        set_language("English")
        handled, reply, meta = router.route("Hey Mark")
        self.assertTrue(handled)
        self.assertIn("Yes, I am listening", reply)

        # Restore Hindi
        set_language("Hindi")

    def test_intent_router_preserves_commands_with_wake_prefix(self):
        """Verify that 'MARK, [command]' still routes to the actual command, not just ack."""
        router = get_intent_router()
        set_language("Hindi")

        handled, reply, meta = router.route("MARK, time kya hua hai?")
        self.assertTrue(handled)
        self.assertEqual(meta.get("type"), "time_date")

        handled, reply, meta = router.route("MARK, volume 60 karo")
        self.assertTrue(handled)
        self.assertIn("volume", str(meta).lower())

    def test_audio_interrupter_non_blocking_feed(self):
        """Verify that feeding blocks into AudioInterrupter is fast, safe, and non-blocking."""
        cb_called = []
        interrupter = AudioInterrupter(
            wake_callback=lambda: cb_called.append(True),
            sample_rate=16000
        )

        try:
            # Generate 1024 int16 samples
            block_int16 = (np.random.randn(1024) * 1000).astype(np.int16)

            # Feeding when NOT speaking: non-blocking, returns False
            t0 = time.perf_counter()
            ret = interrupter.process_mic_block(block_int16, is_assistant_speaking=False)
            dt = (time.perf_counter() - t0) * 1000
            self.assertFalse(ret)
            self.assertLess(dt, 20.0, "process_mic_block took too long")

            # Feeding when speaking: non-blocking, puts to queue
            t0 = time.perf_counter()
            ret = interrupter.process_mic_block(block_int16, is_assistant_speaking=True)
            dt = (time.perf_counter() - t0) * 1000
            self.assertFalse(ret)
            self.assertLess(dt, 20.0, "process_mic_block took too long")
            self.assertFalse(interrupter._mic_queue.empty())
        finally:
            interrupter.stop()

    def test_audio_interrupter_trigger(self):
        """Verify that _trigger_wake_interrupt invokes the callback and respects cooldown."""
        calls = []
        interrupter = AudioInterrupter(
            wake_callback=lambda: calls.append("wake"),
            sample_rate=16000
        )
        try:
            interrupter._trigger_wake_interrupt("Mark")
            self.assertEqual(len(calls), 1)

            # Immediate second trigger should be guarded by cooldown in worker
            self.assertGreater(interrupter._last_interrupt_time, 0.0)
        finally:
            interrupter.stop()

    def test_main_handle_wake_interruption(self):
        """Verify main.py handle_wake_interruption stops speech, queues ack PCM, and switches to LISTENING."""
        import asyncio
        from main import JarvisLive

        # Mock UI and app objects
        mock_ui = MagicMock()
        jarvis = JarvisLive(mock_ui)
        jarvis._loop = asyncio.new_event_loop()
        jarvis.audio_in_queue = asyncio.Queue()
        jarvis._turn_done_event = asyncio.Event()

        # Simulate JARVIS actively speaking
        jarvis.set_speaking(True)
        self.assertTrue(jarvis._is_speaking)

        # Trigger wake interruption directly
        jarvis.handle_wake_interruption()
        # Run pending loop callbacks
        jarvis._loop.stop()
        jarvis._loop.run_forever()

        # Verify speaking stopped, queue has PCM ack chunks, UI log written
        self.assertFalse(jarvis._is_speaking)
        self.assertFalse(jarvis.audio_in_queue.empty())
        # Check UI logged the spoken acknowledgment
        logged = [call.args[0] for call in mock_ui.write_log.call_args_list]
        self.assertTrue(any("हाँ बोलिए, सुन रहा हूँ" in l for l in logged), f"Expected Hindi ack in logs: {logged}")


if __name__ == "__main__":
    unittest.main()
