#!/usr/bin/env python3
"""Validate multilingual, human-readable documentation parity."""

from __future__ import annotations

import argparse
import json
import re
import stat
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LOCALES = ("ko", "ja", "zh-CN", "ru")
README_LOCALES = LOCALES
ALL_LOCALES = README_LOCALES
LANGUAGE_NAVIGATION_TOKENS = ("English", "한국어", "日本語", "简体中文")
README_LANGUAGE_NAVIGATION_TOKENS = (*LANGUAGE_NAVIGATION_TOKENS, "Русский")
README_LANGUAGE_NAVIGATION = (
    "[English](README.md) | [한국어](README.ko.md) | "
    "[日本語](README.ja.md) | [简体中文](README.zh-CN.md) | "
    "[Русский](README.ru.md)"
)
README_PARITY_TOKENS = (
    "Java/Spring",
    "Python",
    "Python 3.9",
    "RDF 1.1",
    "PROV-O",
    "MCP",
    "Ollama",
    "127.0.0.1:11434",
    "--authorized",
    "graph.html",
    "ontology.json",
    "ontology.ttl",
    "inferred",
    "runtime_unknown",
    "RelationshipEvidence",
    "Apache-2.0",
    "Windows",
    "macOS",
    "Linux",
    "GPT-6 Astra",
    "GPT-6.1 Sol",
    "ontology_large_modules",
    "ontology_large_search",
    "ontology_large_neighbors",
    "ontology_evidence_bundle",
    "HMAC-SHA256",
    "CODE_ONTOLOGY_PRIVACY_FILE",
    "HOLD",
    "MVP",
    "AST",
    "lineage.jsonl",
    "source-manifest.json",
)
PIPELINE_LABEL_TOKENS = {
    "source": ("Java/Spring", "Python", "Bash"),
    "scope": ("SHA-256",),
    "adapters": ("Python", "AST", "Java"),
    "evidence": ("observed", "inferred"),
    "gate": ("HMAC-SHA256",),
    "snapshot": ("SQLite", "policy.json", "ontology.json", "source-manifest.json", "lineage.jsonl"),
    "rdf": ("RDF 1.1 Turtle", "ontology.ttl", "lineage.ttl", "PROV-O"),
    "mcp": ("stdio", "MCP", "JSON", "JSONL", "snapshot"),
    "ai": ("AI",),
    "human": ("HTML",),
}
PIPELINE_EDGES = {
    ("source", "scope", ""), ("scope", "adapters", ""),
    ("adapters", "evidence", ""), ("evidence", "gate", ""),
    ("gate", "snapshot", ""),
    ("snapshot", "rdf", "Turtle exports"),
    ("snapshot", "mcp", "SQLite + policy.json / legacy JSON + JSONL"),
    ("mcp", "ai", ""), ("snapshot", "human", "bounded pages / embedded JSON"),
}
CORE_GUIDE_PATHS = (
    "skills/manage-code-ontology/references/model-era-workflow.md",
    *(f"docs/{locale}/MODEL_ERA_WORKFLOW.md" for locale in README_LOCALES),
)
CORE_GUIDE_PARITY_TOKENS = (
    "0.9.0", "GPT-6 Astra", "GPT-6.1 Sol", "Windows", "macOS", "Linux",
    "Python 3.9", "MCP", "HTML", "Skills-only", "graph.html",
    "ontology_large_modules", "ontology_large_search", "ontology_large_neighbors",
    "ontology_evidence_bundle", "observed", "inferred", "runtime_unknown", "battle-doll",
)
PRIVACY_GUIDE_PATHS = (
    "skills/manage-code-ontology/references/privacy-operations.md",
    *(f"docs/{locale}/PRIVACY_OPERATIONS.md" for locale in README_LOCALES),
)
PRIVACY_GUIDE_PARITY_TOKENS = (
    "0.9.0", "HMAC-SHA256", "CODE_ONTOLOGY_PRIVACY_FILE", "0600", "check_publication_privacy.py",
    "merge_commit_sha", "encoding_depth", "UNKNOWN",
    "GitHub", "HOLD", "Windows", "macOS", "Linux", "MCP", "HTML", "battle-doll",
)
V090_GUIDE_PATHS = (
    "skills/manage-code-ontology/references/v090-workflow.md",
    *(f"docs/{locale}/references/v090-workflow.md" for locale in README_LOCALES),
)
NEXT_DESIGN_PATHS = (
    "docs/NEXT_ARCHITECTURE_0_9_0.md",
    *(f"docs/{locale}/NEXT_ARCHITECTURE_0_9_0.md" for locale in README_LOCALES),
)
PIPELINE_GUIDE_PATHS = ("docs/PIPELINE_0_9_0.md", *(f"docs/{locale}/PIPELINE_0_9_0.md" for locale in README_LOCALES))
PIPELINE_GUIDE_TOKENS = (
    "0.9.0", "Windows", "macOS", "Linux", "Bash", "PowerShell", "Kotlin", "Rust", "Swift", "Dart",
    "SQLite", "Decimal", "SHACL", "PROV-O", "CODE_ONTOLOGY_PRINCIPAL", "local-owner", "access.json",
    "read_structure", "read_policy", "read_evidence", "export_html", "export_bundle", "manage_access",
    "CODE_ONTOLOGY_PRIVACY_FILE", "verified_implemented", "AI-proposed", "approved_business",
    "proven_maximum", "best_found", "modelNotUsed", "N/A", "20", "workers=1", "battle-doll",
    "ontology_pipeline_coverage",
)
QUALITY_GUIDE_PATHS = ("docs/QUALITY_0_9_3.md", *(f"docs/{locale}/QUALITY_0_9_3.md" for locale in README_LOCALES))
QUALITY_GUIDE_TOKENS = ("0.10.0", "battle-doll", "Windows", "macOS", "Linux", "MCP", "HTML", "companion.flat-json.v1", "$ref", "nodes", "root", "originalSha256", "sourceBinding", "UNKNOWN", "PARTIAL")
COVERAGE_GUIDE_PATHS = ("docs/COVERAGE_0_9_2.md", *(f"docs/{locale}/COVERAGE_0_9_2.md" for locale in README_LOCALES))
COVERAGE_GUIDE_TOKENS = (
    "0.9.2", "battle-doll", "Windows", "macOS", "Linux", "MCP", "HTML", "Python 3.9",
    "coverage-inventory", "coverage-validate", "scope_files", "declarations_types", "exact_calls",
    "policy_semantics", "mcp_delivery", "policy_document", "ontology_pipeline_coverage", "semantic_fragment",
    "UNKNOWN", "PARTIAL", "BLOCKED", "semantic_reviews", "direct_source_supplemented", "ontologyOnlyFull",
    "snapshotId", "sourceFingerprint", "scopeDigest", "analysisSpecId", "nextOffset", "queryDigest",
)
NEXT_DESIGN_PARITY_TOKENS = (
    "DESIGN_ONLY", "NOT_IMPLEMENTED_IN_0_8_3", "0.8.3", "0.9.0",
    "DomainPolicyDraft", "PolicyRule", "PolicyValue", "policyView", "rulesetAuthority",
    "verified_implemented", "approved_business", "extraction_verified",
    "analysisSpecId", "modelNotUsed", "N/A", "UNKNOWN", "proven_maximum", "best_found",
    "lastVerifiedAt", "createdAt", "FileFacts", "SQLite", "LangChain", "LangGraph",
    "Kafka", "Redis", "PROV-O", "SHACL", "battle-doll",
)
COVERAGE_MAP_PATH = "docs/TRANSLATION_COVERAGE.md"
FIVE_LANGUAGE_REFERENCE_PATHS = ()
FIVE_LANGUAGE_PATHS = (*CORE_GUIDE_PATHS, *PRIVACY_GUIDE_PATHS, COVERAGE_MAP_PATH, *FIVE_LANGUAGE_REFERENCE_PATHS)
LINEAGE_REFERENCE_PATHS = (
    "skills/manage-code-ontology/references/lineage-model.md",
    *(f"docs/{locale}/references/lineage-model.md" for locale in README_LOCALES),
)
ONTOLOGY_REFERENCE_PATHS = (
    "skills/manage-code-ontology/references/ontology-model.md",
    *(f"docs/{locale}/references/ontology-model.md" for locale in README_LOCALES),
)
LINEAGE_PARITY_TOKENS = (
    "0.9.0", "lineage.jsonl", "lineage.ttl", "coc:LineageRecord", "prov:Entity", "prov:Activity",
    "coc:recordedAt", "xsd:dateTime", "source-manifest.json", "observed", "inferred",
    "prov:used", "prov:wasGeneratedBy", "prov:wasDerivedFrom", "prov:generatedAtTime",
    "coc:previousSnapshot", "prov:Agent", "HMAC-SHA256", "MCP", "JSON",
)
ONTOLOGY_PARITY_TOKENS = (
    "0.9.0", "ontology.json", "ontology.ttl", "lineage.jsonl", "lineage.ttl",
    "RelationshipEvidence", "runtime_unknown", "MCP", "JSON", "PROV-O", "HMAC-SHA256", "MVP",
)

