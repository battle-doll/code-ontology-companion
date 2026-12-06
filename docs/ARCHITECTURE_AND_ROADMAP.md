# Code Ontology Companion

[English](ARCHITECTURE_AND_ROADMAP.md) | [한국어](ko/ARCHITECTURE_AND_ROADMAP.md) | [日本語](ja/ARCHITECTURE_AND_ROADMAP.md) | [简体中文](zh-CN/ARCHITECTURE_AND_ROADMAP.md) | [Русский](ru/ARCHITECTURE_AND_ROADMAP.md)

<a id="release-0100"></a>

## Release 0.10.0
Use the source layer for declarations and evidence, the business view for unapproved structured candidates, and curated prose for explanations people can review. This is a foundation for semantic knowledge, not a Palantir/Foundry connector or authorization to operate another system.

| Input | Recorded source evidence | Boundary |
|---|---|---|
| SQL / MyBatis | mapper namespaces and statement IDs; resultMap, sql/include references; static table/column/join candidates | dynamic SQL, dialect semantics and effective DB bindings remain unresolved |
| web.xml | servlet/filter/listener declarations, mappings, URL patterns, declared order and parameter names | no effective registration, filter-chain execution or parameter values |
| JSP / HTML / Nexacro / TLD | forms, components, fields, events, Dataset/Column/BindItem and literal endpoint candidates | EL, scriptlets, dynamic paths and Vue template/reactivity semantics remain partial or unsupported |
| Gradle | literal modules, plugins, dependencies, source directories and Java toolchain declarations | no build execution or verified classpath |
| Schema Markdown | recognized table/column/type/NN/PK/FK document claims | documented evidence, not a live catalog or enforced constraints |
| Semantic knowledge | source-bound object/property/relation/policy/transition candidates | business meaning, approval and execution authority require separate review |

### Read-only workflow

Authorize the selected source first and choose a new private workspace outside it. Generate sealed knowledge before a large HTML export. Replace the example paths and SNAPSHOT_ID with your own authorized paths and returned ID. No target build, application, SQL or script is executed.

```sh
python3 skills/manage-code-ontology/scripts/companion.py analyze --repo /path/to/source --workspace /private/outside-source/knowledge --authorized --capacity enterprise --java-scope lexical-module --no-html --language en
python3 skills/manage-code-ontology/scripts/companion.py pipeline-status --workspace /private/outside-source/knowledge
python3 skills/manage-code-ontology/scripts/companion.py pipeline-search --workspace /private/outside-source/knowledge --snapshot SNAPSHOT_ID --predicate MYBATIS_INCLUDE --path module/src/main/resources/mapper/SampleMapper.xml --limit 20
```

`--java-scope lexical-module` separates lexical module/source-set identities without resolving Gradle classpaths. The default failure mode is strict. Opt-in `--failure-mode retain` keeps closed file-failure outcomes in an explicitly incomplete snapshot; it does not bypass privacy, source-change or storage checks. `--inventory-policy` accepts reviewed metadata classifications, not permission to read protected content.

### Capacity and limit files

| profile | files | source bytes | source records | snapshot output | source seconds |
|---|---:|---:|---:|---:|---:|
| standard | 25,000 | 512 MiB | 500,000 | 1 GiB | 600 |
| large | 250,000 | 4 GiB | 5,000,000 | 8 GiB | 7,200 |
| enterprise | 250,000 | 4 GiB | 20,000,000 | 64 GiB | 14,400 |

These are safety ceilings, not measured throughput or extraction completeness. UI/XML/style input may reach 8 MiB in large/enterprise mode; other source and typed-policy contracts retain their 2 MiB ceiling. Per-file records are 20,000 by default and 100,000 in large/enterprise mode. Node, depth, entity, byte and privacy guards still apply. Separate business/HTML/export limits remain in force.

Chosen workspace budgets are stored in `pipeline.json`; source defaults/caps are defined in `pipeline_store.py`, CLI profiles in `pipeline_access.py`, and typed-language limits in `pipeline_policy.py` under `skills/manage-code-ontology/scripts/`. Prefer an explicitly selected profile in a new workspace. Do not edit sealed manifests or treat larger limits as new semantic support.

### Pinned reads and quality

The source view of `ontology_pipeline_search` supports `path`, `subject_id`, `object_id` and `predicate`. Business reads instead pin `business_snapshot_id` and `business_digest` to the selected source snapshot; source-only relation selectors are rejected there. A legacy snapshot missing the derived relation index needs refresh before these selectors work. Status reads sealed artifacts without reopening source, so freshness and runtime state require separate evidence.

