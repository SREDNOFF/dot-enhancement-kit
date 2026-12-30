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
import io
import math
from pathlib import Path, PurePosixPath
import re
import stat
from typing import Iterable
import unicodedata
import xml.etree.ElementTree as ET

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_ALLOWLIST_BYTES = 128 * 1024
MAX_TOTAL_BYTES = 20 * 1024 * 1024
MAX_FILES = 1000
MAX_PATH_PARTS = 32
MAX_PATH_CHARS = 512
MAX_SVG_BYTES = 256 * 1024
MAX_SVG_NODES = 2000
MAX_SVG_DEPTH = 32
_SVG_PATHS = frozenset({
    "docs/assets/hero.svg", "docs/assets/architecture.svg", "docs/assets/demo.svg",
})
_SVG_NS = "http://www.w3.org/2000/svg"
_SVG_TAG = "{" + _SVG_NS + "}"
_SVG_DEFINITIONS = frozenset({"linearGradient", "radialGradient"})
_SVG_ELEMENTS = _SVG_DEFINITIONS | frozenset({
    "svg", "g", "rect", "circle", "ellipse", "line", "polyline", "polygon",
    "path", "text", "tspan", "title", "desc", "defs", "stop",
})
_SVG_NUMERIC = frozenset({
    "x", "y", "x1", "x2", "y1", "y2", "cx", "cy", "fx", "fy", "r", "rx", "ry",
    "width", "height",
    "font-size", "letter-spacing", "dx", "dy", "stroke-width", "stroke-miterlimit",
    "offset", "opacity", "fill-opacity", "stroke-opacity", "stop-opacity",
})
_SVG_ENUMS = {
    "role": {"img", "group", "presentation"},
    "stroke-linecap": {"round", "butt", "square"},
    "stroke-linejoin": {"round", "miter", "bevel"},
    "fill-rule": {"nonzero", "evenodd"},
    "clip-rule": {"nonzero", "evenodd"},
    "text-anchor": {"start", "middle", "end"},
    "dominant-baseline": {"auto", "alphabetic", "middle", "central", "hanging", "text-before-edge", "text-after-edge"},
    "font-style": {"normal", "italic", "oblique"},
    "gradientUnits": {"userSpaceOnUse", "objectBoundingBox"},
}
_SVG_PAINT_TARGETS = _SVG_DEFINITIONS
_SVG_REFERENCE_TYPES = {
    "fill": _SVG_PAINT_TARGETS, "stroke": _SVG_PAINT_TARGETS,
}
_SVG_ATTRS = (_SVG_NUMERIC | frozenset(_SVG_ENUMS) | frozenset(_SVG_REFERENCE_TYPES) |
              frozenset({"id", "viewBox", "preserveAspectRatio", "d", "points", "stroke-dasharray",
                         "font-family", "font-weight", "transform", "gradientTransform",
                         "stop-color", "aria-label",
                         "aria-labelledby", "aria-describedby"}))
_SVG_ID = re.compile(r"[A-Za-z_][A-Za-z0-9_-]{0,80}\Z")
_SVG_REF = re.compile(r"url\(#([A-Za-z_][A-Za-z0-9_-]{0,80})\)\Z")
_SVG_NUMBER = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
_SVG_LENGTH = re.compile(_SVG_NUMBER + r"(?:px|%)?\Z")
_SVG_TRANSFORM = re.compile(
    r"(?:(?:translate|scale|rotate|matrix|skewX|skewY)\(\s*" + _SVG_NUMBER +
    r"(?:[\s,]+" + _SVG_NUMBER + r")*\s*\)\s*)+\Z"
)
_SVG_URI = re.compile(r"(?i)(?:https?|ftp|file|data|javascript|vbscript|blob):|(?:^|[\s(])//")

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
    if (
        value not in _SVG_PATHS and path.name not in _TEXT_NAMES
        and path.suffix.casefold() not in _TEXT_SUFFIXES
    ):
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


def _svg_number(value: str) -> float | None:
    if not _SVG_LENGTH.fullmatch(value):
        return None
    numeric = value[:-2] if value.endswith("px") else value.removesuffix("%")
    try:
        result = float(numeric)
    except ValueError:
        return None
    return result if math.isfinite(result) and abs(result) <= 100000 else None


