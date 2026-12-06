from __future__ import annotations

import hashlib
import json
import shutil
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from packaging_release_engineering.release import (
    ReleaseGateError,
    build_source_archive,
    load_project_metadata,
    run_release_gate,
    validate_release_metadata,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class ReleaseEngineeringTests(unittest.TestCase):
    def test_load_project_metadata(self) -> None:
        metadata = load_project_metadata(PROJECT_ROOT)
        self.assertEqual(metadata.name, "packaging-release-engineering")
        self.assertEqual(metadata.version, "0.1.0")
        self.assertEqual(metadata.package, "packaging_release_engineering")

    def test_validate_release_metadata(self) -> None:
        metadata = validate_release_metadata(PROJECT_ROOT)
        self.assertEqual(metadata.archive_name, "packaging-release-engineering-0.1.0.tar.gz")

    def test_detects_version_mismatch(self) -> None:
        with tempfile.TemporaryDirectory(prefix="release-mismatch-") as tmp:
            copied = Path(tmp) / "project"
            shutil.copytree(PROJECT_ROOT, copied, ignore=shutil.ignore_patterns("__pycache__", "dist"))
            init_file = copied / "src" / "packaging_release_engineering" / "__init__.py"
            init_file.write_text('__version__ = "9.9.9"\n', encoding="utf-8")
            with self.assertRaisesRegex(ReleaseGateError, "Version mismatch"):
                validate_release_metadata(copied)

    def test_build_source_archive_excludes_generated_files(self) -> None:
        with tempfile.TemporaryDirectory(prefix="release-archive-") as tmp:
            dist = Path(tmp) / "dist"
            archive_path = build_source_archive(PROJECT_ROOT, dist_dir=dist)
            with tarfile.open(archive_path, "r:gz") as archive:
                names = archive.getnames()
            self.assertTrue(any(name.endswith("pyproject.toml") for name in names))
            self.assertFalse(any("__pycache__" in name for name in names))
            self.assertFalse(any(name.endswith(".pyc") for name in names))
            self.assertFalse(any("/dist/" in name for name in names))

    def test_archive_bytes_repeat_when_wall_clock_changes(self) -> None:
        with tempfile.TemporaryDirectory(prefix="release-rebuild-") as tmp:
            dist = Path(tmp)
            with patch("gzip.time.time", return_value=123):
                first = build_source_archive(PROJECT_ROOT, dist / "first").read_bytes()
            with patch("gzip.time.time", return_value=456):
                second = build_source_archive(PROJECT_ROOT, dist / "second").read_bytes()
            self.assertEqual(first[4:8], b"\x00" * 4)
            self.assertEqual(hashlib.sha256(first).digest(), hashlib.sha256(second).digest())
            self.assertEqual(first, second)

    def test_changelog_requires_the_exact_version_heading(self) -> None:
        with tempfile.TemporaryDirectory(prefix="release-heading-") as tmp:
            copied = Path(tmp) / "project"
            shutil.copytree(PROJECT_ROOT, copied, ignore=shutil.ignore_patterns("__pycache__", "dist"))
            changelog = copied / "CHANGELOG.md"
            for misleading in ("## v0.1.01 - newer", "## v0.1.0rc1", "當前版本提及 ## v0.1.0"):
                with self.subTest(heading=misleading):
                    changelog.write_text(misleading + "\n", encoding="utf-8")
                    with self.assertRaisesRegex(ReleaseGateError, "Missing changelog entry"):
                        validate_release_metadata(copied)
            changelog.write_text("## v0.1.0 - 2026-05-13\n", encoding="utf-8")
            self.assertEqual(validate_release_metadata(copied).version, "0.1.0")

    def test_configured_changelog_is_archived_exactly_once(self) -> None:
        for relative in ("docs/ReleaseNotes.md", "src/packaging_release_engineering/ReleaseNotes.md"):
            with self.subTest(changelog=relative), tempfile.TemporaryDirectory() as tmp:
                copy = Path(tmp) / "project"
                shutil.copytree(PROJECT_ROOT, copy, ignore=shutil.ignore_patterns("__pycache__", "dist"))
                config = copy / "pyproject.toml"
                config.write_text(config.read_text(encoding="utf-8").replace(
                    'changelog = "CHANGELOG.md"', f'changelog = "{relative}"'
                ), encoding="utf-8")
                notes = copy / relative
                notes.parent.mkdir(parents=True, exist_ok=True)
                payload = b"## v0.1.0 - 2026-05-13\nActual release notes.\n"
                notes.write_bytes(payload)
                (copy / "CHANGELOG.md").unlink()
                archive_path, manifest_path = run_release_gate(copy, dist_dir=Path(tmp) / "out")
                member = f"packaging-release-engineering-0.1.0/{relative}"
                with tarfile.open(archive_path, "r:gz") as archive:
                    self.assertEqual(archive.getnames().count(member), 1)
                    with archive.extractfile(member) as f:
                        self.assertEqual(f.read(), payload)
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                self.assertEqual(manifest["files"].count(relative), 1)
                self.assertNotIn("CHANGELOG.md", manifest["files"])

    def test_run_release_gate_writes_manifest(self) -> None:
        with tempfile.TemporaryDirectory(prefix="release-manifest-") as tmp:
            archive_path, manifest_path = run_release_gate(PROJECT_ROOT, dist_dir=Path(tmp))
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["artifact"], archive_path.name)
            self.assertEqual(len(manifest["sha256"]), 64)
            self.assertIn("metadata", manifest["gates"])
            self.assertIn("src/packaging_release_engineering/release.py", manifest["files"])


if __name__ == "__main__":
    unittest.main()
