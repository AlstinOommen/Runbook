import unittest

import experiment as e


class Workflow(unittest.TestCase):
    def test_abort_restores_data_and_ddl(self):
        for fault in e.TOOLS:
            result = e.run(fault, mode="rollback")
            row = result["evidence"][0]
            self.assertNotEqual(row["before"], row["proposed"])
            self.assertEqual(row["after"], row["before"])
            self.assertFalse(result["ok"])

    def test_read_only_vs_commit(self):
        self.assertNotIn("proposed", e.run(mode="review")["evidence"][0])
        for row in e.run("compound")["evidence"]:
            self.assertNotEqual(row["before"], row["after"])
            self.assertEqual(row["proposed"], row["after"])