LEGAL_TRANSLATION_MARKER = "<!-- informational-translation; english-authoritative -->"

ROOT_DOCUMENTS = (
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "PRIVACY.md",
    "SECURITY.md",
    "SUBMISSION.md",
    "SUPPORT.md",
    "TERMS.md",
    "THREAT_MODEL.md",
    "TRADEMARKS.md",
    "THIRD_PARTY_NOTICES.md",
    "NOTICE",
)
REFERENCE_DOCUMENTS = (
    "data-boundaries.md",
    "lineage-model.md",
    "local-llm.md",
    "local-mcp.md",
    "ontology-model.md",
)
LEGAL_DOCUMENTS = (
    "PRIVACY.md",
    "TERMS.md",
    "TRADEMARKS.md",
    "THIRD_PARTY_NOTICES.md",
    "NOTICE",
)
VENDOR_LICENSE_STEMS = (
    "cytoscape-mit",
    "elkjs-epl-2.0",
    "web-worker-apache-2.0",
)


class DocumentationValidationError(ValueError):
    """Raised when the multilingual documentation set is not publishable."""


def _fail(message: str) -> None:
    raise DocumentationValidationError(message)


def validate_readme_pipeline(content: str, relative: str) -> None:
    """Preserve the five-language MVP diagram's actual artifact paths and scope."""
    diagrams = re.findall(r"```mermaid[ \t]*\n(.*?)\n```", content, flags=re.DOTALL)
    if len(diagrams) != 1:
        _fail(f"README pipeline needs one Mermaid diagram: {relative}")
    lines = [line.strip() for line in diagrams[0].splitlines() if line.strip()]
    if not lines or lines.pop(0) != "flowchart TB":
        _fail(f"README pipeline layout is incomplete: {relative}")
    nodes: dict[str, str] = {}
    edges: set[tuple[str, str, str]] = set()
    for line in lines:
        node = re.fullmatch(r'([a-z]+)\["([^"\n]+)"\]', line)
        edge = re.fullmatch(r"([a-z]+) -->\s*(?:\|([^|]+)\|\s*)?([a-z]+)", line)
        if node and node[1] not in nodes:
            nodes[node[1]] = node[2]
        elif edge:
            value = (edge[1], edge[3], edge[2] or "")
            if value in edges:
                _fail(f"README pipeline duplicates a path: {relative}")
            edges.add(value)
        else:
            _fail(f"README pipeline contains an unsupported step: {relative}")
    if set(nodes) != set(PIPELINE_LABEL_TOKENS):
        _fail(f"README pipeline needs the ten supported stages: {relative}")
    for name, tokens in PIPELINE_LABEL_TOKENS.items():
        if any(token not in nodes[name] for token in tokens):
            _fail(f"README pipeline stage labels are incomplete: {relative}: {name}")
    if re.search(r"RDF|Turtle|SPARQL|\.ttl\b", nodes["mcp"], flags=re.IGNORECASE):
        _fail(f"README pipeline must describe MCP JSON/JSONL reads: {relative}")
    if edges != PIPELINE_EDGES:
        _fail(f"README pipeline artifact paths are incomplete: {relative}")


