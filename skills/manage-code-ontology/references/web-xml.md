# Servlet deployment descriptors — Enterprise 0.10.0

The XML adapter recognizes a `web-app` root in no namespace, the Sun J2EE/JavaEE
namespaces, the JCP JavaEE namespace and the JakartaEE namespace. It retains
expanded element namespaces: foreign elements cannot forge servlet declarations.
The existing streaming XML parser keeps external inputs disabled. No schemas,
classes, JSP targets or parameter values are read. Other DTDs remain rejected;
this extension does not enable legacy servlet DTD loading or schema validation.

Supported source records:

- servlet/filter names and listener class names, with class/JSP name references;
- servlet-mapping and filter-mapping declarations, linked to a unique matching
  declaration in the same file, preserving declaration order;
- mapping URL-pattern nodes (exact, path, extension, default and context-root
  categories), linked to the mapping and searchable by their declared pattern;
- explicit filter dispatchers and servlet-name targets, including unresolved
  wildcard, missing and ambiguous targets;
- explicit async-supported/load-on-startup values and context/init parameter
  names. Parameter values are never collected.

`WEB_DESCRIPTOR`, `WEB_DECLARES`, `WEB_SERVLET_MAPPING`, `WEB_FILTER_MAPPING`,
`WEB_FILTER_SERVLET_TARGET`, `WEB_URL_PATTERN`, `WEB_DISPATCHER` and
`WEB_PARAMETER_NAME` assertions connect actual record IDs. Class/JSP references
retain the name declared in XML and do not invent a Java-source object binding.
All records retain the original source digest and XML element line range.
Malformed/dynamic scalar values and unsupported URL syntax get source-linked
`WEB_UNRESOLVED` evidence instead of guessed relationships.

`coverage.xml.webApp` separates detected/extracted/omitted supported occurrences,
named-reference resolution, unsupported settings and semantic completeness.
An unsupported setting is counted by tag and gets a source-span evidence row.
For example session/error/security/JSP/MIME settings are not interpreted by this
subset. Supported inventory completeness does not mean all descriptor settings
are analyzed. The adapter helper is included in the pipeline analysis-spec hash,
so changing it invalidates cached file facts even without changing 0.10.0.

Relationships describe the selected descriptor's declarations. They are not the
container's effective request routes or filter chain. No default dispatchers,
classpath resolution, annotation/programmatic registration, web-fragment merge,
security enforcement or successful deployment/execution is inferred. A parsed
descriptor is not proof of schema validity or complete application configuration.

Keep corpus checks and source-linked facts outside source/plugin repositories
in private local storage. Use synthetic descriptors in regressions. Read-only
checks never start the application, connect to a DB or fetch schema locations.
