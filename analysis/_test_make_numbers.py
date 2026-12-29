# -*- coding: utf-8 -*-
"""Wilson CI and offline sqlite-graph-memory temporal probe tests."""
import json
import os
import subprocess
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "code"))
import fact_history as fh  # noqa: E402
import make_numbers as M  # noqa: E402


class TestMakeNumbersAndProbes(unittest.TestCase):
    def test_wilson_ci(self):
        if os.environ.get("BROKEN"):
            M.wilson = lambda k, n, z=1.96: (k / n, k / n - 0.01, k / n + 0.01)
        cases = [
            ((81, 263), (0.2553, 0.3662)),  # Wilson 1927 / Newcombe 1998 worked example
            ((0, 10), (0.0, 0.2775)),
            ((30, 30), (0.8865, 1.0)),
        ]
        for (k, n), (lo, hi) in cases:
            _, a, b = M.wilson(k, n)
            self.assertLess(abs(a - lo), 5e-4, f"lo mismatch for ({k}, {n}): {a} vs {lo}")
            self.assertLess(abs(b - hi), 5e-4, f"hi mismatch for ({k}, {n}): {b} vs {hi}")

    def test_fact_history_sqlite_probes_offline(self):
        proc = subprocess.run(
            [sys.executable, str(REPO / "code" / "bench_mot.py"), "fact-history-sqlite"],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        metrics = json.loads(proc.stdout)
        self.assertEqual(metrics["system"], "fact-history-sqlite")
        for key in ("as_of_accuracy", "late_fact_accuracy", "retraction_accuracy"):
            self.assertIn(key, metrics)
            self.assertEqual(metrics[key], 1.0)
        self.assertIn("invalid_retraction_rejected", metrics)
        self.assertIs(metrics["invalid_retraction_rejected"], True)
        self.assertEqual(metrics["status"], "PASS")

    def test_retract_nonexistent_id_rejected(self):
        st = fh.FactHistorySQLiteAdapter(":memory:")
        try:
            st.assert_fact("room-402", "guest", "Ivanov", "2026-10-05", reason="pms event")
            at = datetime.fromisoformat("2026-10-10").replace(tzinfo=timezone.utc)
            live_before = st.live_values("room-402", "guest", at)
            facts_before = st.facts()
            rows_before = st.rows()

            ok = st.retract("nonexistent-id", reason="test")

            self.assertFalse(ok)
            self.assertEqual(st.live_values("room-402", "guest", at), live_before)
            self.assertEqual(live_before, ["Ivanov"])
            self.assertEqual(st.facts(), facts_before)
            self.assertEqual(st.rows(), rows_before)
        finally:
            st.close()


if __name__ == "__main__":
    unittest.main()