"""Offline demo and local capability checks; no account or network access."""

import argparse
import json
import sqlite3
import tempfile
from pathlib import Path
from . import __version__
from .memory import MemoryStore
from .receipts import ReceiptStore


def doctor() -> dict:
    try:
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE VIRTUAL TABLE check_fts USING fts5(body)")
        fts = True
    except sqlite3.Error:
        fts = False
    return {
        "version": __version__,
        "sqlite": sqlite3.sqlite_version,
        "fts5": fts,
        "local_demo": "available" if fts else "unavailable",
        "google_sheets": "manual setup guide only",
        "cloudflare": "manual setup guide only",
        "external_actions": "not implemented",
        "network_required": False,
    }


def demo() -> dict:
    """Create only fictional records and effects in a temporary directory."""
    with tempfile.TemporaryDirectory(prefix="dotkit-demo-") as directory:
        path = Path(directory) / "demo.sqlite"
        with MemoryStore(path) as memory:
            memory.put("demo", "meeting", 1, "Project meeting on Tuesday",
                       "fixture:meeting/revision-1", "2030-01-01T10:00:00Z")
            memory.put("demo", "meeting", 2, "Project meeting moved to Thursday",
                       "fixture:meeting/revision-2", "2030-01-02T10:00:00Z")
            stale = memory.put("demo", "meeting", 1, "Project meeting on Tuesday",
                               "fixture:meeting/revision-1", "2030-01-01T10:00:00Z")
            found = memory.search("demo", "project meeting")
            current = memory.get("demo", "meeting")
            memory.put("demo", "draft", 1, "Fictional scratch note",
                       "fixture:draft/revision-1", "2030-01-02T10:00:00Z")
            memory.delete("demo", "draft", 2)
            deleted = not memory.search("demo", "scratch")
            if current is None or len(found) != 1 or current["revision"] != 2 or not deleted or stale:
                raise RuntimeError("Synthetic memory verification failed")
            decision = {key: current[key] for key in ("text", "revision", "source", "digest")}
        with ReceiptStore(path) as receipts:
            initial = receipts.simulate("demo", "fixture.review", lose_receipt=True)
            replay = receipts.simulate("demo", "fixture.review")
            confirmed = receipts.reconcile("demo", "fixture.review")
            count = receipts.count("demo")
            if initial["status"] != "unknown" or replay["status"] != "unknown":
                raise RuntimeError("Synthetic receipt replay verification failed")
            if not confirmed or confirmed["status"] != "confirmed" or count != 1:
                raise RuntimeError("Synthetic receipt reconciliation verification failed")
        return {
            "mode": "offline synthetic demo",
            "current_decision": decision,
            "stale_revision_changed_state": stale,
            "deleted_note_searchable": not deleted,
            "simulated_receipt": {"initial": initial["status"], "replay": replay["status"],
                                  "after_reconciliation": confirmed["status"],
                                  "local_effect_count": count},
            "live_integrations_tested": False,
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    offline = sub.add_parser("demo", help="run a deterministic local synthetic example")
    offline.add_argument("--offline", required=True, action="store_true")
    sub.add_parser("doctor", help="check the local runtime and capability status")
    args = parser.parse_args()
    result = doctor() if args.command == "doctor" else demo()
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if args.command != "doctor" or result["fts5"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
