"""Synthetic-only tests for the portable memory demo."""
import sqlite3
import tempfile
import unittest
import unicodedata
from pathlib import Path

from dotkit.memory import MemoryStore, RevisionConflict


class MemoryStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "memory.db"
        self.scope = "demo"
        self.source = "fixture://journal/record-42"
        self.occurred_at = "2030-01-01T10:00:00Z"

    def _put(self, store, revision=1, text="Demo meeting is Tuesday", scope=None, key="meeting"):
        return store.put(scope or self.scope, key, revision, text, self.source, self.occurred_at)

    def test_persistence_supersession_and_provenance(self):
        with MemoryStore(self.path) as store:
            self.assertTrue(self._put(store))
            self.assertTrue(self._put(store, 2, "Demo meeting is Thursday"))
        with MemoryStore(self.path) as store:
            hits = store.search(self.scope, "meeting")
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0]["text"], "Demo meeting is Thursday")
            self.assertEqual(hits[0]["revision"], 2)
            self.assertEqual(hits[0]["source"], self.source)
            self.assertEqual(hits[0]["occurred_at"], "2030-01-01T10:00:00.000000Z")
            self.assertTrue(hits[0]["observed_at"])
            self.assertEqual(len(hits[0]["digest"]), 64)
            self.assertEqual(store.search(self.scope, "Tuesday"), [])
            self.assertEqual(store.get(self.scope, "meeting"), hits[0])

    def test_old_replay_does_not_change_freshness_or_content(self):
        with MemoryStore(self.path) as store:
            self.assertTrue(self._put(store, 2, "Demo meeting is Thursday"))
            current = store.get(self.scope, "meeting")
            self.assertFalse(self._put(store, 1))
            self.assertFalse(self._put(store, 2, "Demo meeting is Thursday"))
            self.assertEqual(store.get(self.scope, "meeting"), current)
            with self.assertRaises(RevisionConflict):
                self._put(store, 2, "Different same-revision text")
            self.assertEqual(store.get(self.scope, "meeting"), current)

    def test_deletion_and_no_resurrection(self):
        with MemoryStore(self.path) as store:
            self.assertTrue(self._put(store))
            self.assertTrue(store.delete(self.scope, "meeting", 2))
        with MemoryStore(self.path) as store:
            self.assertIsNone(store.get(self.scope, "meeting"))
            self.assertEqual(store.search(self.scope, "Tuesday meeting"), [])
            self.assertFalse(self._put(store))
            self.assertFalse(store.delete(self.scope, "meeting", 2))
            with self.assertRaises(RevisionConflict):
                self._put(store, 2)
            with self.assertRaises(RevisionConflict):
                self._put(store, 3)
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT text, source, occurred_at, digest FROM memories").fetchone(),
                             (None, None, None, None))
            self.assertEqual(db.execute("SELECT count(*) FROM memory_fts").fetchone(), (0,))

    def test_deletion_before_insert(self):
        with MemoryStore(self.path) as store:
            self.assertTrue(store.delete(self.scope, "meeting", 2))
            self.assertFalse(self._put(store))
            self.assertIsNone(store.get(self.scope, "meeting"))

    def test_same_revision_delete_is_conflict_old_delete_is_noop(self):
        with MemoryStore(self.path) as store:
            self._put(store, 2)
            self.assertFalse(store.delete(self.scope, "meeting", 1))
            with self.assertRaises(RevisionConflict):
                store.delete(self.scope, "meeting", 2)
            self.assertIsNotNone(store.get(self.scope, "meeting"))

    def test_scope_and_two_independent_keys(self):
        with MemoryStore(self.path) as store:
            self._put(store)
            self._put(store, text="Demo meeting belongs to another namespace", scope="other")
            self._put(store, text="Demo meeting with another team", key="meeting-2")
            self._put(store, 2, "Demo meeting Thursday")
            self.assertEqual(len(store.search(self.scope, "meeting")), 2)
            self.assertEqual(len(store.search("other", "meeting")), 1)
            self.assertEqual(len(store.search("other", "meeting", limit=1)), 1)
            self.assertEqual(store.search(self.scope, "namespace"), [])
            self.assertEqual(store.get(self.scope, "meeting-2")["revision"], 1)

    def test_unicode_and_bounded_literal_search(self):
        with MemoryStore(self.path) as store:
            self._put(store, text="Демонстрационная встреча в четверг")
            self.assertEqual(len(store.search(self.scope, "ЧЕТВЕРГ")), 1)
            self.assertEqual(len(store.search(self.scope, '"четверг" OR * - (')), 1)
            self.assertEqual(store.search(self.scope, "--- *"), [])
            with self.assertRaises(ValueError):
                store.search(self.scope, "x" * 1025)
            with self.assertRaises(ValueError):
                store.search(self.scope, "x", limit=0)

    def test_decomposed_unicode_search_preserves_source_text(self):
        text = unicodedata.normalize("NFD", "мой маяк")
        with MemoryStore(self.path) as store:
            self._put(store, text=text)
            hits = store.search(self.scope, "мой")
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0]["text"], text)

    def test_validation_does_not_write(self):
        with MemoryStore(self.path) as store:
            with self.assertRaises(ValueError):
                self._put(store, True)
            with self.assertRaises(ValueError):
                store.put(self.scope, "meeting", 1, "demo", self.source, "2030-01-01T01:00:00")
            self.assertIsNone(store.get(self.scope, "meeting"))

    def test_index_failure_rolls_back_revision_change(self):
        with MemoryStore(self.path) as store:
            self._put(store)
            with sqlite3.connect(self.path) as db:
                db.execute("DROP TABLE memory_fts")
            with self.assertRaises(sqlite3.OperationalError):
                self._put(store, 2, "Demo meeting Thursday")
            self.assertEqual(store.get(self.scope, "meeting")["revision"], 1)


if __name__ == "__main__":
    unittest.main()
