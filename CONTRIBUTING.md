# Contributing

[English](CONTRIBUTING.md) | [한국어](https://github.com/battle-doll/code-ontology-companion/blob/main/docs/ko/CONTRIBUTING.md) | [日本語](https://github.com/battle-doll/code-ontology-companion/blob/main/docs/ja/CONTRIBUTING.md) | [简体中文](https://github.com/battle-doll/code-ontology-companion/blob/main/docs/zh-CN/CONTRIBUTING.md) | [Русский](https://github.com/battle-doll/code-ontology-companion/blob/main/docs/ru/CONTRIBUTING.md)

Contributions must preserve deterministic, local-first, least-privilege defaults.

## Documentation localization

Every change to a human-facing document must update the corresponding English,
Korean, Japanese, Simplified Chinese, and Russian documents in the same change. Run
`python3 scripts/validate_documentation.py` before submitting. Translations of
privacy, terms, trademark, notice, and third-party-notice material are
informational and must retain the shared English-authoritative marker. Do not
translate or replace `LICENSE` or vendored dependency license texts.

Before proposing a change:

```bash
python3 -m unittest discover -s tests -v
python3 scripts/validate_package.py
```

## Version and release record

The Enterprise source version is 0.10.0. Every tracked release change requires a new A.B.C product version and a dated `CHANGELOG.md` entry; A means a different product, B a major change to the same product, and C a partial improvement or correction. Documentation-only maintenance is exempt: regular-file additions/edits to the named root documentation or `docs/**/*.md` may keep the existing version. Only `scripts/validate_version_bump.py` and `tests/test_version_bump.py` may accompany such documentation edits without a bump. Runtime, manifests, executable skills/instructions, non-Markdown files, deletions, symlinks and mode changes remain subject to the version-bump rule. CI compares PRs with their base and main pushes with the previous revision. The pinned historical unpublished 0.9.0 baseline maps to 0.8.2 only; downgrades and rewriting published tags, commit hashes or archives remain forbidden.

Before publishing a release:

1. Synchronize the version in the plugin manifest, runtime constants, SBOM,
   evaluation metadata, release validators, CI artifact paths, tests, and
   current-version documentation.
2. Run the full test suite and package validator on the final source state.
3. Rebuild and validate both deterministic release profiles twice and confirm
   that their bytes and checksums match.
4. Refresh the registered self-ontology from the final committed source state,
   and append declared version-policy and validated release-evidence events to
   its lineage.
5. Create the release tag only after the final commit and required CI checks
   are complete. Never move or replace a published release tag.

Use only synthetic fixtures. Do not commit private repositories, third-party
source excerpts, credentials, real-project ontology artifacts, model weights,
or copied proprietary schemas.

Changes that add network access, target execution, package installation,
authentication, telemetry, persistent services, hooks, write-capable MCP,
external databases, or automatic model downloads require a separate design and
updated privacy, security, threat-model, tests, SBOM, and submission review.

By contributing, you represent that you have the right to license the work
under Apache-2.0.

## Publisher identity before public review

Use only the pseudonymous battle-doll publisher identity and a privacy-protected commit email for source and release metadata. GitHub can generate a temporary pull-request merge commit using the account's configured email, independently of the local commit identity. Verify account email privacy before opening a public pull request. A direct branch workflow dispatch validates the candidate without that temporary merge reference. Source, selected Git history and ZIP privacy checks remain required.

## 0.9.0 privacy controls and publication evidence

Configured private HMAC-SHA256 profiles can reject selected identity text in supported generated artifacts and read results without putting real names or personal email values in public source. The profile itself contains a private key and fingerprints and must remain outside protected source/output roots; it is never a public artifact. Missing optional profiles do not establish personal-name protection. Bounded text/encoding checks are not a universal detector for unknown names, arbitrary binary/image metadata or third-party output. POSIX mode checks do not certify Windows ACLs.

Before a public PR, require a fresh trusted verification receipt for the actual GitHub account's email privacy and audit every selected source/provider-generated commit ref. Local git settings, manual claims, test fixtures and HEAD-only checks are not substitutes. Existing provider-retained ref exposure remains unresolved until confirmed removed. Official upload/submission/publication stays HOLD when the public developer identity would expose personal information rather than battle-doll only. The privacy guards do not create an identity-upload feature, a telemetry service, or a separate HTML report.

See the [privacy operations guide](skills/manage-code-ontology/references/privacy-operations.md). Tests, provider verification, upload, submission, approval and publication remain separate evidence states.

[Scope and local installation](docs/ARCHITECTURE_AND_ROADMAP.md#release-0100).
