"""Offline publication hygiene check for a deliberately staged public text tree.

Not a security scanner, sandbox, history audit, or anonymizer. It never uses
network APIs, creates files, executes candidate content, or prints findings'
values. The allowlist and candidate must be chosen by a trusted reviewer.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
from typing import Iterable
import unicodedata

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_ALLOWLIST_BYTES = 128 * 1024
MAX_TOTAL_BYTES = 20 * 1024 * 1024
MAX_FILES = 1000
MAX_PATH_PARTS = 32
MAX_PATH_CHARS = 512

_TEXT_SUFFIXES = frozenset(
    {
        ".md", ".txt", ".py", ".json", ".jsonl", ".csv", ".toml",
        ".yaml", ".yml", ".sql", ".ts", ".js", ".mjs", ".cjs",
        ".sh", ".ps1", ".html", ".css", ".ini", ".cfg",
    }
)
_TEXT_NAMES = frozenset({"LICENSE", "NOTICE", "Makefile", "CODEOWNERS",
                         ".gitignore", ".gitattributes", ".editorconfig",
                         ".env.example"})
_BLOCKED_PARTS = frozenset({"logs", "node_modules", ".git", "__pycache__",
                            ".pytest_cache", ".venv", "venv", ".mypy_cache"})
_WINDOWS_RESERVED = frozenset({"con", "prn", "aux", "nul"}) | frozenset(
    f"{kind}{n}" for kind in ("com", "lpt") for n in range(1, 10)
)
_RESERVED_EMAIL_DOMAINS = frozenset({"example.com", "example.net", "example.org"})
_SECRET_INDICATORS = (
    ("possible_private_key", re.compile(r"-{5}BEGIN(?: [A-Z0-9]+){0,3} PRIVATE KEY-{5}")),
    (
        "possible_provider_token",
        re.compile(
            r"(?<![A-Za-z0-9])(?:gh[pousr]_|github_pat_|cf(?:ut|at|st|oat|k)_|sk-(?:proj-)?)"
            r"[A-Za-z0-9_-]{24,}"
        ),
    ),
    (
        "possible_literal_credential",
        re.compile(
            r"""(?im)^[ \t]*(?:["']?)(?:api[_-]?key|api[_-]?token|access[_-]?token|"""
            r"""client[_-]?secret|password)(?:["']?)[ \t]*[:=][ \t]*["']?"""
            r"""(?![<\$\{])([A-Za-z0-9_+/=-]{20,})(?:["']|\s|$)"""
        ),
    ),
    ("possible_bearer_token", re.compile(r"(?i)\bbearer[ \t]+[A-Za-z0-9._~+/-]{24,}")),
    ("synthetic_sensitive_canary", re.compile("DOT_RELEASE_" + "CANARY_[A-Z0-9]{8,}")),
    ("possible_local_path", re.compile(r"(?i)\b[A-Z]:[\\/]Users[\\/][^\s\\/]+")),
)
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")


class ReleaseCheckError(ValueError):
    """The error message is a safe fixed category, not private file data."""


def _validate_relpath(value: str) -> str:
    path = PurePosixPath(value)
    if (
        not value or value != path.as_posix() or path.is_absolute()
        or len(path.parts) > MAX_PATH_PARTS or len(value) > MAX_PATH_CHARS
        or any(part in {"", ".", ".."} for part in path.parts)
        or any(char in value for char in "\\:*?<>|\"")
        or any(unicodedata.category(char).startswith("C") for char in value)
        or any(part.casefold() in _BLOCKED_PARTS for part in path.parts)
        or any(part.endswith((" ", ".")) for part in path.parts)
        or any(part.split(".")[0].casefold() in _WINDOWS_RESERVED for part in path.parts)
    ):
        raise ReleaseCheckError("invalid_allowlist_path")
    # Keep UTF-8 text candidates simple and predictable. No generic .env files,
    # databases, key stores, archives, executable binaries, or arbitrary media.
    if path.name.casefold().startswith(".env") and path.name != ".env.example":
        raise ReleaseCheckError("unsupported_file_type")
    if path.name not in _TEXT_NAMES and path.suffix.casefold() not in _TEXT_SUFFIXES:
        raise ReleaseCheckError("unsupported_file_type")
    return value


def validate_allowlist(lines: Iterable[str]) -> tuple[str, ...]:
    paths: set[str] = set()
    normalized: set[str] = set()
    prefixes: dict[str, str] = {}
    for line in lines:
        item = line.strip()
        if not item or item.startswith("#"):
            continue
        path = _validate_relpath(item)
        canonical = unicodedata.normalize("NFC", path).casefold()
        if canonical in normalized:
            raise ReleaseCheckError("duplicate_allowlist_path")
        for prefix in [path, *(str(x) for x in PurePosixPath(path).parents if str(x) != ".")]:
            prefix_key = unicodedata.normalize("NFC", prefix).casefold()
            prior = prefixes.setdefault(prefix_key, prefix)
            if prior != prefix:
                raise ReleaseCheckError("non_portable_path_collision")
        paths.add(path)
        normalized.add(canonical)
        if len(paths) > MAX_FILES:
            raise ReleaseCheckError("too_many_allowlist_files")
    if not paths:
        raise ReleaseCheckError("empty_allowlist")
    # A name may not simultaneously designate both a file and directory.
    if any(str(parent) in paths for p in paths for parent in PurePosixPath(p).parents
           if str(parent) != "."):
        raise ReleaseCheckError("file_directory_conflict")
    return tuple(sorted(paths))


