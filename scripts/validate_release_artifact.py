#!/usr/bin/env python3
"""Validate a release ZIP byte-for-byte against the selected source profile."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path, PurePosixPath
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
from validate_public_privacy import scan_bytes, scan_text, scan_zip
sys.path.insert(0, str(ROOT / "skills" / "manage-code-ontology" / "scripts"))
from privacy_guard import PrivacyError, ensure_public_safe
EXPECTED_NAME = "code-ontology-companion"
EXPECTED_VERSION = "1.0.2"
PREFIX = f"{EXPECTED_NAME}/"
RELEASE_DATE = "2026-12-15"
ARCHIVE_TIMESTAMP = tuple(int(part) for part in RELEASE_DATE.split("-")) + (0, 0, 0)
MAX_ARCHIVE_BYTES = 128 * 1024 * 1024
MAX_EXPANDED_BYTES = 256 * 1024 * 1024
MAX_ENTRY_BYTES = 64 * 1024 * 1024
MAX_ENTRIES = 512
WINDOWS_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
ROOT_FILES = {
    "full": {
        "CHANGELOG.md",
        "LICENSE",
        "NOTICE",
        "README.md",
        "README.ja.md",
        "README.ko.md",
        "README.ru.md",
        "README.zh-CN.md",
        "CONTRIBUTING.md",
        "PRIVACY.md",
        "TERMS.md",
        "SECURITY.md",
        "THREAT_MODEL.md",
        "SUPPORT.md",
        "THIRD_PARTY_NOTICES.md",
        "TRADEMARKS.md",
        "SBOM.spdx.json",
        "SUBMISSION.md",
        ".mcp.json",
        "scripts/validate_ontology_quality.py",
        "scripts/validate_visualization_quality.py",
    },
    "skills-only": {
        "LICENSE",
        "NOTICE",
        "THIRD_PARTY_NOTICES.md",
        "SBOM.spdx.json",
    },
}
INCLUDED_PREFIXES = {
    "full": {".codex-plugin/", "assets/", "evals/", "mcp/", "skills/"},
    "skills-only": {"assets/", "skills/"},
}
EXCLUDED_PARTS = {"__pycache__", ".DS_Store"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo"}
EXCLUDED_ASSETS = {"assets/logo-source.svg", "assets/logo-dark-source.svg"}
COMMON_REQUIRED = {
    ".codex-plugin/plugin.json",
    "LICENSE",
    "NOTICE",
    "THIRD_PARTY_NOTICES.md",
    "SBOM.spdx.json",
    "assets/composer-icon.png",
    "assets/logo-dark.png",
    "assets/logo.png",
    "skills/apply-code-ontology/SKILL.md",
    "skills/apply-code-ontology/agents/openai.yaml",
    "skills/apply-code-ontology/references/companion-handoffs.md",
    "skills/apply-code-ontology/scripts/apply_workflow.py",
    "skills/manage-code-ontology/SKILL.md",
    "skills/manage-code-ontology/references/local-mcp.md",
    "skills/manage-code-ontology/scripts/code_ontology_core.py",
    "skills/manage-code-ontology/scripts/companion.py",
    "skills/manage-code-ontology/scripts/local_llm.py",
    "skills/manage-code-ontology/scripts/code_reference.py",
    "skills/manage-code-ontology/scripts/large_project.py",
    "skills/manage-code-ontology/references/large-project.md",
    "skills/manage-code-ontology/references/ai-data-contract.md",
    "skills/manage-code-ontology/references/workspace-setup.md",
    "skills/manage-code-ontology/references/code-reference.md",
    "skills/manage-code-ontology/references/code-reference.schema.json",
}
FULL_REQUIRED = {
    ".mcp.json",
    "CHANGELOG.md",
    "README.md",
    "README.ja.md",
    "README.ko.md",
    "README.ru.md",
    "README.zh-CN.md",
    "PRIVACY.md",
    "TERMS.md",
    "SECURITY.md",
    "THREAT_MODEL.md",
    "SUPPORT.md",
    "SUBMISSION.md",
    "evals/java/Layout.java",
    "evals/cases.json",
    "evals/discovery-cases.json",
    "evals/ontology-quality-cases.json",
    "evals/visualization-quality-cases.json",
    "mcp/launcher.mjs",
    "mcp/server.py",
    "scripts/validate_ontology_quality.py",
    "scripts/validate_visualization_quality.py",
}
SKILLS_ONLY_ENTRIES = {
    ".codex-plugin/plugin.json",
    "LICENSE",
    "NOTICE",
    "SBOM.spdx.json",
    "THIRD_PARTY_NOTICES.md",
    "assets/composer-icon.png",
    "assets/logo-dark.png",
    "assets/logo.png",
    "skills/apply-code-ontology/SKILL.md",
    "skills/apply-code-ontology/agents/openai.yaml",
    "skills/apply-code-ontology/references/companion-handoffs.md",
    "skills/apply-code-ontology/scripts/apply_workflow.py",
    "skills/manage-code-ontology/SKILL.md",
    "skills/manage-code-ontology/agents/openai.yaml",
    "skills/manage-code-ontology/assets/workbench.css",
    "skills/manage-code-ontology/assets/workbench.html",
    "skills/manage-code-ontology/assets/workbench.js",
    "skills/manage-code-ontology/references/data-boundaries.md",
    "skills/manage-code-ontology/references/lineage-model.md",
    "skills/manage-code-ontology/references/local-llm.md",
    "skills/manage-code-ontology/references/local-mcp.md",
    "skills/manage-code-ontology/references/ontology-model.md",
    "skills/manage-code-ontology/references/provenance-schema.ttl",
    "skills/manage-code-ontology/references/schema.ttl",
    "skills/manage-code-ontology/scripts/code_ontology_core.py",
    "skills/manage-code-ontology/scripts/companion.py",
    "skills/manage-code-ontology/scripts/local_llm.py",
    "skills/manage-code-ontology/scripts/code_reference.py",
    "skills/manage-code-ontology/scripts/large_project.py",
    "skills/manage-code-ontology/references/large-project.md",
    "skills/manage-code-ontology/references/ai-data-contract.md",
    "skills/manage-code-ontology/references/workspace-setup.md",
    "skills/manage-code-ontology/references/code-reference.md",
    "skills/manage-code-ontology/references/code-reference.schema.json",
}
FULL_ENTRIES = SKILLS_ONLY_ENTRIES | {
    ".mcp.json",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "PRIVACY.md",
    "README.md",
    "README.ja.md",
    "README.ko.md",
    "README.ru.md",
    "README.zh-CN.md",
    "SECURITY.md",
    "SUBMISSION.md",
    "SUPPORT.md",
    "TERMS.md",
    "THREAT_MODEL.md",
    "TRADEMARKS.md",
    "evals/java/Layout.java",
    "evals/cases.json",
    "evals/discovery-cases.json",
    "evals/ontology-quality-cases.json",
    "evals/visualization-quality-cases.json",
    "mcp/launcher.mjs",
    "mcp/server.py",
    "scripts/validate_ontology_quality.py",
    "scripts/validate_visualization_quality.py",
}
CORE_WORKFLOW_REFERENCE = "skills/manage-code-ontology/references/model-era-workflow.md"
CORE_WORKFLOW_TRANSLATIONS = {f"docs/{locale}/MODEL_ERA_WORKFLOW.md" for locale in ("ko", "ja", "zh-CN", "ru")}
ROOT_FILES["full"].update(CORE_WORKFLOW_TRANSLATIONS | {"docs/TRANSLATION_COVERAGE.md"})
COMMON_REQUIRED.add(CORE_WORKFLOW_REFERENCE)
SKILLS_ONLY_ENTRIES.add(CORE_WORKFLOW_REFERENCE)
FULL_ENTRIES.update(CORE_WORKFLOW_TRANSLATIONS | {"docs/TRANSLATION_COVERAGE.md", CORE_WORKFLOW_REFERENCE})
FULL_REQUIRED.update(CORE_WORKFLOW_TRANSLATIONS | {"docs/TRANSLATION_COVERAGE.md"})

PRIVACY_GUARD_MODULE = "skills/manage-code-ontology/scripts/privacy_guard.py"
PRIVACY_OPERATIONS_REFERENCE = "skills/manage-code-ontology/references/privacy-operations.md"
PRIVACY_OPERATIONS_TRANSLATIONS = {f"docs/{locale}/PRIVACY_OPERATIONS.md" for locale in ("ko", "ja", "zh-CN", "ru")}
COMMON_REQUIRED.update({PRIVACY_GUARD_MODULE, PRIVACY_OPERATIONS_REFERENCE})
SKILLS_ONLY_ENTRIES.update({PRIVACY_GUARD_MODULE, PRIVACY_OPERATIONS_REFERENCE})
FULL_ENTRIES.update(PRIVACY_OPERATIONS_TRANSLATIONS | {PRIVACY_GUARD_MODULE, PRIVACY_OPERATIONS_REFERENCE})
ROOT_FILES["full"].update(PRIVACY_OPERATIONS_TRANSLATIONS)
FULL_REQUIRED.update(PRIVACY_OPERATIONS_TRANSLATIONS)

PUBLICATION_PRIVACY_SCRIPTS = {"scripts/check_publication_privacy.py", "scripts/validate_public_privacy.py"}
ROOT_FILES["full"].update(PUBLICATION_PRIVACY_SCRIPTS)
FULL_ENTRIES.update(PUBLICATION_PRIVACY_SCRIPTS)
FULL_REQUIRED.update(PUBLICATION_PRIVACY_SCRIPTS)

FIVE_LANGUAGE_REFERENCE_TRANSLATIONS = {
    f"docs/{locale}/references/{name}-model.md"
    for locale in ("ko", "ja", "zh-CN", "ru") for name in ("lineage", "ontology")
}
ROOT_FILES["full"].update(FIVE_LANGUAGE_REFERENCE_TRANSLATIONS)
FULL_ENTRIES.update(FIVE_LANGUAGE_REFERENCE_TRANSLATIONS)
FULL_REQUIRED.update(FIVE_LANGUAGE_REFERENCE_TRANSLATIONS)

V090_COMMON = {
    "skills/manage-code-ontology/scripts/parse_cache.py",
    "skills/manage-code-ontology/references/validation-shapes.ttl",
    "skills/manage-code-ontology/references/v090-workflow.md",
}
from validate_documentation import expected_document_paths
V090_FULL = set(expected_document_paths()) | {
    "requirements-validation.txt", "scripts/validate_rdf_contract.py",
    *(f"docs/{locale}/references/v090-workflow.md" for locale in ("ko", "ja", "zh-CN", "ru")),
}
V090_LOCALIZED_GUIDES = {f"docs/{locale}/references/v090-workflow.md" for locale in ("ko", "ja", "zh-CN", "ru")}
ROOT_FILES["skills-only"].update(V090_LOCALIZED_GUIDES)
SKILLS_ONLY_ENTRIES.update(V090_LOCALIZED_GUIDES)
COMMON_REQUIRED.update(V090_LOCALIZED_GUIDES)
COMMON_REQUIRED.update(V090_COMMON)
SKILLS_ONLY_ENTRIES.update(V090_COMMON)
FULL_ENTRIES.update(V090_COMMON | V090_FULL)
ROOT_FILES["full"].update(V090_FULL)
FULL_REQUIRED.update(V090_FULL)

PIPELINE_COMMON = {
    *(f"skills/manage-code-ontology/scripts/{name}.py" for name in (
        'java_decisions','pipeline_graph','pipeline_reference',
        'source_lexical','inventory_policy','pipeline_ui','pipeline_build_schema','pipeline_java_scopes',
        'pipeline_sql_xml','pipeline_web_xml','pipeline_sql_columns','pipeline_sql_predicates',
        'pipeline_config_xml','pipeline_java_routes','pipeline_source_links')),
    *(f"skills/manage-code-ontology/references/{name}.md" for name in ('sql-mybatis','web-xml','enterprise-source-knowledge')),
    *(f"skills/manage-code-ontology/scripts/business_{name}.py" for name in ("semantics", "store", "query", "export")),
    "skills/manage-code-ontology/references/business-semantics.schema.json",
    "skills/manage-code-ontology/references/business-semantics.md",
    "skills/manage-code-ontology/references/source-relations.md",
    "skills/manage-code-ontology/references/source-relations.schema.json",
    "skills/manage-code-ontology/references/local-source-analysis-access.schema.json",
    *(f"skills/manage-code-ontology/scripts/pipeline_{name}.py" for name in
      ("access", "acl", "adapters", "export", "html", "policy", "shell", "store", "java", "delivery", "literals", "documentation", "partitioned")),
    *(f"skills/manage-code-ontology/scripts/{name}.py" for name in
      ("source_inventory", "coverage_contract", "policy_semantics", "policy_java_flow", "policy_java_contracts", "policy_java_platform", "java_resolution")),
    "skills/manage-code-ontology/assets/pipeline.css",
    "skills/manage-code-ontology/assets/pipeline.js",
    "skills/manage-code-ontology/assets/pipeline-raw.js",
    "skills/manage-code-ontology/assets/pipeline-map.css",
    "skills/manage-code-ontology/assets/pipeline-map.js",
    "skills/manage-code-ontology/assets/human.js",
    "skills/manage-code-ontology/assets/human.css",
    "skills/manage-code-ontology/assets/human-i18n.js",
    "skills/manage-code-ontology/references/pipeline.md",
}
PIPELINE_GUIDES = {"docs/PIPELINE_0_9_0.md", *(f"docs/{locale}/PIPELINE_0_9_0.md" for locale in ("ko", "ja", "zh-CN", "ru"))}
PIPELINE_GUIDES.update({"docs/NEXT_ARCHITECTURE_0_9_0.md", *(f"docs/{locale}/NEXT_ARCHITECTURE_0_9_0.md" for locale in ("ko", "ja", "zh-CN", "ru"))})
PIPELINE_GUIDES.update({"docs/COVERAGE_0_9_2.md", *(f"docs/{locale}/COVERAGE_0_9_2.md" for locale in ("ko", "ja", "zh-CN", "ru"))})
PIPELINE_GUIDES.update({"docs/QUALITY_0_9_3.md", *(f"docs/{locale}/QUALITY_0_9_3.md" for locale in ("ko", "ja", "zh-CN", "ru"))})
COMMON_REQUIRED.update(PIPELINE_COMMON | PIPELINE_GUIDES)
SKILLS_ONLY_ENTRIES.update(PIPELINE_COMMON | PIPELINE_GUIDES)
ROOT_FILES["skills-only"].update(PIPELINE_GUIDES)
FULL_ENTRIES.update(PIPELINE_COMMON | PIPELINE_GUIDES)

TEXT_SUFFIXES = {"", ".java", ".css", ".html", ".js", ".json", ".md", ".py", ".ttl", ".yaml", ".yml"}
SKILLS_ONLY_FORBIDDEN_PRIVATE_PATTERNS = {
    "removed-project-name": re.compile(
        r"(?i)(?<![a-z0-9])" + "aeth" + r"er(?![a-z0-9])"
    ),
    "removed-command": re.compile(r"(?i)runtime(?:[-_ ]+)binding"),
    "removed-schema": re.compile(
        r"(?i)runtime-effective-ontology-" + "binding"
    ),
    "removed-field": re.compile(r"(?i)runtime" + "effective"),
    "private-authority": re.compile(
        r"(?i)(?:funds_transfer|live_write|order_submission|policy_apply|"
        r"policy_approval|profit_causation)"
    ),
    "private-policy-leaf": re.compile(
        r"(?i)strategy\." + r"exits\.(?:stoplosspct|takeprofitpct|"
        r"timestopminutes|trailing\.(?:activatepct|trailpct))"
    ),
}
SKILLS_ONLY_SCAN_EXEMPT = {
    "LICENSE",
    "NOTICE",
    "THIRD_PARTY_NOTICES.md",
}


class ReleaseValidationError(ValueError):
    """Raised when a source profile or completed archive is not releasable."""


def _fail(message: str) -> None:
    try:
        ensure_public_safe(message, context_roots=(ROOT,))
    except PrivacyError:
        message = "Release validation failed; private diagnostic content was withheld."
    raise ReleaseValidationError(message)


def _source_manifest(root: Path) -> dict[str, Any]:
    path = root / ".codex-plugin" / "plugin.json"
    try:
        metadata = path.lstat()
        if not stat.S_ISREG(metadata.st_mode) or path.is_symlink():
            _fail("Source manifest must be a regular non-symlink file.")
        if scan_bytes(".codex-plugin/plugin.json", path.read_bytes()):
            _fail("Release source manifest failed the public privacy guard.")
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        _fail(f"Source manifest is not readable JSON: {exc}")
    if not isinstance(value, dict):
        _fail("Source manifest must be a JSON object.")
    if value.get("name") != EXPECTED_NAME or value.get("version") != EXPECTED_VERSION:
        _fail(
            f"Source manifest must identify {EXPECTED_NAME} {EXPECTED_VERSION}."
        )
    return value


def _validate_source_release_record(root: Path) -> None:
    try:
        changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
        sbom = json.loads((root / "SBOM.spdx.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        _fail(f"Source release record is unreadable: {exc}")
    expected_heading = f"## {EXPECTED_VERSION} - {RELEASE_DATE}"
    headings = re.findall(r"^## .+$", changelog, flags=re.MULTILINE)
    if not headings or headings[0] != expected_heading:
        _fail("Source changelog version/date does not match release artifact metadata.")
    if sbom.get("creationInfo", {}).get("created") != f"{RELEASE_DATE}T00:00:00Z":
        _fail("Source SBOM creation date does not match release artifact metadata.")


def _included(relative: str, profile: str) -> bool:
    path = PurePosixPath(relative)
    if any(part in EXCLUDED_PARTS for part in path.parts):
        return False
    if path.suffix in EXCLUDED_SUFFIXES or relative in EXCLUDED_ASSETS:
        return False
    if relative in ROOT_FILES[profile]:
        return True
    return any(relative.startswith(prefix) for prefix in INCLUDED_PREFIXES[profile])


def _is_link_like(metadata: os.stat_result) -> bool:
    attributes = getattr(metadata, "st_file_attributes", 0)
    return stat.S_ISLNK(metadata.st_mode) or bool(attributes & WINDOWS_REPARSE_POINT)


def _selected_tree(relative: str, profile: str) -> bool:
    parts = PurePosixPath(relative).parts
    if any(part in EXCLUDED_PARTS for part in parts):
        return False
    prefix = relative.rstrip("/") + "/"
    return any(
        prefix.startswith(included) or included.startswith(prefix)
        for included in INCLUDED_PREFIXES[profile]
    )


def selected_source_files(root: Path, profile: str) -> list[Path]:
    """Return a stable source selection and reject link-like selected entries."""

    if profile not in ROOT_FILES:
        _fail(f"Unknown release profile: {profile}")
    try:
        root_metadata = root.lstat()
    except OSError as exc:
        _fail(f"Release source root cannot be inspected: {exc}")
    if _is_link_like(root_metadata) or not stat.S_ISDIR(root_metadata.st_mode):
        _fail("Release source root must be a real directory.")
    selected: list[Path] = []
    for raw_directory, directory_names, file_names in os.walk(
        root,
        topdown=True,
        followlinks=False,
    ):
        directory = Path(raw_directory)
        safe_directories: list[str] = []
        for name in sorted(directory_names):
            path = directory / name
            relative = path.relative_to(root).as_posix()
            try:
                metadata = path.lstat()
            except OSError as exc:
                _fail(f"Source directory cannot be inspected: {relative}: {exc}")
            if _is_link_like(metadata):
                if _selected_tree(relative, profile):
                    _fail(
                        "Selected source directory may not be a symbolic link or "
                        f"reparse point: {relative}"
                    )
                continue
            if not stat.S_ISDIR(metadata.st_mode):
                _fail(f"Source directory entry changed type: {relative}")
            safe_directories.append(name)
        directory_names[:] = safe_directories

        for name in sorted(file_names):
            path = directory / name
            relative = path.relative_to(root).as_posix()
            if not _included(relative, profile):
                continue
            try:
                metadata = path.lstat()
            except OSError as exc:
                _fail(f"Selected source entry cannot be inspected: {relative}: {exc}")
            if _is_link_like(metadata) or not stat.S_ISREG(metadata.st_mode):
                _fail(f"Selected source entry must be a regular non-link file: {relative}")
            selected.append(path)
    return sorted(selected, key=lambda item: item.relative_to(root).as_posix())


def skills_only_manifest(source: dict[str, Any]) -> dict[str, Any]:
    """Return the official Skills-only manifest while retaining extension guidance."""

    manifest = copy.deepcopy(source)
    manifest.pop("mcpServers", None)
    manifest.pop("apps", None)
    interface = manifest["interface"]
    # Preserve product positioning from the source manifest. This profile changes
    # only server availability; it must not silently restore obsolete UI copy.
    interface["longDescription"] = (
        "This skills-only package includes the apply and manage skills and bundled CLI helpers. "
        "It does not include or register an MCP server; optional local MCP setup is documented "
        "for the complete GitHub package. " + interface["longDescription"]
    )
    interface["capabilities"] = [
        "Optional read-only local MCP setup" if item == "Read-only local MCP search" else item
        for item in interface["capabilities"]
    ]
    return manifest


def skills_only_skill(content: bytes) -> bytes:
    """Validate and preserve the supported skill workflow in the official bundle."""

    try:
        content.decode("utf-8")
    except UnicodeDecodeError as exc:
        _fail(f"Skill instructions are not valid UTF-8: {exc}")
    return content


def skills_only_content(relative: str, content: bytes) -> bytes:
    if relative in {
        "skills/manage-code-ontology/SKILL.md",
        "skills/apply-code-ontology/SKILL.md",
    }:
        return skills_only_skill(content)
    return content


def _validate_skills_only_public_content(contents: dict[str, bytes]) -> None:
    for relative, content in contents.items():
        path = PurePosixPath(relative)
        if (
            relative in SKILLS_ONLY_SCAN_EXEMPT
            or relative.startswith("skills/manage-code-ontology/assets/vendor/")
            or path.suffix.lower() not in TEXT_SUFFIXES
        ):
            continue
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            _fail(f"Skills-only public text is not valid UTF-8: {relative}: {exc}")
        for label, pattern in SKILLS_ONLY_FORBIDDEN_PRIVATE_PATTERNS.items():
            if pattern.search(text):
                _fail(
                    f"Skills-only file contains forbidden private-domain text "
                    f"({label}): {relative}"
                )


def expected_archive_contents(root: Path, profile: str) -> dict[str, bytes]:
    """Build the exact expected relative-path-to-content map for a release profile."""

    _validate_source_release_record(root)
    source_manifest = _source_manifest(root)
    contents: dict[str, bytes] = {}
    if profile == "skills-only":
        contents[".codex-plugin/plugin.json"] = (
            json.dumps(skills_only_manifest(source_manifest), indent=2, ensure_ascii=False).encode(
                "utf-8"
            )
            + b"\n"
        )
    elif profile != "full":
        _fail(f"Unknown release profile: {profile}")

    for path in selected_source_files(root, profile):
        relative = path.relative_to(root).as_posix()
        try:
            content = path.read_bytes()
        except OSError as exc:
            _fail(f"Selected source file cannot be read: {relative}: {exc}")
        if profile == "skills-only":
            content = skills_only_content(relative, content)
        if relative in contents:
            _fail(f"Duplicate expected release entry: {relative}")
        contents[relative] = content

    # All selected public names and bytes pass before the first ZIP write.
    for relative, content in contents.items():
        if scan_text("<release-entry>", relative) or scan_bytes(relative, content):
            _fail("Selected release source failed the public privacy guard.")

    required = COMMON_REQUIRED | (FULL_REQUIRED if profile == "full" else set())
    missing = sorted(required.difference(contents))
    if missing:
        _fail(f"Source profile is missing required entries: {', '.join(missing)}")
    exact_entries = FULL_ENTRIES if profile == "full" else SKILLS_ONLY_ENTRIES
    if set(contents) != exact_entries:
        missing = sorted(exact_entries.difference(contents))
        extra = sorted(set(contents).difference(exact_entries))
        _fail(f"Source profile entry set mismatch; missing={missing}, extra={extra}")
    if profile == "skills-only":
        forbidden_names = sorted(
            name
            for name in contents
            if name == ".mcp.json" or name.startswith("mcp/")
        )
        if forbidden_names:
            _fail(f"Skills-only source selected bundled server entries: {forbidden_names}")
        manifest = json.loads(contents[".codex-plugin/plugin.json"].decode("utf-8"))
        if set(manifest).intersection({"mcpServers", "apps"}):
            _fail("Skills-only manifest contains bundled server configuration.")
        if "skills/manage-code-ontology/references/local-mcp.md" not in contents:
            _fail("Skills-only source is missing the local MCP setup reference.")
        _validate_skills_only_public_content(contents)
    return contents


def validate_skills_only_source(root: Path = ROOT) -> None:
    """Validate all transformations before writing a skills-only archive."""

    expected_archive_contents(root, "skills-only")


def archive_info(relative: str) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(PREFIX + relative, date_time=ARCHIVE_TIMESTAMP)
    info.create_system = 3
    info.compress_type = zipfile.ZIP_DEFLATED
    mode = 0o755 if PurePosixPath(relative).suffix in {".py", ".mjs"} else 0o644
    info.external_attr = (stat.S_IFREG | mode) << 16
    return info


def _expected_filename(profile: str) -> str:
    marker = "-skills-only" if profile == "skills-only" else ""
    return f"{EXPECTED_NAME}{marker}-{EXPECTED_VERSION}.zip"


def _validate_name(name: str) -> str:
    if "\x00" in name or "\\" in name or not name.startswith(PREFIX):
        _fail(f"Unsafe or unexpected archive path: {name!r}")
    relative = name[len(PREFIX) :]
    path = PurePosixPath(relative)
    if not relative or relative.endswith("/") or path.is_absolute():
        _fail(f"Directory or absolute archive entry is not allowed: {name!r}")
    raw_parts = relative.split("/")
    if (
        any(part in {"", ".", ".."} for part in raw_parts)
        or ":" in raw_parts[0]
    ):
        _fail(f"Archive path traversal is not allowed: {name!r}")
    return relative


def _validate_manifest_and_sbom(contents: dict[str, bytes], profile: str) -> None:
    try:
        manifest = json.loads(contents[".codex-plugin/plugin.json"].decode("utf-8"))
        sbom = json.loads(contents["SBOM.spdx.json"].decode("utf-8"))
    except (KeyError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        _fail(f"Artifact manifest or SBOM is invalid: {exc}")
    if manifest.get("name") != EXPECTED_NAME or manifest.get("version") != EXPECTED_VERSION:
        _fail("Artifact manifest name or version does not match the release.")
    if profile == "full":
        if manifest.get("mcpServers") != "./.mcp.json":
            _fail("Full profile must declare the bundled MCP server configuration.")
    elif set(manifest).intersection({"mcpServers", "apps"}):
        _fail("Skills-only manifest must not declare MCP servers or apps.")
    package_versions = {
        package.get("name"): package.get("versionInfo")
        for package in sbom.get("packages", [])
        if isinstance(package, dict)
    }
    if package_versions != {EXPECTED_NAME: EXPECTED_VERSION}:
        _fail("Artifact SBOM package version does not match the release.")
    if not str(sbom.get("documentNamespace", "")).endswith(f"/{EXPECTED_VERSION}"):
        _fail("Artifact SBOM document namespace does not match the release.")


def _run_application_smoke(
    package: Path, repository: Path, temporary: Path, environment: dict[str, str]
) -> None:
    """Exercise the packaged skill with isolated state and real sibling imports."""

    helper = package / "skills/apply-code-ontology/scripts/apply_workflow.py"
    companion = package / "skills/manage-code-ontology/scripts/companion.py"

    def invoke(script: Path, *arguments: str, expected_exit: int = 0) -> dict[str, Any]:
        completed = subprocess.run(
            [sys.executable, str(script), *arguments], cwd=package, env=environment,
            text=True, capture_output=True, timeout=30, check=False,
            encoding="utf-8",
        )
        if completed.returncode != expected_exit:
            _fail(f"Extracted application smoke failed: {completed.stderr.strip()}")
        try:
            payload = json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            _fail(f"Extracted application smoke did not return JSON: {exc}")
        if not isinstance(payload, dict):
            _fail("Extracted application smoke returned a non-object result.")
        return payload

    capabilities = json.dumps({"code": {
        "installed": True, "skill_exposed": True,
        "mcp_exposed": False, "verified_cli": True,
    }})
    planned = invoke(helper, "plan", "--capabilities", capabilities)
    if (
        planned.get("status") != "planned"
        or planned.get("activationStatus") != "NOT_EXECUTED"
        or planned.get("executionPerformed") is not False
        or planned.get("selectedProducts") != ["code"]
        or planned.get("availableCount") != 1
    ):
        _fail("Extracted application plan misreports availability or execution.")
    empty = invoke(helper, "plan", "--capabilities", "{}")
    if (
        empty.get("availableCount") != 0
        or empty.get("selectedProducts") != []
        or empty.get("executionPerformed") is not False
        or empty.get("activationStatus") != "NOT_EXECUTED"
    ):
        _fail("Extracted application plan fabricated an unavailable product.")

    workspace = temporary / "authorized-smoke-workspace"
    initialized = invoke(
        companion, "init", "--repo", str(repository),
        "--workspace", str(workspace), "--authorized",
    )
    snapshot_id = initialized.get("snapshotId")
    if not isinstance(snapshot_id, str) or not snapshot_id:
        _fail("Extracted application fixture has no actual snapshot identity.")

    def observed_files() -> dict[str, str]:
        roots = (repository, workspace, Path(environment["CODE_ONTOLOGY_HOME"]))
        return {
            f"{root.name}/{path.relative_to(root).as_posix()}": hashlib.sha256(path.read_bytes()).hexdigest()
            for root in roots for path in root.rglob("*") if path.is_file()
        }

    before = observed_files()
    applied = invoke(
        helper, "run-code", "--capabilities", capabilities,
        "--workspace", str(workspace), "--term", "release_smoke",
        "--symbol", "release_smoke", "--snapshot", snapshot_id,
    )
    operations = applied.get("operations", [])
    query_results = [
        item.get("result", {}) for item in operations
        if isinstance(item, dict) and item.get("operation") == "query"
    ]
    impact_results = [
        item.get("result", {}) for item in operations
        if isinstance(item, dict) and item.get("operation") == "impact"
    ]
    if (
        applied.get("status") != "applied"
        or applied.get("activationStatus") != "PASS"
        or applied.get("executionPerformed") is not True
        or applied.get("snapshotId") != snapshot_id
        or not query_results or not impact_results
        or not query_results[0].get("matches")
        or query_results[0].get("snapshotId") != snapshot_id
        or impact_results[0].get("snapshotId") != snapshot_id
        or observed_files() != before
    ):
        _fail("Extracted application did not perform bounded read-only snapshot queries.")

    # A changed source is intentionally left stale: checkpoint does not grant sync.
    sample = repository / "sample.py"
    sample.write_text(sample.read_text(encoding="utf-8") + "\nVALUE = 2\n", encoding="utf-8")
    before_checkpoint = observed_files()
    checkpoint = invoke(
        helper, "checkpoint", "--capabilities", capabilities,
        "--workspace", str(workspace), "--changed-path", "sample.py",
        expected_exit=1,
    )
    if (
        checkpoint.get("activationStatus") != "NOT_EXECUTED"
        or checkpoint.get("status") != "incomplete"
        or checkpoint.get("checkpointStatus") != "INCOMPLETE"
        or checkpoint.get("syncAttempts") != 0
        or observed_files() != before_checkpoint
    ):
        _fail("Extracted checkpoint wrote or claimed success without sync authorization.")


def _run_large_project_smoke(
    package: Path, temporary: Path, environment: dict[str, str]
) -> None:
    """Exercise real CLI imports and incremental pins from the extracted bundle."""
    companion = package / "skills/manage-code-ontology/scripts/companion.py"
    repository = temporary / "large-smoke-repository"
    workspace = temporary / "large-smoke-workspace"
    for name in ("first", "second"):
        module = repository / name
        module.mkdir(parents=True)
        (module / "sample.py").write_text(
            "def shared_symbol():\n    return 1\n", encoding="utf-8"
        )

    def invoke(*arguments: str) -> dict[str, Any]:
        completed = subprocess.run(
            [sys.executable, str(companion), *arguments], cwd=package, env=environment,
            text=True, capture_output=True, timeout=30, check=False,
            encoding="utf-8",
        )
        if completed.returncode:
            _fail(f"Extracted large-project smoke failed: {completed.stderr.strip()}")
        try:
            result = json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            _fail(f"Extracted large-project smoke returned invalid JSON: {exc}")
        if not isinstance(result, dict):
            _fail("Extracted large-project smoke returned a non-object result.")
        return result

    roots = ("--repo", str(repository), "--module-root", "first", "--module-root", "second")
    checked = invoke("large-preflight", *roots)
    if checked.get("status") != "ready" or checked.get("moduleCount") != 2 or workspace.exists():
        _fail("Extracted large preflight returned an invalid module scope.")
    initial = invoke("large-init", *roots, "--workspace", str(workspace), "--authorized")
    snapshot_id = initial.get("catalogSnapshotId")
    before = {item["root"]: item["snapshotId"] for item in initial.get("modules", [])}
    discovered = invoke("large-modules", "--workspace", str(workspace), "--limit", "1", "--catalog-snapshot", snapshot_id)
    scoped = invoke("large-query", "--workspace", str(workspace), "--term", "shared_symbol", "--module-root", "first", "--catalog-snapshot", snapshot_id)
    impact = invoke("large-impact", "--workspace", str(workspace), "--module-root", "first", "--symbol", "shared_symbol", "--catalog-snapshot", snapshot_id)
    if (
        discovered.get("metadataOnly") is not True or discovered.get("nextOffset") != 1
        or scoped.get("selectedModuleRoots") != ["first"]
        or impact.get("moduleSnapshotId") != before.get("first")
        or impact.get("crossModuleResolution") != "unsupported"
    ):
        _fail("Extracted large-project AI discovery/scoped retrieval contract failed.")
    found = invoke("large-query", "--workspace", str(workspace), "--term", "shared_symbol", "--limit", "1")
    unchanged = invoke("large-sync", "--workspace", str(workspace))
    if (
        initial.get("status") != "promoted" or len(before) != 2
        or found.get("returned") != 1 or found.get("truncated") is not True
        or found.get("catalogSnapshotId") != snapshot_id
        or unchanged.get("status") != "no_change"
        or unchanged.get("catalogSnapshotId") != snapshot_id
    ):
        _fail("Extracted large-project pin/query/reuse contract failed.")
    (repository / "second" / "changed.py").write_text("def added_symbol():\n    pass\n", encoding="utf-8")
    changed = invoke("large-sync", "--workspace", str(workspace))
    after = {item["root"]: item["snapshotId"] for item in changed.get("modules", [])}
    current = invoke("large-status", "--workspace", str(workspace))
    if (
        changed.get("status") != "promoted" or changed.get("previousCatalogSnapshotId") != snapshot_id
        or set(after) != set(before) or after.get("first") != before["first"]
        or after.get("second") == before["second"] or current.get("freshness") != "current"
    ):
        _fail("Extracted large-project incremental refresh failed.")


def _run_pipeline_smoke(package: Path, temporary: Path, environment: dict) -> None:
    """Exercise the archived pipeline, not the development import path."""
    source = temporary / "pipeline-smoke-source"
    source.mkdir()
    (source / "editing.py").write_text(
        "def editing_allowed(active: bool, blocked: bool) -> bool:\n    return active and not blocked\n", encoding="utf-8")
    workspace = temporary / "pipeline-smoke-knowledge"
    env = {**environment, "CODE_ONTOLOGY_PRINCIPAL": "local-owner",
           "CODE_ONTOLOGY_HOME": str(temporary / "pipeline-smoke-registry")}
    cli = package / "skills/manage-code-ontology/scripts/companion.py"
    result = subprocess.run([sys.executable, str(cli), "analyze", "--repo", str(source),
        "--workspace", str(workspace), "--authorized", "--no-html"],
        cwd=package, env=env, capture_output=True, text=True, timeout=30, encoding="utf-8")
    try:
        created = json.loads(result.stdout)
        assert result.returncode == 0 and created["snapshotId"].startswith("ps-")
        assert json.loads((workspace / "access.json").read_text(encoding="utf-8"))["principals"]["local-owner"]
    except (ValueError, KeyError, AssertionError):
        _fail("Extracted pipeline initialization/access smoke failed.")
    shutil.rmtree(source)
    checked = subprocess.run([sys.executable, str(cli), "pipeline-search", "--workspace", str(workspace),
        "--snapshot", created["snapshotId"], "--kind", "policy_rule"],
        cwd=package, env=env, capture_output=True, text=True, timeout=30, encoding="utf-8")
    if checked.returncode or "editing_allowed" not in checked.stdout:
        _fail("Extracted pipeline source-free query failed.")
    server = package / "mcp/server.py"
    if server.is_file():
        request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "query_policy_rules", "arguments": {
                "workspace_id": created["workspaceId"], "snapshot_id": created["snapshotId"]}}}
        result = subprocess.run([sys.executable, str(server)], input=json.dumps(request) + "\n",
            cwd=package, env=env, capture_output=True, text=True, timeout=30, encoding="utf-8")
        try:
            answer = json.loads(result.stdout)["result"]
            assert result.returncode == 0 and not answer["isError"]
            assert answer["structuredContent"]["snapshotId"] == created["snapshotId"]
            assert answer["structuredContent"]["data"]["rules"]
        except (ValueError, KeyError, AssertionError):
            _fail("Extracted pipeline MCP source-free query failed.")


def _run_extracted_smoke(archive: zipfile.ZipFile, infos: list[zipfile.ZipInfo]) -> None:
    with tempfile.TemporaryDirectory(prefix="code-ontology-release-smoke-") as temporary:
        extraction_root = Path(temporary) / "extracted"
        extraction_root.mkdir()
        for info in infos:
            relative = _validate_name(info.filename)
            target = extraction_root / EXPECTED_NAME / PurePosixPath(relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                with archive.open(info, "r") as source, target.open("xb") as destination:
                    shutil.copyfileobj(source, destination)
            except (OSError, RuntimeError, zipfile.BadZipFile, zlib.error) as exc:
                _fail(f"Safe artifact extraction failed for {relative}: {exc}")
            target.chmod((info.external_attr >> 16) & 0o777)

        package = extraction_root / EXPECTED_NAME
        scripts = package / "skills" / "manage-code-ontology" / "scripts"
        apply_workflow = package / "skills" / "apply-code-ontology" / "scripts" / "apply_workflow.py"
        compile_paths = [
            scripts / "code_ontology_core.py",
            scripts / "companion.py",
            scripts / "local_llm.py",
            scripts / "code_reference.py",
            scripts / "large_project.py",
            apply_workflow,
        ]
        if (package / "mcp" / "server.py").is_file():
            compile_paths.append(package / "mcp" / "server.py")
        if (package / "scripts" / "validate_ontology_quality.py").is_file():
            compile_paths.append(package / "scripts" / "validate_ontology_quality.py")
        if (package / "scripts" / "validate_visualization_quality.py").is_file():
            compile_paths.append(
                package / "scripts" / "validate_visualization_quality.py"
            )
        environment = dict(os.environ)
        for name in (
            "PYTHONHOME",
            "PYTHONPATH",
            "PYTHONSTARTUP",
            "ALL_PROXY",
            "HTTP_PROXY",
            "HTTPS_PROXY",
            "all_proxy",
            "http_proxy",
            "https_proxy",
        ):
            environment.pop(name, None)
        environment.update(
            {
                "PYTHONIOENCODING": "utf-8",
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONNOUSERSITE": "1",
                "CODE_ONTOLOGY_HOME": str(Path(temporary) / "isolated-companion-registry"),
            }
        )
        _run_pipeline_smoke(package, Path(temporary), environment)
        compile_result = subprocess.run(
            [sys.executable, "-m", "py_compile", *map(str, compile_paths)],
            cwd=package,
            env=environment,
            text=True,
            capture_output=True,
            timeout=30,
            check=False,
            encoding="utf-8",
        )
        if compile_result.returncode:
            _fail(f"Extracted Python compile smoke failed: {compile_result.stderr.strip()}")

        quality_validator = package / "scripts" / "validate_ontology_quality.py"
        if quality_validator.is_file():
            quality_result = subprocess.run(
                [sys.executable, str(quality_validator)],
                cwd=package,
                env=environment,
                text=True,
                capture_output=True,
                timeout=30,
                check=False,
                encoding="utf-8",
            )
            if quality_result.returncode:
                _fail(
                    "Extracted ontology quality gate failed: "
                    f"{quality_result.stdout.strip()} {quality_result.stderr.strip()}"
                )
            try:
                quality_payload = json.loads(quality_result.stdout)
            except json.JSONDecodeError as exc:
                _fail(f"Extracted ontology quality gate did not return JSON: {exc}")
            if (
                quality_payload.get("status") != "pass"
                or quality_payload.get("quality_contract_version") != "1.0"
            ):
                _fail("Extracted ontology quality gate returned an invalid contract.")

        visualization_validator = (
            package / "scripts" / "validate_visualization_quality.py"
        )
        if visualization_validator.is_file():
            visualization_result = subprocess.run(
                [sys.executable, str(visualization_validator)],
                cwd=package,
                env=environment,
                text=True,
                capture_output=True,
                timeout=30,
                check=False,
                encoding="utf-8",
            )
            if visualization_result.returncode:
                _fail(
                    "Extracted visualization quality gate failed: "
                    f"{visualization_result.stdout.strip()} "
                    f"{visualization_result.stderr.strip()}"
                )
            try:
                visualization_payload = json.loads(visualization_result.stdout)
            except json.JSONDecodeError as exc:
                _fail(
                    "Extracted visualization quality gate did not return JSON: "
                    f"{exc}"
                )
            if (
                visualization_payload.get("status") != "pass"
                or visualization_payload.get("schema_version") != "1.0"
            ):
                _fail(
                    "Extracted visualization quality gate returned an invalid "
                    "contract."
                )

        repository = Path(temporary) / "authorized-smoke-repository"
        repository.mkdir()
        sample = repository / "sample.py"
        sample.write_text("def release_smoke(value: int) -> int:\n    return value + 1\n", encoding="utf-8")
        before = sorted(path.relative_to(repository).as_posix() for path in repository.rglob("*"))
        preflight = subprocess.run(
            [sys.executable, str(scripts / "companion.py"), "preflight", "--repo", str(repository)],
            cwd=package,
            env=environment,
            text=True,
            capture_output=True,
            timeout=30,
            check=False,
            encoding="utf-8",
        )
        if preflight.returncode:
            _fail(f"Extracted preflight smoke failed: {preflight.stderr.strip()}")
        try:
            result = json.loads(preflight.stdout)
        except json.JSONDecodeError as exc:
            _fail(f"Extracted preflight did not return JSON: {exc}")
        after = sorted(path.relative_to(repository).as_posix() for path in repository.rglob("*"))
        companion = result.get("companion", {}) if isinstance(result, dict) else {}
        if (
            result.get("source_file_count") != 1
            or companion.get("version") != EXPECTED_VERSION
            or companion.get("writesDuringPreflight") is not False
            or before != after
        ):
            _fail("Extracted preflight smoke returned unexpected or write-capable results.")

        _run_application_smoke(package, repository, Path(temporary), environment)
        _run_large_project_smoke(package, Path(temporary), environment)

        server = package / "mcp" / "server.py"
        if server.is_file():
            messages = [
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2025-06-18",
                        "capabilities": {},
                        "clientInfo": {"name": "release-smoke", "version": "1"},
                    },
                },
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            ]
            mcp_environment = {
                "CODE_ONTOLOGY_MCP_PROFILE": "full",
                **environment,
                "CODE_ONTOLOGY_HOME": str(Path(temporary) / "empty-mcp-home"),
            }
            initialized_process = subprocess.run(
                [sys.executable, str(scripts / "companion.py"), "init", "--repo", str(repository),
                 "--workspace", str(Path(temporary) / "mcp-smoke-workspace"), "--authorized"],
                cwd=package, env=mcp_environment, text=True, capture_output=True, timeout=30, check=False,
                encoding="utf-8",
            )
            try:
                initialized_workspace = json.loads(initialized_process.stdout)
                workspace_id = initialized_workspace["workspaceId"]
                snapshot_id = initialized_workspace["snapshotId"]
            except (ValueError, KeyError, TypeError):
                _fail("Extracted MCP fixture initialization failed.")
            if initialized_process.returncode:
                _fail("Extracted MCP fixture initialization failed.")
            messages.append({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
                "name": "ontology_evidence_pack", "arguments": {"workspace_id": workspace_id,
                    "snapshot_id": snapshot_id, "requests": [{"id": "lookup", "operation": "search", "term": "release_smoke"}]}}})
            node = shutil.which("node")
            launcher = package / "mcp" / "launcher.mjs"
            mcp_command = (
                [node, str(launcher)]
                if node and launcher.is_file()
                else [sys.executable, str(server)]
            )
            mcp_result = subprocess.run(
                mcp_command,
                cwd=package,
                env=mcp_environment,
                input="".join(json.dumps(item) + "\n" for item in messages),
                text=True,
                capture_output=True,
                timeout=30,
                check=False,
                encoding="utf-8",
            )
            if mcp_result.returncode:
                _fail(f"Extracted MCP launcher/stdio smoke failed: {mcp_result.stderr.strip()}")
            try:
                responses = [json.loads(line) for line in mcp_result.stdout.splitlines()]
                initialize = responses[0]["result"]
                tools = responses[1]["result"]["tools"]
            except (IndexError, KeyError, TypeError, json.JSONDecodeError) as exc:
                _fail(f"Extracted MCP stdio smoke returned an invalid contract: {exc}")
            expected_tools = {
                "ontology_list_workspaces",
                "ontology_status",
                "ontology_search",
                "ontology_neighbors",
                "ontology_history",
                "ontology_changes",
                "ontology_lineage",
                "ontology_large_modules",
                "ontology_large_search",
                "ontology_large_neighbors",
                "ontology_evidence_bundle",
                "ontology_evidence_pack",
                "ontology_pipeline_status", "ontology_pipeline_search", "ontology_pipeline_modules",
                "ontology_pipeline_coverage",
                "ontology_pipeline_neighbors", "ontology_pipeline_impact", "ontology_pipeline_history", "ontology_pipeline_changes",
                "list_domain_policies", "query_policy_rules", "compare_policy_cases", "explain_policy_result",
            }
            actual_tools = {
                item.get("name") for item in tools if isinstance(item, dict)
            } if isinstance(tools, list) else set()
            if (
                not isinstance(initialize, dict)
                or initialize.get("serverInfo")
                != {"name": EXPECTED_NAME, "version": EXPECTED_VERSION}
                or not isinstance(tools, list)
                or len(tools) != 24
                or actual_tools != expected_tools
                or any(
                    not isinstance(item, dict)
                    or item.get("annotations", {}).get("readOnlyHint") is not True
                    or item.get("annotations", {}).get("destructiveHint") is not False
                    or item.get("annotations", {}).get("openWorldHint") is not False
                    or item.get("annotations", {}).get("idempotentHint") is not True
                    or item.get("inputSchema", {}).get("additionalProperties") is not False
                    or item.get("outputSchema", {}).get("additionalProperties") is not False
                    or not item.get("outputSchema", {}).get("oneOf")
                    for item in tools
                )
            ):
                _fail("Extracted MCP stdio smoke did not expose the exact read-only contract.")
            try:
                pack_result = responses[2]["result"]
                pack = pack_result["structuredContent"]
                valid_pack = (pack_result.get("isError") is not True and pack["status"] == "ok"
                              and pack["snapshotId"] == snapshot_id and pack["returnedResults"] >= 1
                              and any(row["node"].get("name") == "release_smoke" for row in pack["nodes"])
                              and pack["wireBytes"] <= pack["maxWireBytes"])
            except (IndexError, KeyError, TypeError):
                valid_pack = False
            if not valid_pack:
                _fail("Extracted MCP evidence pack did not return pinned source evidence.")


def _validate_checksum(path: Path) -> None:
    checksum_path = path.with_suffix(".zip.sha256")
    try:
        metadata = checksum_path.lstat()
    except OSError as exc:
        _fail(f"Checksum file is missing or unreadable: {exc}")
    if not stat.S_ISREG(metadata.st_mode) or checksum_path.is_symlink():
        _fail("Checksum path must be a regular non-symlink file.")
    try:
        text = checksum_path.read_text(encoding="ascii")
    except (OSError, UnicodeDecodeError) as exc:
        _fail(f"Checksum file is missing or unreadable: {exc}")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if text != f"{digest}  {path.name}\n":
        _fail("Checksum file does not exactly match the release archive.")


def validate_archive(
    path: Path,
    profile: str,
    *,
    root: Path = ROOT,
    run_smoke: bool = True,
    verify_checksum: bool = False,
) -> None:
    """Validate archive structure, bytes, metadata, profile, and extracted behavior."""

    if profile not in {"full", "skills-only"}:
        _fail(f"Unknown release profile: {profile}")
    if path.name != _expected_filename(profile):
        _fail(f"Unexpected archive filename for {profile}: {path.name}")
    try:
        metadata = path.lstat()
    except OSError as exc:
        _fail(f"Release archive cannot be inspected: {exc}")
    if not stat.S_ISREG(metadata.st_mode) or path.is_symlink():
        _fail("Release archive must be a regular non-symlink file.")
    if metadata.st_size <= 0 or metadata.st_size > MAX_ARCHIVE_BYTES:
        _fail("Release archive size is outside the permitted bound.")

    try:
        if scan_zip(path)[0]:
            _fail("Release archive failed the public privacy guard.")
    except ReleaseValidationError:
        raise
    except (OSError, ValueError, RuntimeError, RecursionError, EOFError, zipfile.BadZipFile, zlib.error):
        _fail("Release archive is unreadable or failed the public privacy guard.")

    expected = expected_archive_contents(root, profile)
    expected_names = {PREFIX + relative for relative in expected}
    try:
        with zipfile.ZipFile(path, "r") as archive:
            if archive.comment:
                _fail("Release archive comment must be empty.")
            infos = archive.infolist()
            if not infos or len(infos) > MAX_ENTRIES:
                _fail("Release archive entry count is outside the permitted bound.")
            names = [info.filename for info in infos]
            if len(names) != len(set(names)):
                _fail("Release archive contains duplicate entry names.")
            if len(names) != len({name.casefold() for name in names}):
                _fail("Release archive contains case-colliding entry names.")
            if names != sorted(names):
                _fail("Release archive entries are not in deterministic lexical order.")
            actual_names = set(names)
            if actual_names != expected_names:
                missing = sorted(expected_names.difference(actual_names))
                extra = sorted(actual_names.difference(expected_names))
                _fail(f"Release archive entry set mismatch; missing={missing}, extra={extra}")

            expanded = 0
            actual_contents: dict[str, bytes] = {}
            for info in infos:
                relative = _validate_name(info.filename)
                if info.date_time != ARCHIVE_TIMESTAMP:
                    _fail(f"Non-deterministic timestamp on archive entry: {relative}")
                if (
                    info.create_system != 3
                    or info.create_version != 20
                    or info.extract_version != 20
                    or info.internal_attr != 0
                    or info.extra
                    or info.comment
                ):
                    _fail(f"Unexpected platform metadata on archive entry: {relative}")
                if info.flag_bits != 0:
                    _fail(f"Unexpected or encrypted archive flags on entry: {relative}")
                if info.compress_type != zipfile.ZIP_DEFLATED:
                    _fail(f"Unexpected compression method on archive entry: {relative}")
                if info.file_size < 0 or info.file_size > MAX_ENTRY_BYTES:
                    _fail(f"Archive entry size is outside the permitted bound: {relative}")
                expanded += info.file_size
                if expanded > MAX_EXPANDED_BYTES:
                    _fail("Expanded archive size exceeds the permitted bound.")
                expected_mode = 0o755 if PurePosixPath(relative).suffix in {".py", ".mjs"} else 0o644
                encoded_mode = info.external_attr >> 16
                expected_external_attr = (stat.S_IFREG | expected_mode) << 16
                if (
                    info.external_attr != expected_external_attr
                    or stat.S_IFMT(encoded_mode) != stat.S_IFREG
                    or stat.S_IMODE(encoded_mode) != expected_mode
                ):
                    _fail(f"Unexpected file type or mode on archive entry: {relative}")
                actual_contents[relative] = archive.read(info)

            corrupt = archive.testzip()
            if corrupt is not None:
                _fail(f"Release archive CRC check failed: {corrupt}")
            for relative, expected_content in expected.items():
                if actual_contents.get(relative) != expected_content:
                    _fail(f"Release archive content mismatch: {relative}")
            _validate_manifest_and_sbom(actual_contents, profile)
            if run_smoke:
                _run_extracted_smoke(archive, infos)
    except ReleaseValidationError:
        raise
    except (OSError, EOFError, RuntimeError, zipfile.BadZipFile, zlib.error) as exc:
        _fail(f"Release archive is unreadable or corrupt: {exc}")

    if verify_checksum:
        _validate_checksum(path)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--profile", required=True, choices=("full", "skills-only"))
    parser.add_argument("--checksum", action="store_true", help="Verify the sibling .sha256 file.")
    parser.add_argument("--no-smoke", action="store_true", help=argparse.SUPPRESS)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        validate_archive(
            args.archive,
            args.profile,
            run_smoke=not args.no_smoke,
            verify_checksum=args.checksum,
        )
    except ReleaseValidationError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print(f"PASS: exact {args.profile} release artifact {args.archive}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
