"""Smoke test for examples/run_demo.py."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class DemoTests(unittest.TestCase):
    def test_run_demo_exits_zero_and_shows_blocked_then_clean(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-B", str(ROOT / "examples" / "run_demo.py")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
        self.assertIn("exit=1 status=blocked", proc.stdout)
        self.assertIn("exit=0 status=clean", proc.stdout)
        self.assertIn("CG001", proc.stdout)
        self.assertIn("CG004", proc.stdout)


if __name__ == "__main__":
    unittest.main()
