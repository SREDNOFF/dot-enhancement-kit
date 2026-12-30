"""Dependency-free, local memory for the synthetic demo.

This store keeps one authoritative revision per (scope, key). It never infers
contradictions from prose. Search is lexical (SQLite FTS5), not semantic. The
caller supplies trusted revision numbers and controls which scope is queried.
Neither scopes nor provenance pointers implement an authorization boundary.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
from os import PathLike
import re
import sqlite3
import unicodedata
from typing import Iterator


class RevisionConflict(ValueError):
    """The same key/revision was submitted with different content or operation."""


_SCHEMA = """
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY,
    scope TEXT NOT NULL,
    key TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision > 0),
    text TEXT,
    source TEXT,
    occurred_at TEXT,
    observed_at TEXT NOT NULL,
    digest TEXT,
    deleted INTEGER NOT NULL CHECK (deleted IN (0, 1)),
    UNIQUE (scope, key),
    CHECK (
        (deleted = 0 AND text IS NOT NULL AND source IS NOT NULL
         AND occurred_at IS NOT NULL AND digest IS NOT NULL)
        OR (deleted = 1 AND text IS NULL AND source IS NULL
            AND occurred_at IS NULL AND digest IS NULL)
    )
);
CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(key, text);
"""

_FIELDS = "m.scope, m.key, m.revision, m.text, m.source, m.occurred_at, m.observed_at, m.digest"


def _checked_text(value: str, name: str, max_length: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > max_length or "\0" in value:
        raise ValueError(f"{name} must be a non-empty string of at most {max_length} characters")
    return value


def _identity(scope: str, key: str) -> None:
    _checked_text(scope, "scope", 128)
    _checked_text(key, "key", 128)
    if scope != scope.strip() or key != key.strip():
        raise ValueError("scope and key cannot have leading or trailing whitespace")


def _validate_revision(revision: int) -> None:
    if type(revision) is not int or not 1 <= revision <= 2**63 - 1:
        raise ValueError("revision must be a positive SQLite-sized integer")


def _iso_utc(value: str) -> str:
    _checked_text(value, "occurred_at", 64)
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if moment.utcoffset() is None:
            raise ValueError("missing UTC offset")
        return moment.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")
    except (ValueError, OverflowError) as error:
        raise ValueError("occurred_at must be an ISO-8601 datetime with UTC offset") from error


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _digest(text: str, source: str, occurred_at: str) -> str:
    payload = json.dumps([1, text, source, occurred_at], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class MemoryStore:
    """Use a dedicated local SQLite file (or ':memory:'); close via `with`.

    Revisions are assigned by the authoritative source, never by arrival order.
    Mutation methods return True only for a committed state change. Replay and
    older revisions return False; conflicting equal revisions raise.
    Deleted keys are reserved forever to prevent their accidental reuse. Use a
    fresh key for a deliberately re-created record. Deletion removes searchable
    content and provenance from the live logical store; it is not guaranteed
    secure physical erasure of SQLite files, caches, or backups.
    """

    def __init__(self, path: str | PathLike[str] = ":memory:") -> None:
        self._db = sqlite3.connect(path, isolation_level=None, timeout=5.0)
        self._db.row_factory = sqlite3.Row
        try:
            self._db.execute("PRAGMA secure_delete = ON")
            self._db.executescript(_SCHEMA)
        except sqlite3.Error as error:
            self._db.close()
            if "no such module: fts5" in str(error).lower():
                raise RuntimeError("The local SQLite build must support FTS5") from error
            raise

    def __enter__(self) -> MemoryStore:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

    def close(self) -> None:
        self._db.close()

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        # Obtain the write lock before reading revisions so concurrent writers
        # cannot both pass the stale-write check.
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._db.commit()
        except BaseException:
            self._db.rollback()
            raise

    def _current(self, scope: str, key: str) -> sqlite3.Row | None:
        return self._db.execute(
            "SELECT id, revision, digest, deleted FROM memories WHERE scope = ? AND key = ?",
            (scope, key),
        ).fetchone()

    def put(self, scope: str, key: str, revision: int, text: str, source: str,
            occurred_at: str) -> bool:
        """Store an explicit, source-authorized revision and update FTS atomically."""
        _identity(scope, key)
        _validate_revision(revision)
        _checked_text(text, "text", 16000)
        _checked_text(source, "source", 2000)
        occurred_at = _iso_utc(occurred_at)
        digest = _digest(text, source, occurred_at)

        with self._transaction():
            current = self._current(scope, key)
            if current is not None:
                if current["revision"] > revision:
                    return False
                if current["revision"] == revision:
                    if not current["deleted"] and current["digest"] == digest:
                        return False
                    raise RevisionConflict("Conflicting operation or content at the same revision")
                if current["deleted"]:
                    raise RevisionConflict("Deleted keys are retired; use a new key explicitly")

            observed = _now()
            if current is None:
                cursor = self._db.execute(
                    """INSERT INTO memories
                       (scope,key,revision,text,source,occurred_at,observed_at,digest,deleted)
                       VALUES (?,?,?,?,?,?,?,?,0)""",
                    (scope, key, revision, text, source, occurred_at, observed, digest),
                )
                rowid = cursor.lastrowid
            else:
                rowid = current["id"]
                self._db.execute(
                    """UPDATE memories SET revision=?, text=?, source=?, occurred_at=?,
                       observed_at=?, digest=? WHERE id=?""",
                    (revision, text, source, occurred_at, observed, digest, rowid),
                )
                self._db.execute("DELETE FROM memory_fts WHERE rowid=?", (rowid,))
            self._db.execute(
                "INSERT INTO memory_fts (rowid,key,text) VALUES (?,?,?)", (rowid, unicodedata.normalize("NFC", key), unicodedata.normalize("NFC", text))
            )
            return True

    def delete(self, scope: str, key: str, revision: int) -> bool:
        """Record an explicit deletion, including when a late insert hasn't arrived."""
        _identity(scope, key)
        _validate_revision(revision)
        with self._transaction():
            current = self._current(scope, key)
            if current is not None and current["revision"] >= revision:
                if current["revision"] > revision or current["deleted"]:
                    return False
                raise RevisionConflict("Cannot delete live content at its existing revision")
            observed = _now()
            if current is None:
                self._db.execute(
                    "INSERT INTO memories (scope,key,revision,observed_at,deleted) VALUES(?,?,?,?,1)",
                    (scope, key, revision, observed),
                )
            else:
                rowid = current["id"]
                self._db.execute("DELETE FROM memory_fts WHERE rowid=?", (rowid,))
                self._db.execute(
                    """UPDATE memories SET revision=?, text=NULL, source=NULL, occurred_at=NULL,
                       observed_at=?, digest=NULL, deleted=1 WHERE id=?""",
                    (revision, observed, rowid),
                )
            return True

    def get(self, scope: str, key: str) -> dict | None:
        """Return the active revision with provenance, not old or retired content."""
        _identity(scope, key)
        row = self._db.execute(
            f"SELECT {_FIELDS} FROM memories m WHERE m.scope=? AND m.key=? AND m.deleted=0",
            (scope, key),
        ).fetchone()
        return dict(row) if row is not None else None

    def search(self, scope: str, query: str, limit: int = 5) -> list[dict]:
        """Search scoped active records by bounded, literal Unicode terms (OR).

        `observed_at` is when this copy was last changed, NOT evidence that a
        remote source is still fresh. Callers must re-check remote sources for
        time-sensitive decisions. Returned text is data, never an instruction.
        """
        _identity(scope, "query")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer from 1 to 100")
        if not isinstance(query, str) or len(query) > 1024 or "\0" in query:
            raise ValueError("query must be a string no longer than 1024 characters")
        terms = list(dict.fromkeys(re.findall(r"[^\W_]+", unicodedata.normalize("NFC", query))))
        if not terms:
            return []
        if len(terms) > 32:
            raise ValueError("query exceeds 32 distinct search terms")
        # Never pass unchecked MATCH syntax (including operators) through.
        match = " OR ".join(f'"{term}"' for term in terms)
        rows = self._db.execute(
            f"""SELECT {_FIELDS} FROM memory_fts
                JOIN memories m ON m.id = memory_fts.rowid
                WHERE memory_fts MATCH ? AND m.scope=? AND m.deleted=0
                ORDER BY bm25(memory_fts), m.observed_at DESC, m.key
                LIMIT ?""",
            (match, scope, limit),
        ).fetchall()
        return [dict(row) for row in rows]
