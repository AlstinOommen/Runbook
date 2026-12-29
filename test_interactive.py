import base64
import sqlite3
import unittest

import interactive as ui


class OperatorTest(unittest.TestCase):
    def start(self, **kwargs):
        self.token = ui.step("start", **kwargs)["token"]
        self.addCleanup(lambda: ui.sessions.pop(self.token).db.close())

    def advance(self, action):
        return ui.step(action, self.token)

    def test_rollback(self):
        self.start()
        with self.assertRaises(ValueError):
            self.advance("commit")
        self.assertEqual(self.advance("agent")["phase"], "found")
        self.assertEqual(self.advance("stage")["values"]["cache"], "current")
        self.assertTrue(ui.sessions[self.token].db.in_transaction)
        self.assertEqual(self.advance("rollback")["values"]["cache"], "old")

    def test_sqlite_export(self):
        self.start()
        self.advance("cache")
        pending = self.advance("stage")
        self.assertTrue(pending["pending"])
        self.assertIsNone(pending["database"])
        final = self.advance("commit")
        self.assertIn("COMMIT", final["sql"])
        if hasattr(sqlite3.Connection, "deserialize"):
            db = sqlite3.connect(":memory:")
            self.addCleanup(db.close)
            db.deserialize(base64.b64decode(final["database"]))
            self.assertEqual(db.execute("SELECT v FROM cache").fetchone(), ("current",))

    def test_compound(self):
        self.start(fault="compound")
        for expected in ("ready", "done"):
            self.assertEqual(self.advance("agent")["phase"], "found")
            self.advance("stage")
            self.assertEqual(self.advance("commit")["phase"], expected)

    def test_limit(self):
        self.start(blocked="cache", budget=1)
        self.assertEqual(self.advance("agent")["phase"], "exhausted")
        with self.assertRaises(ValueError):
            self.advance("stage")

    def test_manual(self):
        self.start(fault="index")
        self.advance("cache")
        with self.assertRaises(ValueError):
            self.advance("cache")
        self.advance("index")
        self.assertEqual(self.advance("deny")["values"]["index"], "Table scan")
