import unittest

import experiment as e


class Checks(unittest.TestCase):
    def test_block(self):
        self.assertFalse(e.run("index", blocked="index")["ok"])

    def test_compound(self):
        self.assertEqual(set(e.run("compound")["found"]), {"cache", "config"})

    def test_no_write(self):
        self.assertFalse(e.run(mode="review")["ok"])
        with self.assertRaises(PermissionError):
            e.repair(None, "config", False)

    def test_idempotent(self):
        with e.closing(e.sqlite3.connect(":memory:")) as db:
            e.setup(db, "index")
            e.repair(db, "index", True)
            e.repair(db, "index", True)
            self.assertFalse(e.broken(db, "index"))

    def test_unknown(self):
        with self.assertRaises(ValueError):
            e.run("shell")

    def test_replan(self):
        trace = e.run("compound")["trace"]
        self.assertTrue(any(row[0] == "replan" for row in trace))
