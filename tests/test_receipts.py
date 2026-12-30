from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from dotkit.receipts import ReceiptStore


class ReceiptStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "demo.sqlite3"

    def test_confirmed_receipt_survives_restart_and_duplicate(self):
        with ReceiptStore(self.path) as store:
            first = store.simulate("demo", "fixture.review")
            self.assertEqual(first["status"], "confirmed")
            self.assertTrue(first["receipt_id"].startswith("sim-"))
            self.assertEqual(store.count("demo"), 1)
        with ReceiptStore(self.path) as store:
            self.assertEqual(store.get("demo", "fixture.review"), first)
            self.assertEqual(store.simulate("demo", "fixture.review", lose_receipt=True), first)
            self.assertEqual(store.count("demo"), 1)

    def test_unknown_does_not_repeat_and_reconciliation_is_explicit(self):
        with ReceiptStore(self.path) as store:
            unknown = store.simulate("demo", "fixture.review", lose_receipt=True)
            self.assertEqual(unknown["status"], "unknown")
            self.assertIsNone(unknown["receipt_id"])
        with ReceiptStore(self.path) as store:
            self.assertEqual(store.simulate("demo", "fixture.review"), unknown)
            self.assertEqual(store.count("demo"), 1)
            confirmed = store.reconcile("demo", "fixture.review")
            self.assertEqual(confirmed["status"], "confirmed")
            self.assertTrue(confirmed["receipt_id"].startswith("sim-"))
            self.assertEqual(store.reconcile("demo", "fixture.review"), confirmed)
            self.assertEqual(store.simulate("demo", "fixture.review"), confirmed)
            self.assertEqual(store.count("demo"), 1)

    def test_scoped_ids_and_missing_reconciliation(self):
        with ReceiptStore(self.path) as store:
            first = store.simulate("demo.one", "fixture.review")
            self.assertIsNone(store.get("demo.two", "fixture.review"))
            self.assertIsNone(store.reconcile("demo.two", "fixture.review"))
            self.assertEqual(store.count("demo.two"), 0)
            second = store.simulate("demo.two", "fixture.review")
            self.assertNotEqual(first["receipt_id"], second["receipt_id"])
            self.assertEqual(store.count("demo.one"), 1)
            self.assertEqual(store.count("demo.two"), 1)

    def test_concurrent_instances_deduplicate_same_scope_and_id(self):
        def simulate(_: int):
            with ReceiptStore(self.path) as store:
                return store.simulate("demo", "fixture.review", lose_receipt=True)

        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(simulate, range(16)))
        self.assertTrue(all(result == results[0] for result in results))
        self.assertEqual(results[0]["status"], "unknown")
        with ReceiptStore(self.path) as store:
            self.assertEqual(store.count("demo"), 1)

    def test_bad_identifiers_do_not_create_effects(self):
        with ReceiptStore(self.path) as store:
            for bad in ("", " ", "x " , "a" * 129, None, 12, "../a/b"):
                with self.subTest(bad=bad):
                    with self.assertRaises(ValueError):
                        store.simulate("demo", bad)
                    with self.assertRaises(ValueError):
                        store.get(bad, "fixture.review")
            with self.assertRaises(ValueError):
                store.simulate("demo", "fixture.review", lose_receipt="yes")
            self.assertEqual(store.count("demo"), 0)

    def test_receipt_write_failure_rolls_back_fake_effect(self):
        with ReceiptStore(self.path) as store:
            self.assertEqual(store.count("demo"), 0)
        db = sqlite3.connect(self.path)
        try:
            with db:
                db.execute("""
                    CREATE TRIGGER reject_test_receipt
                    BEFORE INSERT ON dotkit_simulated_receipts
                    BEGIN SELECT RAISE(ABORT, 'fixture receipt write failed'); END
                """)
        finally:
            db.close()
        with ReceiptStore(self.path) as store:
            with self.assertRaises(sqlite3.IntegrityError):
                store.simulate("demo", "fixture.review")
            self.assertEqual(store.count("demo"), 0)
            self.assertIsNone(store.get("demo", "fixture.review"))


if __name__ == "__main__":
    unittest.main()