def validate_provenance_schema(root: Path) -> None:
    """Check the known record/entity versus build/activity vocabulary boundary.

    This bounded declaration check is not an RDF parser or PROV certification.
    """
    content = _read_regular_utf8(root, "skills/manage-code-ontology/references/provenance-schema.ttl")
    blocks = {}
    for block in content.split("\n\n"):
        match = re.match(r"coc:([A-Za-z]+) a (rdfs:Class|rdf:Property)\s*;", block)
        if match:
            blocks[match[1]] = block
    for name, superclass in (("LineageRecord", "Entity"), ("SnapshotBuild", "Activity"),
                             ("OntologySnapshot", "Entity"), ("ScopedSource", "Entity")):
        if not re.search(r"rdfs:subClassOf\s+prov:" + superclass + r"\s*;", blocks.get(name, "")):
            _fail("Provenance schema entity/activity classes are inconsistent.")
    record_fields = ("eventKind", "evidenceType", "recordedAt", "subject", "snapshotId",
                     "previousSnapshotId", "repositoryRevision", "describesBuild")
    for name in record_fields:
        block = blocks.get(name, "")
        if not re.search(r"rdfs:domain\s+coc:LineageRecord\s*;", block) or "rdfs:domain prov:Activity" in block:
            _fail("Provenance schema must keep journal records separate from activities.")


