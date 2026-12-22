import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from callpilot_bridge import CallPilotTwilioBridge  # noqa: E402


class TestCallPilotTwilioBridge(unittest.TestCase):
    def test_full_repair_writes_jsonl_journal(self):
        with tempfile.TemporaryDirectory() as td:
            bridge = CallPilotTwilioBridge(journal_dir=td)
            bridge.on_incoming("CA001")
            r2 = bridge.on_issue("CA001", "Printer jammed on floor 2")
            self.assertEqual(r2["state"], "confirming")
            self.assertFalse(r2["should_end_call"])
            r3 = bridge.on_confirm("CA001", True)
            self.assertEqual(r3["state"], "ticket_created")
            self.assertTrue(r3["should_end_call"])
            self.assertTrue(r3["ticket"].startswith("REP-"))
            # Idempotent retry on same call_sid returns identical ticket
            r4 = bridge.on_confirm("CA001", True)
            self.assertEqual(r3["ticket"], r4["ticket"])
            jpath = Path(r3["journal_file"])
            lines = [json.loads(x) for x in jpath.read_text(encoding="utf-8").splitlines() if x.strip()]
            self.assertEqual(lines[0]["kind"], "session_started")
            self.assertGreaterEqual(len(lines), 7)

    def test_sensitive_data_refused_and_logged(self):
        with tempfile.TemporaryDirectory() as td:
            bridge = CallPilotTwilioBridge(journal_dir=td)
            bridge.on_incoming("CA002")
            res = bridge.on_issue("CA002", "my credit card CVV is 123")
            self.assertEqual(res.get("code"), "SENSITIVE_DATA_REFUSED")
            self.assertTrue(res["should_end_call"])
            kinds = [json.loads(x).get("kind") for x in Path(res["journal_file"]).read_text(encoding="utf-8").splitlines()]
            self.assertIn("sensitive_refused", kinds)

    def test_barge_in_and_close_logged(self):
        with tempfile.TemporaryDirectory() as td:
            bridge = CallPilotTwilioBridge(journal_dir=td)
            bridge.on_incoming("CA003")
            bridge.queue_playback("CA003", ["chunk1", "chunk2"])
            bridge.handle_barge_in("CA003")
            self.assertEqual(bridge.flow.playback["CA003"], [])
            row = bridge.close("CA003")
            self.assertEqual(row["human"], "NEEDS_HUMAN")
            kinds = [json.loads(x).get("kind") for x in (Path(td) / "CA003.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertIn("barge_in", kinds)
            self.assertIn("session_closed", kinds)


if __name__ == "__main__":
    unittest.main()