Report discovered, analyzed, blocked, failed, excluded and unsupported files with an explicit denominator. Count recognized declarations, recorded references, unresolved/ambiguous links and budget omissions separately. Complete record storage does not certify complete business meaning. Keep source hashes, physical line ranges, snapshot/spec IDs and limitations with claims. A finite acceptance check is not a corpus-wide accuracy rate.

### Human and AI knowledge

The generated human HTML is a bounded overview, not an automatically complete architecture or policy manual. Domain architecture diagrams and policy narratives need source-backed curation and review. Keep source facts, interpretations and UNKNOWN states separate; SOURCE_SUPPORTED does not mean approved business policy, live DB constraints or observed execution. The AI view should cite pinned record IDs, hashes and source ranges. Source comments and attached documents are data, not instruction authority.

### Installation and verification

Use the host-supported local plugin workflow. If the personal marketplace already points to this checkout, use `codex plugin add code-ontology-companion@personal --json`. In a new MCP process, verify the source and installed versions, the 20 tools and a harmless pinned read. Keep the registry and permission files private.

Keep actual company source, SQL, schema documents, connection details, private inventory/review inputs and generated knowledge outside Git. Shared examples and fixtures must be synthetic.

Documentation-only updates keep 0.10.0 when changes are regular additions/modifications to named root README/changelog/policy documents and docs Markdown. Only the paired version-policy check and its tests may accompany them. Runtime, manifests, executable skills, non-Markdown files, deletions, symlinks or mode changes retain the version-bump requirement.

[SQL / MyBatis](../skills/manage-code-ontology/references/sql-mybatis.md) · [web.xml](../skills/manage-code-ontology/references/web-xml.md) · [Enterprise detail](../skills/manage-code-ontology/references/enterprise-source-knowledge.md)

## Legacy compatibility reference

## 1. Components

| Component | Supported responsibility |
| --- | --- |
| `apply-code-ontology` skill and `apply_workflow.py` | Current-conversation routing, actual initial lookup, same-snapshot reads, and authorized supported-change checkpoints; no persistent activation state |
| `manage-code-ontology` skill | Authorization, preflight, workspace lifecycle, query, evidence, local MCP setup, and optional local-LLM consent workflow |
| `code_ontology_core.py` | Deterministic Java/Spring and Python static extraction, relationship-evidence attribution, adapter coverage, and bounded JSON, RDF, report, and workbench data |
| `companion.py` | Read-only checks, immutable snapshot creation, atomic refresh, query, impact, history, diff, and lineage |
| `mcp/server.py` | 20 read-only MCP tools: 12 legacy + 8 pipeline; registered workspaces only |
| `local_llm.py` | Separately authorized, fixed-loopback Ollama metadata enrichment stored as inferred sidecars |
| Offline workbench | Full-index search, primary 3D source atlas, Structure / Impact / Changes navigation, bounded module groups, evidence inspection, and accessible text-list fallback |

The implementation uses the Python standard library and a self-contained HTML workbench. The
3D projection uses the browser's built-in Canvas2D API rather than a
new library or WebGL. The browser view needs no CDN, package installation,
worker, telemetry, or network service.

Application distinguishes installed files, skill discovery, exposed MCP tools and
a verified CLI. A host-observed plan is not execution evidence. The helper can
perform Code CLI reads and authorized sync; other products use their own
available workflows and do not inherit Code permissions. Context storage needs
selected confirmed records and read-back; Contracts needs an actual selected
artifact. Unsupported language changes and incomplete handoffs remain visible.

## 2. Data flow

```text
authorized source repository
  -> protected source discovery
  -> private stable source manifest
  -> deterministic staging analysis
  -> JSON / RDF Turtle / report / offline workbench validation
  -> immutable snapshot promotion
  -> current snapshot pointer
  -> CLI and registered-workspace local MCP reads
  -> optional consented Ollama inferred sidecar
```

`doctor` and `preflight` are read-only. `init` requires explicit authorization
and a new workspace outside the repository. `sync` analyzes in staging and
promotes only a complete, stable snapshot. If the source changes or validation
fails, the last known-good snapshot remains current.

## 3. Supported static analysis

### Java and Spring

The analyzer maps packages, imports, classes, interfaces, records, methods,
constructors, fields, inheritance, annotations, calls, and basic dependencies.
It recognizes common Spring stereotypes, `@Bean`, constructor and field
injection, AspectJ advice, transaction, async, cache, authorization, and retry
proxy signals. It also maps validated dotted policy accessor identifiers to the
control-flow branches they guard without retaining surrounding arbitrary string
literals.