def document_families() -> tuple[tuple[str, str], ...]:
    """Return English source paths and their locale-path templates."""

    families: list[tuple[str, str]] = [
        ("docs/README.md", "docs/{locale}/README.md"),
    ]
    families.extend(
        (
            relative,
            f"docs/{{locale}}/{'NOTICE.md' if relative == 'NOTICE' else Path(relative).name}",
        )
        for relative in ROOT_DOCUMENTS
    )
    families.extend(
        (
            (
                "docs/ARCHITECTURE_AND_ROADMAP.md",
                "docs/{locale}/ARCHITECTURE_AND_ROADMAP.md",
            ),
            (
                "skills/manage-code-ontology/SKILL.md",
                "docs/{locale}/SKILL_GUIDE.md",
            ),
        )
    )
    families.extend(
        (
            f"skills/manage-code-ontology/references/{name}",
            f"docs/{{locale}}/references/{name}",
        )
        for name in REFERENCE_DOCUMENTS
    )
    return tuple(families)


def expected_document_paths() -> tuple[str, ...]:
    """Return every English and localized human-readable document path."""

    paths: list[str] = list(root_readme_paths())
    for english_path, localized_template in document_families():
        paths.append(english_path)
        paths.extend(localized_template.format(locale=locale) for locale in LOCALES)
    paths.extend(FIVE_LANGUAGE_PATHS)
    paths.extend(V090_GUIDE_PATHS)
    paths.extend(NEXT_DESIGN_PATHS)
    paths.extend(PIPELINE_GUIDE_PATHS)
    paths.extend(COVERAGE_GUIDE_PATHS)
    paths.extend(QUALITY_GUIDE_PATHS)
    if len(paths) != len(set(paths)):
        _fail("Internal documentation map contains duplicate paths.")
    return tuple(paths)


def root_readme_paths() -> tuple[str, ...]:
    """Return the canonical README and its complete root-level translations."""

    return ("README.md", *(f"README.{locale}.md" for locale in README_LOCALES))


def legal_translation_paths() -> tuple[str, ...]:
    """Return policy translations that must disclaim English authority."""

    return tuple(
        f"docs/{locale}/{'NOTICE.md' if name == 'NOTICE' else name}"
        for locale in LOCALES
        for name in LEGAL_DOCUMENTS
    )


def _read_regular_utf8(root: Path, relative: str) -> str:
    path = root / relative
    current = root
    for component in Path(relative).parts[:-1]:
        current /= component
        try:
            component_metadata = current.lstat()
        except FileNotFoundError:
            _fail(f"Missing documentation file: {relative}")
        except OSError as exc:
            _fail(f"Documentation path cannot be inspected: {relative}: {exc}")
        if stat.S_ISLNK(component_metadata.st_mode):
            _fail(
                "Documentation path must not traverse a symlink: "
                f"{relative}: {current.relative_to(root).as_posix()}"
            )
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        _fail(f"Missing documentation file: {relative}")
    except OSError as exc:
        _fail(f"Documentation file cannot be inspected: {relative}: {exc}")
    if not stat.S_ISREG(metadata.st_mode):
        _fail(f"Documentation must be a regular non-symlink file: {relative}")
    try:
        # Markdown/Turtle parsing is independent of the host's text-file newline
        # convention. Keep strict UTF-8 validation before normalizing CRLF.
        content = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError as exc:
        _fail(f"Documentation must be valid UTF-8: {relative}: {exc}")
    except OSError as exc:
        _fail(f"Documentation file cannot be read: {relative}: {exc}")
    if not content.strip():
        _fail(f"Documentation must not be empty: {relative}")
    return content


