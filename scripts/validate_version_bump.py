#!/usr/bin/env python3
"""Require release changes to advance the version; allow bounded doc updates."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = Path(".codex-plugin/plugin.json")
SEMVER_RE = re.compile(
    r"^(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})$"
)
BASE_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/@+\-]{0,255}$")
DOCUMENTATION_ROOTS = frozenset({
    "README.md", "README.ko.md", "README.ja.md", "README.zh-CN.md", "README.ru.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md", "PRIVACY.md", "SECURITY.md", "SUBMISSION.md", "SUPPORT.md",
    "TERMS.md", "THIRD_PARTY_NOTICES.md", "THREAT_MODEL.md", "TRADEMARKS.md",
})
# These repository-only checks are not plugin execution components. A change
# to them is exempt only when accompanied by a regular documentation edit.
DOCUMENTATION_CHECKS = frozenset({
    "scripts/validate_version_bump.py", "tests/test_version_bump.py",
})


# Only this audited, unpublished candidate is renumbered. Published tags are unchanged.
LEGACY_BASELINES = {
    "fd98e8564c03ef2fe7fcaeb8394abd59018607c0": ("0.9.0", "0.8.2"),
}


class VersionPolicyError(ValueError):
    """Raised when a tracked change has no corresponding release version."""


def _run_git(repo: Path, arguments: list[str]) -> bytes:
    process = subprocess.run(
        ["git", *arguments],
        cwd=repo,
        check=False,
        capture_output=True,
    )
    if process.returncode:
        detail = process.stderr.decode("utf-8", errors="replace").strip()
        raise VersionPolicyError(f"Git command failed: {detail or arguments[0]}")
    return process.stdout


def _version(value: Any, label: str) -> tuple[int, int, int]:
    if not isinstance(value, str):
        raise VersionPolicyError(f"{label} version is not a string.")
    match = SEMVER_RE.fullmatch(value)
    if match is None:
        raise VersionPolicyError(f"{label} version is not stable semantic major.minor.patch.")
    return tuple(int(part) for part in match.groups())


def _manifest_version(content: bytes, label: str) -> tuple[str, tuple[int, int, int]]:
    try:
        value = json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise VersionPolicyError(f"{label} manifest is invalid JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise VersionPolicyError(f"{label} manifest is not an object.")
    raw = value.get("version")
    parsed = _version(raw, label)
    return raw, parsed


def _documentation_path(path: str) -> bool:
    return path in DOCUMENTATION_ROOTS or (
        path.startswith("docs/") and path.endswith(".md")
        and ".." not in Path(path).parts
    )


def _documentation_only(repo: Path, base_ref: str, changed: list[str]) -> bool:
    """Exclude runtime, manifests, skills, deletions, links and mode changes."""
    if not any(_documentation_path(path) for path in changed):
        return False
    if any(not (_documentation_path(path) or path in DOCUMENTATION_CHECKS)
           for path in changed):
        return False
    fields = _run_git(repo, [
        "diff", "--name-status", "--no-renames", "-z", base_ref, "HEAD", "--",
    ]).split(b"\0")
    if fields[-1:] == [b""]:
        fields.pop()
    if len(fields) % 2 or any(fields[i] not in {b"A", b"M"}
                              for i in range(0, len(fields), 2)):
        return False
    for ref in (base_ref, "HEAD"):
        entries = _run_git(repo, ["ls-tree", "-z", ref, "--", *changed]).split(b"\0")
        if any(entry and not entry.startswith(b"100644 blob ") for entry in entries):
            return False
    return True


def validate_version_bump(repo: Path, base_ref: str) -> dict[str, Any]:
    if not BASE_REF_RE.fullmatch(base_ref):
        raise VersionPolicyError("Base ref contains unsupported characters.")
    repo = repo.resolve(strict=True)
    changed_raw = _run_git(
        repo,
        ["diff", "--name-only", "-z", base_ref, "HEAD", "--"],
    )
    changed = [item.decode("utf-8", errors="replace") for item in changed_raw.split(b"\0") if item]
    current_raw, current = _manifest_version((repo / MANIFEST).read_bytes(), "Current")
    base_content = _run_git(repo, ["show", f"{base_ref}:{MANIFEST.as_posix()}"])
    base_raw, base = _manifest_version(base_content, "Baseline")
    if not changed:
        return {
            "status": "unchanged",
            "baseRef": base_ref,
            "baseVersion": base_raw,
            "currentVersion": current_raw,
            "changedFiles": 0,
        }
    base_commit = _run_git(repo, ["rev-parse", "--verify", f"{base_ref}^{{commit}}"]).decode("ascii").strip()
    legacy = LEGACY_BASELINES.get(base_commit)
    canonical_base_raw = legacy[1] if legacy and legacy[0] == base_raw else base_raw
    canonical_base = _version(canonical_base_raw, "Canonical baseline")
    if current == canonical_base and _documentation_only(repo, base_ref, changed):
        return {
            "status": "documentation-only", "baseRef": base_ref,
            "baseVersion": base_raw, "currentVersion": current_raw,
            "changedFiles": len(changed), "versionUnchanged": True,
        }
    if current <= canonical_base:
        preview = ", ".join(changed[:8])
        raise VersionPolicyError(
            f"Tracked changes require a version greater than {canonical_base_raw}; found {current_raw}. "
            f"Changed files: {preview}"
        )
    try:
        changelog = (repo / "CHANGELOG.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise VersionPolicyError(f"Current changelog is unreadable: {exc}") from exc
    headings = re.findall(r"^## (\d+\.\d+\.\d+) - \d{4}-\d{2}-\d{2}$", changelog, re.MULTILINE)
    if not headings or headings[0] != current_raw:
        raise VersionPolicyError("The current version must be the first dated changelog entry.")
    return {
        "status": "version-advanced",
        "canonicalBaseVersion": canonical_base_raw,
        "legacyCandidateRenumbered": canonical_base_raw != base_raw,
        "baseRef": base_ref,
        "baseVersion": base_raw,
        "currentVersion": current_raw,
        "changedFiles": len(changed),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-ref", required=True)
    arguments = parser.parse_args(argv)
    try:
        result = validate_version_bump(ROOT, arguments.base_ref)
    except (OSError, UnicodeDecodeError, VersionPolicyError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
