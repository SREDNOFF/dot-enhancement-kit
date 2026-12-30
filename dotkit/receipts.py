"""Deterministic, local-only receipt simulator. It has no external action API.

The fake receiver and the local receipt live in one SQLite database. This
illustrates durable deduplication and missing-confirmation handling; it does
not promise exactly-once effects for real providers or external systems.
"""

from __future__ import annotations

import hashlib
import json
from os import PathLike
import re
import sqlite3
from typing import TypedDict


class SimulationReceipt(TypedDict):
    scope: str
    operation_id: str
    status: str
    receipt_id: str | None


_ID = re.compile(r"[A-Za-z0-9._:-]{1,128}\Z")


def _identifier(value: str, name: str) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError(f"{name} must be 1–128 ASCII letters, digits or ._:-")
    return value


def _receipt_id(scope: str, operation_id: str) -> str:
    data = json.dumps([scope, operation_id], separators=(",", ":")).encode("ascii")
    return "sim-" + hashlib.sha256(data).hexdigest()


class ReceiptStore:
    """Store and reconcile fake effects; one connection per instance/thread."""

    def __init__(self, path: str | PathLike[str]) -> None:
        self._db = sqlite3.connect(path, timeout=5.0)
        self._db.row_factory = sqlite3.Row
        try:
            with self._db:
                self._db.execute("PRAGMA foreign_keys = ON")
                self._db.execute("BEGIN IMMEDIATE")
                self._db.execute("""
                    CREATE TABLE IF NOT EXISTS dotkit_simulated_effects (
                        scope TEXT NOT NULL,
                        operation_id TEXT NOT NULL,
                        receipt_id TEXT NOT NULL UNIQUE,
                        PRIMARY KEY (scope, operation_id),
                        UNIQUE (scope, operation_id, receipt_id)
                    )
                """)
                self._db.execute("""
                    CREATE TABLE IF NOT EXISTS dotkit_simulated_receipts (
                        scope TEXT NOT NULL,
                        operation_id TEXT NOT NULL,
                        status TEXT NOT NULL,
                        receipt_id TEXT,
                        PRIMARY KEY (scope, operation_id),
                        CHECK ((status = 'confirmed' AND receipt_id IS NOT NULL)
                            OR (status = 'unknown' AND receipt_id IS NULL)),
                        FOREIGN KEY (scope, operation_id)
                            REFERENCES dotkit_simulated_effects (scope, operation_id),
                        FOREIGN KEY (scope, operation_id, receipt_id)
                            REFERENCES dotkit_simulated_effects (scope, operation_id, receipt_id)
                    )
                """)
        except BaseException:
            self._db.close()
            raise

    def __enter__(self) -> ReceiptStore:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._db.close()

    def get(self, scope: str, operation_id: str) -> SimulationReceipt | None:
        """Return the locally recorded outcome, or None if no simulation exists."""
        scope = _identifier(scope, "scope")
        operation_id = _identifier(operation_id, "operation_id")
        row = self._db.execute("""
            SELECT scope, operation_id, status, receipt_id
            FROM dotkit_simulated_receipts
            WHERE scope = ? AND operation_id = ?
        """, (scope, operation_id)).fetchone()
        if row is None:
            return None
        return SimulationReceipt(**dict(row))

    def simulate(
        self, scope: str, operation_id: str, *, lose_receipt: bool = False
    ) -> SimulationReceipt:
        """Record one fake effect, optionally withholding local confirmation.

        Repeating the same (scope, operation_id) is a read of the previous
        outcome, even if it is unknown. Reconciliation is a separate step.
        No network requests or real actions are performed.
        """
        scope = _identifier(scope, "scope")
        operation_id = _identifier(operation_id, "operation_id")
        if type(lose_receipt) is not bool:
            raise ValueError("lose_receipt must be a bool")
        with self._db:
            # Reserve the write transaction before checking for prior effects.
            # Two instances cannot both decide that the same ID is new.
            self._db.execute("BEGIN IMMEDIATE")
            previous = self.get(scope, operation_id)
            if previous is not None:
                return previous

            receipt_id = _receipt_id(scope, operation_id)
            self._db.execute("""
                INSERT INTO dotkit_simulated_effects (scope, operation_id, receipt_id)
                VALUES (?, ?, ?)
            """, (scope, operation_id, receipt_id))

            result = SimulationReceipt(
                scope=scope,
                operation_id=operation_id,
                status="unknown" if lose_receipt else "confirmed",
                receipt_id=None if lose_receipt else receipt_id,
            )
            self._db.execute("""
                INSERT INTO dotkit_simulated_receipts (scope, operation_id, status, receipt_id)
                VALUES (:scope, :operation_id, :status, :receipt_id)
            """, result)
            return result

    def reconcile(self, scope: str, operation_id: str) -> SimulationReceipt | None:
        """Explicitly read the fake receiver's log. Never repeat an effect."""
        scope = _identifier(scope, "scope")
        operation_id = _identifier(operation_id, "operation_id")
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            previous = self.get(scope, operation_id)
            if previous is None or previous["status"] == "confirmed":
                return previous
            row = self._db.execute("""
                SELECT receipt_id FROM dotkit_simulated_effects
                WHERE scope = ? AND operation_id = ?
            """, (scope, operation_id)).fetchone()
            if row is None:
                # Missing evidence is not proof of failure or a retry signal.
                return previous
            self._db.execute("""
                UPDATE dotkit_simulated_receipts
                SET status = 'confirmed', receipt_id = ?
                WHERE scope = ? AND operation_id = ? AND status = 'unknown'
            """, (row["receipt_id"], scope, operation_id))
            return self.get(scope, operation_id)

    def count(self, scope: str) -> int:
        """Count actual local simulated effects, not calls to simulate()."""
        scope = _identifier(scope, "scope")
        row = self._db.execute("""
            SELECT COUNT(*) FROM dotkit_simulated_effects WHERE scope = ?
        """, (scope,)).fetchone()
        return int(row[0])