def _has_locale_marker(relative: str) -> bool:
    return any(
        re.search(
            rf"(?:^|[./_-]){re.escape(locale)}(?:$|[./_-])",
            relative,
            flags=re.IGNORECASE,
        )
        for locale in ALL_LOCALES
    )


def _validate_no_license_translations(root: Path) -> None:
    ignored_parts = {".git", "dist", "__pycache__"}
    try:
        entries = root.rglob("*")
        for path in entries:
            relative_path = path.relative_to(root)
            if any(part in ignored_parts for part in relative_path.parts):
                continue
            relative = relative_path.as_posix()
            if not _has_locale_marker(relative):
                continue
            name = path.name.casefold()
            is_primary_license = bool(re.match(r"^license(?:[._-]|$)", name))
            is_vendor_license = any(stem in name for stem in VENDOR_LICENSE_STEMS)
            if is_primary_license or is_vendor_license:
                _fail(f"License translations are forbidden: {relative}")
    except OSError as exc:
        _fail(f"Documentation tree cannot be inspected for license translations: {exc}")


def validate_documentation(root: Path = ROOT) -> int:
    """Validate documentation presence, encoding, navigation, and legal markers."""

    root = Path(root)
    documents: dict[str, str] = {}
    readme_paths = set(root_readme_paths())
    for relative in expected_document_paths():
        content = _read_regular_utf8(root, relative)
        navigation_tokens = (
            README_LANGUAGE_NAVIGATION_TOKENS
            if relative in readme_paths or relative in FIVE_LANGUAGE_PATHS
            or relative in LINEAGE_REFERENCE_PATHS or relative in ONTOLOGY_REFERENCE_PATHS
            or relative in NEXT_DESIGN_PATHS or relative in PIPELINE_GUIDE_PATHS or relative in COVERAGE_GUIDE_PATHS or relative in QUALITY_GUIDE_PATHS
            else LANGUAGE_NAVIGATION_TOKENS
        )
        missing_tokens = [
            token for token in navigation_tokens if token not in content
        ]
        if missing_tokens:
            _fail(
                f"Documentation language navigation is incomplete: {relative}: "
                f"missing {', '.join(missing_tokens)}"
            )
        if relative in readme_paths:
            validate_readme_pipeline(content, relative)
            if README_LANGUAGE_NAVIGATION not in content:
                _fail(
                    "README language navigation must use the canonical five-language "
                    f"switcher: {relative}"
                )
            missing_parity = [
                token for token in README_PARITY_TOKENS if token not in content
            ]
            if missing_parity:
                _fail(
                    f"README capability parity is incomplete: {relative}: "
                    f"missing {', '.join(missing_parity)}"
                )
        if relative in CORE_GUIDE_PATHS:
            missing_parity = [token for token in CORE_GUIDE_PARITY_TOKENS if token not in content]
            if missing_parity:
                _fail(
                    f"Core workflow parity is incomplete: {relative}: "
                    f"missing {', '.join(missing_parity)}"
                )
        if relative in PRIVACY_GUIDE_PATHS:
            missing_parity = [token for token in PRIVACY_GUIDE_PARITY_TOKENS if token not in content]
            if missing_parity:
                _fail(
                    f"Privacy operations parity is incomplete: {relative}: "
                    f"missing {', '.join(missing_parity)}"
                )
        if relative in LINEAGE_REFERENCE_PATHS or relative in ONTOLOGY_REFERENCE_PATHS:
            required = LINEAGE_PARITY_TOKENS if relative in LINEAGE_REFERENCE_PATHS else ONTOLOGY_PARITY_TOKENS
            if any(token not in content for token in required):
                _fail(f"Model reference boundary parity is incomplete: {relative}")
        documents[relative] = content

    canonical_pipeline_commands = None
    for relative in PIPELINE_GUIDE_PATHS:
        content = documents[relative]
        missing = [token for token in PIPELINE_GUIDE_TOKENS if token not in content]
        if missing:
            _fail(f"Pipeline implementation guide parity is incomplete: {relative}: {', '.join(missing)}")
        commands = re.findall(r"```sh\s*\n(.*?)\n```", content, flags=re.DOTALL)
        if canonical_pipeline_commands is None:
            canonical_pipeline_commands = commands
        elif commands != canonical_pipeline_commands:
            _fail(f"Pipeline command parity is incomplete: {relative}")

    for relative in QUALITY_GUIDE_PATHS:
        missing = [token for token in QUALITY_GUIDE_TOKENS if token not in documents[relative]]
        if missing:
            _fail(f"Quality guide parity incomplete: {relative}: {missing}")

    canonical_examples = None
    canonical_coverage_commands = None
    for relative in COVERAGE_GUIDE_PATHS:
        content = documents[relative]
        missing = [token for token in COVERAGE_GUIDE_TOKENS if token not in content]
        if missing:
            _fail(f"Coverage verification guide parity is incomplete: {relative}: {', '.join(missing)}")
        commands = re.findall(r"```sh\s*\n(.*?)\n```", content, flags=re.DOTALL)
        if canonical_coverage_commands is None:
            canonical_coverage_commands = commands
        elif commands != canonical_coverage_commands:
            _fail(f"Coverage command parity is incomplete: {relative}")
    for relative in NEXT_DESIGN_PATHS:
        content = documents[relative]
        missing = [token for token in NEXT_DESIGN_PARITY_TOKENS if token not in content]
        if missing:
            _fail(f"Future design boundary parity is incomplete: {relative}: missing {', '.join(missing)}")
        if "@@" in content or len(re.findall(r"^```mermaid\s*$", content, re.MULTILINE)) != 2:
            _fail(f"Future design needs two completed Mermaid diagrams: {relative}")
        blocks = re.findall(r"^```json\s*\n(.*?)^```\s*$", content, re.MULTILINE | re.DOTALL)
        try:
            examples = [json.loads(block) for block in blocks]
        except (ValueError, TypeError):
            _fail(f"Future design JSON examples are invalid: {relative}")
        if len(examples) != 2:
            _fail(f"Future design needs request and response JSON examples: {relative}")
        if canonical_examples is None:
            canonical_examples = examples
        elif examples != canonical_examples:
            _fail(f"Future design policy example parity is incomplete: {relative}")

    canonical_fence_count = documents["README.md"].count("```")
    canonical_heading_count = len(
        re.findall(r"^#{1,3} ", documents["README.md"], flags=re.MULTILINE)
    )
    for relative in readme_paths:
        if documents[relative].count("```") != canonical_fence_count:
            _fail(
                "README command-example parity is incomplete: "
                f"{relative}: expected {canonical_fence_count} code fences"
            )
        heading_count = len(
            re.findall(r"^#{1,3} ", documents[relative], flags=re.MULTILINE)
        )
        if heading_count != canonical_heading_count:
            _fail(
                "README section parity is incomplete: "
                f"{relative}: expected {canonical_heading_count} headings"
            )

    for relative in legal_translation_paths():
        if LEGAL_TRANSLATION_MARKER not in documents[relative]:
            _fail(
                "Legal translation must declare the English source authoritative: "
                f"{relative}: missing {LEGAL_TRANSLATION_MARKER}"
            )

    _validate_no_license_translations(root)
    validate_provenance_schema(root)
    return len(documents)


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate multilingual human-readable documentation parity."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=ROOT,
        help="Repository root to validate (defaults to this checkout).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    arguments = _arguments(argv)
    try:
        count = validate_documentation(arguments.root)
    except DocumentationValidationError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print(
        f"PASS: {count} documentation files with five-language READMEs/core guides/"
        "lineage and ontology references; pipeline paths, schema boundary and coverage map validated"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
