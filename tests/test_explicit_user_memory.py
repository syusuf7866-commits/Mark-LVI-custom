"""
tests/test_explicit_user_memory.py — Tests for Explicit User Memory Persistence in MARK LVI.
"""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from core.intent_router import get_intent_router
from core.user_memory import (
    save_explicit_memory,
    get_all_explicit_memories,
    search_explicit_memories,
    delete_explicit_memory,
    is_explicit_memory_command,
    handle_memory_command,
    LONG_TERM_PATH,
)
from memory.memory_manager import load_memory, format_memory_for_prompt


class TestExplicitUserMemory(unittest.TestCase):

    def setUp(self):
        # Backup existing memory
        self.backup_data = None
        if LONG_TERM_PATH.is_file():
            self.backup_data = LONG_TERM_PATH.read_text(encoding="utf-8")

    def tearDown(self):
        # Restore backup
        if self.backup_data is not None:
            LONG_TERM_PATH.write_text(self.backup_data, encoding="utf-8")

    def test_explicit_memory_command_classification(self):
        """Verify command recognition and entity extraction for Hindi, Hinglish, and English."""
        # 1. Store commands
        is_mem, action, content = is_explicit_memory_command("MARK, yaad rakhna ki mera exam 15 March ko hai")
        self.assertTrue(is_mem)
        self.assertEqual(action, "store")
        self.assertIn("mera exam 15 March ko hai", content)

        is_mem, action, content = is_explicit_memory_command("ye baat yaad rakhna ki meri car ka number HR26 1234 hai")
        self.assertTrue(is_mem)
        self.assertEqual(action, "store")
        self.assertIn("meri car ka number HR26 1234 hai", content)

        is_mem, action, content = is_explicit_memory_command("store this: my locker code is 9988")
        self.assertTrue(is_mem)
        self.assertEqual(action, "store")
        self.assertIn("my locker code is 9988", content)

        is_mem, action, content = is_explicit_memory_command("remember that my flight is at 6am")
        self.assertTrue(is_mem)
        self.assertEqual(action, "store")
        self.assertIn("my flight is at 6am", content)

        # 2. List commands
        is_mem, action, _ = is_explicit_memory_command("tumhe kya kya yaad hai?")
        self.assertTrue(is_mem)
        self.assertEqual(action, "list")

        is_mem, action, _ = is_explicit_memory_command("what do you remember about me?")
        self.assertTrue(is_mem)
        self.assertEqual(action, "list")

        # 3. Recall commands
        is_mem, action, content = is_explicit_memory_command("kya tumhe yaad hai mera exam kab hai?")
        self.assertTrue(is_mem)
        self.assertEqual(action, "recall")

        # 4. Non-memory commands (must return False)
        is_mem, _, _ = is_explicit_memory_command("kya time hua hai?")
        self.assertFalse(is_mem)

        is_mem, _, _ = is_explicit_memory_command("play Arijit Singh songs")
        self.assertFalse(is_mem)

        is_mem, _, _ = is_explicit_memory_command("take a screenshot")
        self.assertFalse(is_mem)

    def test_save_and_persistence_across_restart(self):
        """Verify saving to disk, reading after reload, and prompt injection."""
        # 1. Save explicit memory
        test_fact = "Mera roll number 42 hai aur section B hai"
        ok, spoken, meta = save_explicit_memory(test_fact, key="student_roll_number")
        self.assertTrue(ok)
        self.assertIn("yaad rakh liya", spoken)

        # 2. Verify disk file contains explicit_memories
        self.assertTrue(LONG_TERM_PATH.is_file())
        disk_data = json.loads(LONG_TERM_PATH.read_text(encoding="utf-8"))
        self.assertIn("explicit_memories", disk_data)
        self.assertIn("student_roll_number", disk_data["explicit_memories"])
        self.assertEqual(disk_data["explicit_memories"]["student_roll_number"]["fact"], test_fact)

        # 3. Simulate Restart: read freshly from disk and check format_memory_for_prompt
        reloaded_mem = load_memory()
        prompt_block = format_memory_for_prompt(reloaded_mem)
        self.assertIn("[EXPLICIT USER MEMORIES — THINGS USER ASKED YOU TO REMEMBER]", prompt_block)
        self.assertIn("Student Roll Number", prompt_block)
        self.assertIn(test_fact, prompt_block)

        # 4. Search and recall
        results = search_explicit_memories("roll number")
        self.assertTrue(len(results) > 0)
        self.assertEqual(results[0]["fact"], test_fact)

        # 5. Clean up
        delete_explicit_memory("student_roll_number")

    def test_intent_router_end_to_end_memory_flow(self):
        """Verify IntentRouter captures memory commands, saves them, and recalls them."""
        router = get_intent_router()

        # Step 1: Tell MARK to remember
        handled, resp, meta = router.route("MARK, yaad rakhna ki meri bike ka number DL05 8899 hai")
        self.assertTrue(handled)
        self.assertIn("yaad rakh liya", resp)
        self.assertEqual(meta.get("type"), "memory_stored")

        # Step 2: Ask MARK what is remembered
        handled2, resp2, meta2 = router.route("tumhe kya kya yaad hai?")
        self.assertTrue(handled2)
        self.assertIn("DL05 8899", resp2)
        self.assertEqual(meta2.get("type"), "memory_list")

        # Step 3: Ask MARK about the specific bike number
        handled3, resp3, meta3 = router.route("kya tumhe yaad hai meri bike ka number?")
        self.assertTrue(handled3)
        self.assertIn("DL05 8899", resp3)
        self.assertEqual(meta3.get("type"), "memory_recalled")

        # Step 4: Forget memory
        handled4, resp4, _ = router.route("ye bhool jao ki bike ka number")
        self.assertTrue(handled4)
        self.assertIn("bhula diya", resp4)


if __name__ == "__main__":
    unittest.main()
