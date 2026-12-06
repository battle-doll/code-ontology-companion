# Enterprise SQL / MyBatis — 1.0.0

Streaming Expat parses the original XML input. The exact inert external grammar
catalog includes standard MyBatis mapper/configuration, legacy JSP TLD, Tiles
and Checkstyle references. Nothing is downloaded or DTD-validated. PUBLIC IDs
are labels, not resolver keys. Internal subsets, ENTITY declarations and external
entity access are rejected. Ordinary XML without a DTD remains supported.
Unknown DTD destinations, malformed XML and exceeded source/node/depth budgets
fail closed. Default XML depth is 100 element levels, including the root.

MyBatis facts include namespace; direct select/insert/update/delete/resultMap/sql
IDs; qualified IDs; and original source ranges. Unsupported declaration IDs have
explicit omission counts. Local include/resultMap references bind only one
matching declaration. Cross-file source references are separate candidates;
includes are never expanded into purported execution SQL. Duplicate IDs remain
distinct and ambiguous.

Result-map facts preserve declared column/property paths, nested association
and collection paths, column prefixes and selected type metadata. Discriminator
values are withheld; conditional branches stay conditional. Result columns can
be aliases or expressions, so these facts do not establish physical columns.
Literal parameter/result type names can link to unique selected Java source
types as candidates; aliases, type handlers, properties and effective mappings
remain unverified.

SQL facts contain table/view declarations and static relation candidates;
qualified column references; literal INSERT column lists and UPDATE assignment
targets; and conditional equality candidates. Quoted/schema-qualified names,
common DML and comma joins have a bounded lexical subset. Comments and string
literals cannot forge references. Predicate syntax preserves operators and
identifiers while withholding string and numeric literal values. Truncated
predicate tokens are counted. CTEs, remote links, functions, procedures,
correlated queries and cross-fragment aliases remain partial or unresolved.
No raw statements, connection settings, parameter values or OGNL values are
collected. Joins are never promoted to physical foreign keys or cardinalities.

`if`, `choose`, `when`, `otherwise`, `foreach`, `bind`, `trim`, `where`, `set`,
`${}` and placeholders retain source-linked unresolved boundaries. Text across
XML elements is not joined into invented SQL. Embedded SQL failures have their
own reasons without turning XML parsing success into extraction completeness.

A namespace can link to a unique exactly qualified selected Java interface.
Literal statement-call candidates and lexically typed method candidates remain
distinct from actual mapper registration, classpaths, SQL execution and DB
connections. Derived bindings and relation indexes are rebuilt per snapshot.
All relevant helper hashes participate in cache invalidation.

Inspect `coverage.xml` for parsing, detected/extracted/omitted declarations,
include references, result mappings, static SQL candidates, dynamic boundaries
and omission reasons. `coverage.sql` has separate relation/column/equality and
predicate counts. File parsing, supported declaration inventory, semantic
completeness and runtime observation are separate denominators. A complete
inventory never implies complete business meaning or actual operation.

Before a whole-source build, verify compatibility against read-only bytes.
Retain original SHA-256, line ranges, file outcomes and omission causes in a
private directory outside source and plugin repositories. Tests are synthetic.
See [Enterprise source knowledge](enterprise-source-knowledge.md) for explicit
capacity, scope, encoding and retained-failure modes.

CTE names remain visible as `SQL_REFERENCES` with `relationKind=cte_or_relation_candidate`. The documented-schema linker skips those references. The bounded lexer recognizes complete WITH lists within one statement or subquery, including explicit WITH RECURSIVE and schema-qualified base names. Column aliases that bind to CTEs remain unresolved or ambiguous. This analysis does not evaluate SQL dialects, dynamic fragments or actual schemas. Refresh an existing pipeline workspace to recompute the derived links with the new analysis specification.