def load_allowlist(path: Path) -> tuple[str, ...]:
    try:
        # The list itself may be outside the candidate, but it must be a
        # deliberately chosen normal, small text file.
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode):
            raise ReleaseCheckError("invalid_allowlist_file")
        with path.open("rb") as stream:
            raw = stream.read(MAX_ALLOWLIST_BYTES + 1)
        if len(raw) > MAX_ALLOWLIST_BYTES:
            raise ReleaseCheckError("allowlist_too_large")
        return validate_allowlist(raw.decode("utf-8").splitlines())
    except (OSError, UnicodeError) as exc:
        raise ReleaseCheckError("unreadable_allowlist") from exc


def _scan_text(body: str) -> set[str]:
    reasons = {name for name, pattern in _SECRET_INDICATORS if pattern.search(body)}
    if any(
        domain.casefold() not in _RESERVED_EMAIL_DOMAINS
        and not domain.casefold().endswith((".example", ".invalid", ".test"))
        for domain in _EMAIL.findall(body)
    ):
        reasons.add("possible_personal_email")
    if any(ord(char) < 32 and char not in "\r\n\t" for char in body):
        reasons.add("non_text_control_characters")
    return reasons


def check_release(root: Path, paths: Iterable[str]) -> dict:
    """Compare exact staged contents, without opening undeclared files.

    Caller must provide a stable candidate directory under their control.
    This is not designed for races against a concurrent writer.
    """
    allowed = set(validate_allowlist(paths))
    allowed_dirs = {
        str(parent)
        for file in allowed
        for parent in PurePosixPath(file).parents
        if str(parent) != "."
    }
    found: set[str] = set()
    errors: Counter[str] = Counter()
    manifest: list[dict] = []
    total_bytes = 0

    try:
        if not stat.S_ISDIR(root.lstat().st_mode):
            raise ReleaseCheckError("invalid_candidate_root")
    except OSError as exc:
        raise ReleaseCheckError("invalid_candidate_root") from exc

    def visit(directory: Path) -> None:
        nonlocal total_bytes
        try:
            children = sorted(directory.iterdir(), key=lambda p: p.name)
        except OSError:
            errors["unreadable_candidate"] += 1
            return
        for child in children:
            path = child.relative_to(root).as_posix()
            try:
                info = child.lstat()
            except OSError:
                errors["unreadable_candidate_entry"] += 1
                continue
            if stat.S_ISLNK(info.st_mode):
                errors["symlink_not_allowed"] += 1
                continue
            if stat.S_ISDIR(info.st_mode):
                if path in allowed_dirs:
                    visit(child)
                else:
                    # No recursive inspection of, or disclosure from, an
                    # undeclared directory (including Git metadata).
                    errors["unexpected_directory"] += 1
                continue
            if path not in allowed:
                errors["unexpected_path"] += 1
                continue
            found.add(path)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                errors["non_regular_or_linked_file"] += 1
                continue
            if info.st_size > MAX_FILE_BYTES:
                errors["file_too_large"] += 1
                continue
            if total_bytes + info.st_size > MAX_TOTAL_BYTES:
                errors["candidate_too_large"] += 1
                continue
            try:
                with child.open("rb") as stream:
                    raw = stream.read(MAX_FILE_BYTES + 1)
                if len(raw) > MAX_FILE_BYTES:
                    errors["file_too_large"] += 1
                    continue
                total_bytes += len(raw)
                if total_bytes > MAX_TOTAL_BYTES:
                    errors["candidate_too_large"] += 1
                    continue
                body = raw.decode("utf-8")
            except (OSError, UnicodeError):
                errors["unreadable_or_binary_file"] += 1
                continue
            reasons = _scan_text(body) | _scan_text(path)
            if reasons:
                errors.update(reasons)
                continue
            manifest.append({
                "path": path,
                "bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
            })

    visit(root)
    if missing := len(allowed - found):
        errors["missing_allowlist_file"] += missing
    if errors:
        # Never output unexpected names, suspicious values, or partial hashes.
        return {"ok": False, "errors": dict(sorted(errors.items()))}
    return {
        "ok": True,
        "files": sorted(manifest, key=lambda x: x["path"]),
        "total_bytes": total_bytes,
        "scope": "exact public text tree and selected hygiene indicators only",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="staged candidate directory")
    parser.add_argument("--allowlist", type=Path, required=True, help="reviewed text file list")
    args = parser.parse_args()
    try:
        report = check_release(args.root, load_allowlist(args.allowlist))
    except ReleaseCheckError as exc:
        report = {"ok": False, "errors": {str(exc): 1}}
    print(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
