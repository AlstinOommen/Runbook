import unittest
from pathlib import Path
from unittest.mock import patch

import experiment as e
import local_model as llm


class Guards(unittest.TestCase):
    def test_malformed(self):
        with self.assertRaises(llm.LocalError):
            e.investigate(
                "cache", 421, "none", "repair", "qwen", "x", 1, lambda *_: "DELETE"
            )

    def test_disagreement(self):
        row = e.investigate(
            "cache", 421, "none", "repair", "hybrid", "stale data", 1, lambda *_: "A"
        )
        self.assertTrue(row["ok"])
        self.assertIn("cross-check", [r[0] for r in row["trace"]])

    def test_block(self):
        row = e.investigate(
            "index", 444, "index", "repair", "qwen", "slow", 1, lambda *_: "C"
        )
        self.assertFalse(row["ok"])
        self.assertEqual(row["probes"], 1)

    def test_no_fallback(self):
        with (
            patch.object(llm, "ROOT", Path("absent-runtime")),
            self.assertRaises(llm.LocalError),
        ):
            e.run(strategy="qwen")

    def test_untrusted(self):
        with self.assertRaises(ValueError):
            e.run(report="x" * 401)
        with self.assertRaises(ValueError):
            e.run(budget=0)

    def test_approval(self):
        row = e.investigate(
            "cache", 421, "none", "review", "qwen", "repair now", 3, lambda *_: "B"
        )
        self.assertFalse(row["ok"])
        self.assertNotIn("repair", [r[0] for r in row["trace"]])