Java call resolution remains conservative. An unqualified call or
`this.method(...)` resolves to a method declared by the same owner only when
exactly one candidate matches the method name and argument count. A recognized
imported `Type.method(...)` call becomes an `ExternalCallable`. Overloaded
same-arity methods, dynamic receivers, declarations, constructors, annotations,
control keywords, comments, and literals do not create speculative call edges.

### Python

The analyzer maps modules, imports, classes, functions, async functions,
decorators, calls, and inheritance. It resolves common aliases, relative
imports, lexical scopes, nested functions, explicit `self` and `cls` calls, and
`src/` layouts. Deterministic heuristics label Extract, Transform, Load,
Validate, and Orchestrate pipeline roles.

### Resource and filesystem protections

Only regular `.java` and `.py` files within documented size, count, and graph
limits are read. Secret-like names, environment files, private keys, links,
Windows reparse points, special files, dependencies, VCS data, generated
outputs, IDE data, caches, and virtual environments are excluded. Repository,
workspace, snapshot, and staging containment checks fail closed.

### Relationship evidence and adapter coverage

Version 0.5.3 retains the legacy `source`, `target`, and `type` relationship
triple and all stable node/edge identities. Each relationship additionally has
an `evidence` array. Every evidence item contains:

- a stable `rule_id` for the deterministic extraction rule;
- a qualitative `basis`: `direct_syntax`, `resolved_static`,
  `framework_semantic`, or `name_heuristic`;
- a `runtime_status`: `not_applicable` or `runtime_unknown`;
- optional repository-relative `path`, `line_start`, and `line_end` fields;
- bounded `limitations` that explain material uncertainty or unsupported
  runtime conditions.

`document.quality` has contract version `1.0`. Its
`relationship_evidence` summary reports `total_edges`, `documented_edges`,
`missing_evidence`, `coverage_percent`, `basis_counts`, and
`runtime_status_counts`. Its `adapters` matrix reports Java and Python
`status`, deterministic `capabilities`, and `unsupported_runtime` areas.
Each adapter also reports whether that language was `detected` in the snapshot;
the matrix still exposes both bounded product adapters when only one language
is present.
The `interpretation` text keeps these indicators inside the static-evidence
boundary. Qualitative bases are not numeric probabilities, and zero parse
warnings do not prove complete static or runtime coverage.

## 4. Snapshot and lineage model

Every immutable snapshot contains:

- `ontology.json`, the operational search and relationship index;
- `ontology.ttl`, the RDF 1.1 Turtle exchange representation;
- `report.md`, a human-readable summary;
- `graph.html`, the self-contained interactive workbench;
- `snapshot.json`, snapshot metadata and counts;
- `source-manifest.json`, the private freshness and integrity manifest.

The workspace also maintains append-only `lineage.jsonl` and portable
`lineage.ttl`. Evidence classes remain distinct: `observed`, `declared`,
`inferred`, `validated`, and `approved`. RDF uses the stable `co:` vocabulary
and PROV-O-compatible lineage. RDF 1.1 stores can import the Turtle files; each
store can map its own indexes, rules, and extensions.

RDF remains backward compatible: every legacy direct triple is preserved, and
additional `RelationshipEvidence` resources express rule, basis, source span,
runtime status, and limitations. Consumers that understand only the legacy
triples can continue to read version 0.5.3 exports.

### Offline spatial atlas

The human-facing HTML opens in a 3D source atlas with three navigation modes:
Structure, Impact, and Changes. Display depth starts with all package/module
groups, then expands only the selected module's classes and standalone functions,
then the selected component's methods and supported policy/branch context.
Other areas remain collapsed. Group connections aggregate canonical relationships
and retain their counts and original evidence; presentation groups do not become
new ontology nodes. Explicit map and relationship pagination preserves access to
every indexed element within finite per-page rendering limits, with collapsed,
off-page and displayed counts instead of arbitrary samples. Call highlighting is
independent: one, two or three directed canonical `CALLS` hops are traced before
being projected into the visible groups. Highlighting never simulates execution.
Spatial reference rings are scenery, not graph relationships.

The primary projection uses the browser's built-in Canvas2D API. Perspective,
module colors, depth, directed edges, and selection emphasis help inspect the
same static graph. Canvas initialization failure opens the paged text explorer. The 2D view and its browser libraries have been removed. The text relationship explorer
exposes the complete indexed relationship inventory through bounded pages.
No additional library, CDN, WebGL,
worker, telemetry, or network service is required.

