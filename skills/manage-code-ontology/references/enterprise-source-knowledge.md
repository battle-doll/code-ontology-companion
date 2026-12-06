# Enterprise source knowledge (0.10.0)

The pipeline reads authorized source, never executes Gradle, applications, SQL,
scripts, DTDs or instructions found in documents. It does not connect to a business DB.
All examples and regression fixtures are synthetic. Keep actual company source,
schemas, credentials, private inventory plans and generated knowledge outside Git.

| Input | Recorded subset | Explicit boundary |
|---|---|---|
| JSP/JSPF/tag, HTML/HTM | forms, field names, event handler names, local resources and includes | tolerant HTML parsing; scriptlets, EL and mixed script contexts remain unresolved |
| Nexacro XFDL/XADL/XJS | components, Dataset/Column declarations, BindItems, events, literal transaction paths | no rendering, data values or transaction execution |
| TLD | tag/function declarations | exact inert DTD catalog; no downloads or entity expansion |
| JS/TS/Vue scripts | literal fetch/AJAX/transaction path candidates | comments and strings are opaque; interpolated or concatenated paths remain unresolved; Vue template/reactivity semantics are unsupported |
| Gradle/Groovy/Kotlin DSL | literal module/project/plugin/source directory and numeric Java toolchain declarations | no build evaluation, conditional configuration or verified classpath |
| Schema Markdown | exact recognized table/column headings and tabular type/NN/PK/FK claims | DOCUMENT_DECLARED; no defaults, arbitrary prose, live catalog or enforced FK claim |
| SQL/MyBatis | statements, fragments/includes/result maps, nested column/property declarations, parameter/result type candidates, tables, qualified and literal write-column references, equality candidates, opaque predicate tokens | dialect, dynamic SQL, schema identity, values, cardinality and execution remain unresolved |
| Java/Spring | import-bound literal mapping candidates, lexical handlers, literal statement-call candidates | annotations do not prove effective dispatch, view resolution or DB binding |
| Spring/Tiles/WSDL/XSD | selected configuration/contract identifiers and references | values, remote endpoints and runtime behavior are not collected |

`pipeline_store.py` holds the explicit source capacity profiles. Standard source
limits remain 2 MiB; large/enterprise can admit UI/XML/style files up to 8 MiB.
The typed policy compiler in `pipeline_policy.py` still caps Python, Java and
TypeScript source at 2 MiB. Only its unsupported-language metadata path accepts
an explicitly supplied larger source limit, bounded at 8 MiB. This records a
policy omission without pretending to compile the UI language. Original wire
encoding and SHA-256 are checked even on that metadata path. Policy rejection
receipts retain a closed source reason and never publish an incomplete run.

The final source recheck binds every selected original hash and all application
inventory boundaries. Changes confined to already ignored `.git` metadata do
not count as application changes. Coverage retains the initial file denominator
and records both initial and final metadata counts. Other exclusions, linked or
unreadable boundaries, frontiers and source changes still block publication.
Finalization failures carry a bounded phase/code and never mislabel the last
successfully analyzed file. Inventory receipts are read with an explicit 128 MiB
limit so large inventories can be inspected and recovered.

Python graph projection preserves the core's source/target/relation ordering.
Relation names such as `DECLARES` and `CALLS` point to source-bound symbol IDs;
an external callable remains an external source concept, with runtime dispatch
unverified.

Whole-source semantic coverage spans count physical CR/LF/CRLF lines. Vertical
tabs and other non-newline control characters in comments do not create phantom
source lines. Original characters and wire hashes remain unchanged.

Source anchor digests admit generated IR up to JSON depth256, independently of
ordinary business values at depth32. Existing node, string and byte ceilings
remain enforced. A record digest is reused only within one anchor operation;
each later validation reads and hashes the current source again.

Source-name links are separate candidate assertions. Same-module/source-set
matches are preferred; duplicate matches stay ambiguous. A unique route, mapper
or documented column name still does not establish a runtime or DB association.
Each cross-file candidate retains both source identities and raw source digests.
Lexically typed Java receivers can link to selected method declarations by FQN,
method name and argument count as candidates. Duplicate targets stay ambiguous;
overloads, inheritance, accessibility, classpaths and injected instances remain
unverified. These links never become exact `CALLS` assertions.
The source view of `ontology_pipeline_search` accepts bounded `subject_id`,
`object_id`, `predicate` and exact relative `path` selectors. Its sealed relation
index supports incoming/outgoing evidence lookup without reopening source.
The CLI equivalents are `pipeline-search --subject-id`, `--object-id`,
`--predicate` and `--path`. An older snapshot without this derived index reports
an explicit unsupported selector error until refreshed; ordinary reads remain
compatible. These selectors are rejected in the business view rather than ignored.

`analyze --java-scope lexical-module` explicitly separates lexical `src/<set>`
scopes without selecting a Gradle classpath. Duplicate scopes fall back to each
file, preserving every file and recording the fallback. Unresolvable within-file
duplicates remain failures. Default global Java analysis and legacy APIs stay strict.

Default analysis fails closed on a file failure. The opt-in
`--failure-mode retain` publishes an explicitly incomplete snapshot: parser or
fragment failures produce only closed failure metadata, without invalid semantic
proofs. Discovery failures remain in coverage as blocked entries. Integrity,
privacy, changed-source, dependency-finalization and storage failures still abort.
Failed files are never counted as analyzed or as zero-policy files.

`--inventory-policy /private/outside-source.json` accepts only exact relative
paths, reviewed artifact categories and current byte sizes. Excluded entries
remain in the original discovery denominator. Changed metadata blocks a stale
classification. It cannot authorize reading protected files or following links.

Default file size and record ceilings remain 2 MiB / 20,000. Explicit `--capacity
large` permits up to 8 MiB for UI/XML/style parsing and 100,000 records per file,
with 200,000 nodes and unchanged bounded depth/entity protections. Java semantic
and source-review byte contracts retain their 2 MiB ceiling. The whole run is
still bounded by 5 million records, 8 GiB output and 7,200 seconds. These are
safety ceilings, not demonstrated capacity or extraction completeness.
`--capacity enterprise` explicitly selects a ceiling of 20 million records,
64 GiB snapshot output and 14,400 seconds for wide source collections. It keeps
the same file, node, depth, semantic grammar and disclosure limits; standard and
large defaults remain unchanged. Sufficient private disk space must be available.

UTF-8, BOM-marked UTF-16 and selected lossless CP949 decoding preserve raw source
hashes, original newlines and source spans. Byte offsets are computed in the
original wire encoding. Literal/documentation occurrence review currently
requires original UTF-8; transcoding never grants disclosure permission.

Business object/property/relation/policy/transition knowledge uses the existing
business-view review, provenance, conflict and revocation contracts. Structural
and documented schema candidates are unclassified source evidence; business
names, approval, state machines, units and operational policies require explicit
source-backed curation. Neither a parse success nor a sealed snapshot proves
complete business meaning or actual platform behavior.
