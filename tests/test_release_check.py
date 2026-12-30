"""Synthetic publication-candidate regression tests."""

import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from dotkit.release_check import (
    ReleaseCheckError,
    check_release,
    load_allowlist,
    validate_allowlist,
)


class ReleaseCheckTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.root = base / "candidate"
        self.root.mkdir()
        self.list_path = base / "allowlist.txt"

    def write(self, name, content="fabricated example\n"):
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            target.write_bytes(content)
        else:
            target.write_text(content, encoding="utf-8")
        return target

    def test_exact_candidate_produces_deterministic_manifest(self):
        self.write("README.md", "Example contact: editor@example.com\n")
        raw = b"def example(): return 'sample'\n"
        self.write("dotkit/demo.py", raw)
        self.list_path.write_text("# reviewed\ndotkit/demo.py\nREADME.md\n",
                                  encoding="utf-8")
        paths = load_allowlist(self.list_path)
        first = check_release(self.root, paths)
        second = check_release(self.root, reversed(paths))
        self.assertTrue(first["ok"], first)
        self.assertEqual(first, second)
        self.assertEqual(first["files"][1]["sha256"], hashlib.sha256(raw).hexdigest())

    def test_undeclared_file_is_not_read_or_printed(self):
        self.write("README.md")
        name = "synthetic-private-dump.txt"
        value = "synthetic-literal-value"
        self.write(name, value)
        result = check_release(self.root, ["README.md"])
        self.assertEqual(result["errors"], {"unexpected_path": 1})
        self.assertNotIn(name, json.dumps(result))
        self.assertNotIn(value, json.dumps(result))

    def test_undeclared_directory_is_not_recursed(self):
        self.write("README.md")
        self.write("unexpected/data.txt")
        result = check_release(self.root, ["README.md"])
        self.assertEqual(result["errors"], {"unexpected_directory": 1})

    def test_missing_expected_file(self):
        result = check_release(self.root, ["README.md"])
        self.assertEqual(result["errors"], {"missing_allowlist_file": 1})

    def test_non_text_files_fail_even_with_text_extension(self):
        for value in (b"\x00\x01", b"\xff", b"embedded\0control"):
            with self.subTest(value=value):
                self.write("README.md", value)
                result = check_release(self.root, ["README.md"])
                self.assertFalse(result["ok"])

    def test_synthetic_canary_and_provider_token_never_echoed(self):
        marker = "DOT_RELEASE_" + "CANARY_" + "EXAMPLEONLY"
        fake_token = "gh" + "p_" + "x" * 36
        for value, category in ((marker, "synthetic_sensitive_canary"),
                                (fake_token, "possible_provider_token")):
            with self.subTest(category=category):
                self.write("README.md", value)
                report = check_release(self.root, ["README.md"])
                self.assertEqual(report["errors"], {category: 1})
                self.assertNotIn(value, json.dumps(report))
                self.assertNotIn("files", report)

    def test_non_example_email_is_flagged(self):
        # Fabricated indicator: never used to email anyone.
        value = "nobody" + "@" + "unlisted-demo" + ".com"
        self.write("README.md", value)
        report = check_release(self.root, ["README.md"])
        self.assertEqual(report["errors"], {"possible_personal_email": 1})
        self.assertNotIn(value, json.dumps(report))

    def test_allowlist_rejects_unsafe_paths_unknown_types_and_duplicates(self):
        for value in ("../README.md", "/README.md", "a/../README.md", "a//README.md",
                      "a\\README.md", "C:/README.md", ".git/config.md",
                      "sample.sqlite", "archive.zip", ".env", ".ENV.md", "dump.log", "dir/CON.md",
                      "a/" * 32 + "b.md"):
            with self.subTest(value=value):
                with self.assertRaises(ReleaseCheckError):
                    validate_allowlist([value])
        for pair in (["README.md", "README.md"], ["Readme.md", "README.md"],
                     ["a.md", "a.md/nested.txt"], ["A.md", "a.md/nested.txt"],
                     ["Dir/a.txt", "dir/b.txt"]):
            with self.subTest(pair=pair):
                with self.assertRaises(ReleaseCheckError):
                    validate_allowlist(pair)

    def test_suspicious_allowlisted_filename_is_not_published(self):
        name = "nobody" + "@" + "unlisted-demo" + ".com.txt"
        self.write(name)
        report = check_release(self.root, [name])
        self.assertEqual(report["errors"], {"possible_personal_email": 1})
        self.assertNotIn(name, json.dumps(report))

    def test_symlink_is_not_followed(self):
        source = Path(self.temp.name) / "external.txt"
        source.write_text("outside sample", encoding="utf-8")
        target = self.root / "README.md"
        try:
            target.symlink_to(source)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        report = check_release(self.root, ["README.md"])
        self.assertFalse(report["ok"])
        self.assertIn("symlink_not_allowed", report["errors"])

    def test_hardlink_rejected(self):
        source = Path(self.temp.name) / "external.txt"
        source.write_text("outside sample", encoding="utf-8")
        try:
            os.link(source, self.root / "README.md")
        except (OSError, NotImplementedError):
            self.skipTest("hardlinks unavailable")
        report = check_release(self.root, ["README.md"])
        self.assertEqual(report["errors"], {"non_regular_or_linked_file": 1})

    def test_allowlist_empty_is_rejected(self):
        with self.assertRaises(ReleaseCheckError):
            validate_allowlist(["# comment", ""])

    def test_large_candidate_file_is_rejected(self):
        from dotkit.release_check import MAX_FILE_BYTES
        self.write("README.md", b"x" * (MAX_FILE_BYTES + 1))
        report = check_release(self.root, ["README.md"])
        self.assertEqual(report["errors"], {"file_too_large": 1})


if __name__ == "__main__":
    unittest.main()