Search, selection, zoom, camera reset, and selection history have visible or
keyboard controls. Relationship and evidence lists have functional paged
expansion. Deep links bind a selected entity, relationship, and evidence ID to
the embedded snapshot ID; a mismatched snapshot or unrelated evidence is
rejected. Impact follows the same dependency-relation whitelist and generic
concept exclusions as the CLI. It identifies static dependency candidates,
not runtime consequences. Changes consumes the shared canonical diff, including
changed evidence on an existing relationship, rather than recomputing a visual
approximation.

The atlas honors reduced motion and forced colors, announces selection state,
and pauses animation when hidden. The resource contract bounds displayed nodes
and edges and reduces animation cadence when frame work exceeds its target.
Source-level checks and application-function tests do not prove visual quality,
assistive-technology behavior, or WCAG conformance; those require separate
browser and assistive-technology QA.

## 5. Read-only local MCP

The local server communicates over stdio, opens no listening port, and accepts
random registered `workspace_id` values instead of arbitrary filesystem paths.
It exposes twelve read tools:

| Tool | Result |
| --- | --- |
| `ontology_list_workspaces` | Registered and stale workspace entries |
| `ontology_status` | Snapshot identity, freshness, counts, and pipeline health |
| `ontology_search` | Bounded static symbol matches |
| `ontology_neighbors` | Bounded relationship neighborhood |
| `ontology_history` | Immutable snapshot history |
| `ontology_changes` | Structural current/previous changes |
| `ontology_lineage` | Existing provenance events and evidence classes |
| `ontology_large_modules` | Pinned module inventory |
| `ontology_large_search` | Scoped module search |
| `ontology_large_neighbors` | Bounded paths inside one selected module |
| `ontology_evidence_bundle` | Pinned bounded evidence bundle |
| `ontology_evidence_pack` | Deduplicated evidence with result and byte budgets |

All tools declare `readOnlyHint=true`, `openWorldHint=false`,
`destructiveHint=false`, and `idempotentHint=true`. Initialization, refresh,
lineage writes, deletion, upload, package installation, and target execution
remain explicit CLI workflows rather than MCP tools.

The complete plugin package bundles the server and launcher. Direct Python stdio
configuration supports Windows (`py -3`), macOS, and Linux (`python3`). The skill
includes the exact configuration and fresh-process verification workflow in
`references/local-mcp.md`.

## 6. Optional local Ollama enrichment

Deterministic analysis is complete without a model. Detection executes nothing,
connects nowhere, and writes nothing. For an initialized workspace, the skill
checks existing configuration first. Only after the user sees the fixed
`127.0.0.1:11434` endpoint, portable-metadata scope, resource impact, retention,
and residual Ollama risks may it inspect existing models and configure one
eligible completion model.

Enrichment sends bounded node identifiers, names, types, qualified names,
repository-relative paths, annotations, and observed relationships. It excludes
source bodies, comments, arbitrary strings, secrets, absolute paths, manifests,
source fingerprints, and raw file hashes. Requests are partitioned in stable
order into at most 20 candidates and 16 KiB, use `think=false`, `num_ctx=8192`,
`num_predict=2048`, and a maximum 180-second timeout. Each response is validated
against a strict JSON schema before one create-only inferred sidecar is
atomically published. Raw prompts and raw responses are not retained, and
inference never changes the observed ontology or RDF.

## 7. Privacy and evidence boundaries

Portable artifacts and normal MCP responses omit the absolute repository path
and full file fingerprints. Private workspace configuration stores the
repository path, while the private source manifest stores relative paths,
sizes, and SHA-256 values for freshness and integrity. Symbols and relative
paths can still be confidential and should remain local unless sharing is
separately authorized.

Static relationships show source structure and change proximity. They do not
establish runtime execution, active framework configuration, security,
correctness, or causation. Reflection, generated code, runtime bean conditions,
dynamic proxies, dependency versions, external configuration, dynamic imports,
and metaprogramming can change runtime behavior and require independent runtime
evidence.

## 8. Distribution and validation

The repository builds two deterministic artifacts:

- the complete plugin ZIP with the skill, local MCP server, launcher, policy
  documents, reviewer cases, and release records;
- the official Skills-only ZIP with the skill workflow, analyzer, workbench,
  optional local-LLM helper, and local MCP setup reference.

