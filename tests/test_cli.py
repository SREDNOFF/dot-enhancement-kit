import json
import os
from pathlib import Path
import subprocess
import sys
import unittest


class CLITests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "dotkit", *args],
                              cwd=Path(__file__).resolve().parents[1],
                              env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
                              text=True, capture_output=True, check=True)

    def test_demo_is_deterministic(self):
        first = json.loads(self.run_cli("demo", "--offline").stdout)
        second = json.loads(self.run_cli("demo", "--offline").stdout)
        self.assertEqual(first, second)
        self.assertIn("Thursday", first["current_decision"]["text"])
        self.assertFalse(first["stale_revision_changed_state"])
        self.assertFalse(first["deleted_note_searchable"])
        self.assertEqual(first["simulated_receipt"]["local_effect_count"], 1)
        self.assertFalse(first["live_integrations_tested"])

    def test_doctor_is_honest(self):
        result = json.loads(self.run_cli("doctor").stdout)
        self.assertTrue(result["fts5"])
        self.assertEqual(result["external_actions"], "not implemented")
        self.assertFalse(result["network_required"])


if __name__ == "__main__":
    unittest.main()