def _svg_numbers(value: str) -> list[float] | None:
    parts = re.split(r"[\s,]+", value.strip())
    result: list[float] = []
    for part in parts:
        if not re.fullmatch(_SVG_NUMBER, part):
            return None
        parsed = _svg_number(part)
        if parsed is None:
            return None
        result.append(parsed)
    return result


def _svg_color(value: str) -> bool:
    # Only ordinary literal paints. No CSS functions, variables or resource URIs.
    return bool(re.fullmatch(r"#(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{4}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})|[A-Za-z]{1,24}", value))


def _scan_svg(body: str) -> set[str]:
    """Accept an intentionally small static SVG subset, never render/execute it."""
    if len(body.encode("utf-8")) > MAX_SVG_BYTES:
        return {"svg_too_large"}
    # The art files deliberately do not need any entity references, processing
    # instructions, DTD, or CDATA. Comments are inert and screened as text.
    if ("&" in body or "<?" in body or re.search(r"<!\s*(?:DOCTYPE|ENTITY|\[)", body, flags=re.I)):
        return {"unsafe_svg_xml"}
    errors: set[str] = set()
    ids: dict[str, str] = {}
    refs: list[tuple[str, str]] = []
    aria_refs: list[str] = []
    stack: list[str] = []
    count = 0

    try:
        iterator = ET.iterparse(io.StringIO(body), events=("start", "end", "start-ns"))
        for event, elem in iterator:
            if event == "start-ns":
                if elem != ("", _SVG_NS):
                    return {"unsafe_svg_namespace"}
                continue
            if event == "end":
                stack.pop()
                continue
            count += 1
            if count > MAX_SVG_NODES or len(stack) >= MAX_SVG_DEPTH:
                return {"svg_complexity_limit"}
            if not elem.tag.startswith(_SVG_TAG):
                return {"unsafe_svg_namespace"}
            tag = elem.tag[len(_SVG_TAG):]
            parent = stack[-1] if stack else None
            if tag not in _SVG_ELEMENTS:
                return {"unsafe_svg_element"}
            if (tag == "svg") != (parent is None):
                return {"unsafe_svg_structure"}
            if tag == "defs" and parent != "svg":
                return {"unsafe_svg_structure"}
            if tag in _SVG_DEFINITIONS and parent != "defs":
                return {"unsafe_svg_structure"}
            if tag == "stop" and parent not in {"linearGradient", "radialGradient"}:
                return {"unsafe_svg_structure"}
            if parent in {"linearGradient", "radialGradient"} and tag != "stop":
                return {"unsafe_svg_structure"}
            if parent == "defs" and tag not in _SVG_DEFINITIONS:
                return {"unsafe_svg_structure"}
            if tag == "tspan" and parent not in {"text", "tspan"}:
                return {"unsafe_svg_structure"}
            stack.append(tag)
            if tag == "svg":
                if "viewBox" not in elem.attrib or "width" not in elem.attrib or "height" not in elem.attrib:
                    return {"unsafe_svg_structure"}
                vb = _svg_numbers(elem.attrib["viewBox"])
                width = _svg_number(elem.attrib["width"])
                height = _svg_number(elem.attrib["height"])
                if (vb is None or len(vb) != 4 or not 0 < vb[2] <= 4096 or not 0 < vb[3] <= 4096
                        or width is None or height is None or not 0 < width <= 4096 or not 0 < height <= 4096
                        or elem.attrib["width"].endswith("%") or elem.attrib["height"].endswith("%")):
                    return {"unsafe_svg_dimensions"}

            for attr, value in elem.attrib.items():
                if attr not in _SVG_ATTRS or len(value) > 16000:
                    return {"unsafe_svg_attribute"}
                if _SVG_URI.search(value) or any(unicodedata.category(c).startswith("C") for c in value):
                    return {"unsafe_svg_reference"}
                if attr == "id":
                    if not _SVG_ID.fullmatch(value) or value in ids:
                        return {"unsafe_svg_identifier"}
                    ids[value] = tag
                    continue
                if attr in _SVG_REFERENCE_TYPES:
                    if match := _SVG_REF.fullmatch(value):
                        # No references within definitions, eliminating
                        # gradient inheritance and recursive dependencies.
                        if "defs" in stack:
                            return {"unsafe_svg_reference"}
                        refs.append((attr, match.group(1)))
                    elif _svg_color(value):
                        pass
                    else:
                        return {"unsafe_svg_reference"}
                    continue
                if re.search(r"(?i)url\s*\(", value):
                    return {"unsafe_svg_reference"}
                if attr in _SVG_NUMERIC:
                    if _svg_number(value) is None:
                        return {"unsafe_svg_attribute"}
                elif attr in _SVG_ENUMS:
                    if value not in _SVG_ENUMS[attr]:
                        return {"unsafe_svg_attribute"}
                elif attr == "stop-color":
                    if not _svg_color(value):
                        return {"unsafe_svg_attribute"}
                elif attr == "font-family":
                    if not re.fullmatch(r"[A-Za-z0-9 ,_'\"-]{1,160}", value):
                        return {"unsafe_svg_attribute"}
                elif attr == "font-weight":
                    if (value not in {"normal", "bold", "bolder", "lighter"}
                            and not (re.fullmatch(r"[0-9]{1,4}", value) and 1 <= int(value) <= 1000)):
                        return {"unsafe_svg_attribute"}
                elif attr in {"transform", "gradientTransform"}:
                    if not _SVG_TRANSFORM.fullmatch(value.strip()):
                        return {"unsafe_svg_attribute"}
                    numbers = re.findall(_SVG_NUMBER, value)
                    if any(_svg_number(v) is None for v in numbers):
                        return {"unsafe_svg_attribute"}
                elif attr == "d":
                    if not re.fullmatch(r"[MmLlHhVvCcSsQqTtAaZz0-9Ee.,+\-\s]+", value):
                        return {"unsafe_svg_attribute"}
                    if any(_svg_number(v) is None for v in re.findall(_SVG_NUMBER, value)):
                        return {"unsafe_svg_attribute"}
                elif attr in {"points", "viewBox", "stroke-dasharray"}:
                    if not (attr == "stroke-dasharray" and value == "none") and _svg_numbers(value) is None:
                        return {"unsafe_svg_attribute"}
                elif attr == "preserveAspectRatio":
                    if not re.fullmatch(r"(?:none|x(?:Min|Mid|Max)Y(?:Min|Mid|Max)(?: (?:meet|slice))?)", value):
                        return {"unsafe_svg_attribute"}
                elif attr in {"aria-labelledby", "aria-describedby"}:
                    parts = value.split()
                    if not parts or any(not _SVG_ID.fullmatch(p) for p in parts):
                        return {"unsafe_svg_identifier"}
                    aria_refs.extend(parts)
                elif attr == "aria-label":
                    if len(value) > 500:
                        return {"unsafe_svg_attribute"}
                else:
                    # Keep validate-on-allow fail closed if the subset grows.
                    return {"unsafe_svg_attribute"}
    except (ET.ParseError, ValueError, UnicodeError):
        return {"invalid_svg_xml"}
    if count == 0:
        return {"invalid_svg_xml"}
    root = iterator.root
    title = root.find(_SVG_TAG + "title")
    desc = root.find(_SVG_TAG + "desc")
    if (root.get("role") != "img" or title is None or desc is None
            or not (title.text or "").strip() or not (desc.text or "").strip()
            or len(title) or len(desc)
            or not title.get("id") or not desc.get("id")
            or set(root.get("aria-labelledby", "").split()) != {title.get("id"), desc.get("id")}):
        errors.add("svg_accessibility_missing")
    for attr, target in refs:
        if ids.get(target) not in _SVG_REFERENCE_TYPES[attr]:
            errors.add("unsafe_svg_reference")
    if any(target not in ids for target in aria_refs):
        errors.add("unsafe_svg_identifier")
    return errors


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
            if path in _SVG_PATHS:
                reasons |= _scan_svg(body)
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
        "scope": "exact public text tree, selected hygiene indicators and designated static SVG subset only",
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