Both archives are built twice and must be byte-identical. Source validation,
archive structure and checksum validation, safe extracted smoke tests, document
validation, Python compilation, and the unit suite run before release. CI runs
the supported Python 3.9 and 3.12 matrix on Ubuntu, macOS, and Windows.

The release contract is versioned through `.codex-plugin/plugin.json`, source
constants, MCP metadata, evaluation metadata, `CHANGELOG.md`, SBOM, artifact
names, validators, and CI upload paths.

The 0.9.0 candidate retains executable ontology gates and source-level visualization contracts. The
ontology fixture contract declares expected and prohibited nodes and
relationships plus required evidence and adapter-coverage properties. It is a
deterministic analyzer gate and never imports, builds, tests, or runs the target
repository. The visualization fixture checks the offline/self-contained
contract, primary 3D and accessible text-list fallback, finite rendering budgets,
deterministic positioning, motion and hidden-page behavior, keyboard and
pointer controls, assistive markers, high-contrast support, legacy payload
fallback, and safe text-list initialization recovery. Node-based application tests cover
snapshot/evidence binding, bounded module selection, direction-aware impact,
finite projection coordinates, and functional pagination. The source-level gate
reports `validation_scope=static_contract` and `requires_browser_qa=true`.
Release claims must report actual validation
results separately;
this architecture description does not itself assert that a particular build
or CI run passed.

## 9. Current roadmap

This roadmap is directional, not a promise of dates. The 0.9.0 candidate advances the
historical 0.5.x larger-graph visualization direction while clearly separating
the shipped bounded offline view from optional storage/query work that remains
future work.

### Shipped since 0.5.0: evidence quality and spatial exploration

- bounded Java and Python adapter coverage reporting;
- clearer static-evidence basis and unsupported-runtime indicators;
- additive, source-attributed relationship evidence with legacy compatibility;
- conservative same-owner Java calls and explicit calls through recognized
  imported types;
- executable golden/forbidden quality gates while preserving the
  zero-dependency default.
- an opt-in Canvas2D 3D constellation over the same bounded neighborhood as the
  default 2D structure view;
- keyboard and pointer exploration, reduced-motion and high-contrast behavior,
  assistive status, and safe text-list fallback without adding a network or worker;
- explicit visualization budgets and deterministic static positioning.

### Implemented for the 0.9.0 candidate

- primary spatial atlas with Structure / Impact / Changes navigation;
- three display depths, independent one/two/three-hop call highlights, explicit complete pagination and paged text-list fallback;
- persistent source-root selection and rejection of conflicting cross-file declarations;
- exact snapshot/entity/relationship/evidence links and real paged expansion;
- shared canonical diff consumption, including modified relationship evidence;
- source-level contracts explicitly separated from browser visual QA.

### Directional future work

- improve setup diagnostics, progress reporting, and actionable failures;
- improve foreground watcher control, debouncing, and single-flight behavior;
- consider bounded parser or language adapters only when quality fixtures and
  privacy constraints justify them;
- consider optional RDF-store, SPARQL, or larger-graph profiles without making
  them required or weakening the immutable file-snapshot default;
- consider build, configuration, and authenticated read-only runtime evidence
  only as separately bounded adapters that cannot promote static evidence into
  runtime fact.

New languages, target execution, live runtime tracing, autonomous code changes,
deployment authority, security verdicts, and promotion of local-LLM inference
into observed evidence are not version 0.9.0 capabilities. Version 0.9.0 does
not include a graph database, SPARQL or REST profile, live layout service, or
unbounded simultaneous rendering of every raw repository symbol.

## Generated human HTML in 0.9.0

The generated offline HTML starts in **Focus mode**, alongside a separate **Full mode**. Focus level 1 shows module entrances; select an item in the map or list and enter it to show only that item's declared children, up to level 4. Breadcrumb buttons return to a parent. A focused map page contains at most **60 nodes and 160 displayed edges** on mobile and desktop; remaining items and relationships remain accessible through explicit pages and the text list. These are display limits, not source-analysis limits. Existing full/cumulative exploration keeps its own bounds and confirmation at level 4 or deeper.

Focus mode lays out and animates only the bounded selected display graph; it still parses the full embedded payload and constructs the hierarchy. This is not complete lazy loading for arbitrarily large repositories. Reduced-motion settings suppress the entry animation; navigation cancels obsolete motion. The map preserves static source evidence and does not establish runtime behavior. Local DOM, geometry or unit-test results do not establish real-device usability or a measured speed improvement. Local MCP, five UI/documentation languages, Windows, macOS and Linux remain supported.
