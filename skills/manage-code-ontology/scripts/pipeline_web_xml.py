"""Source-bound web-app declarations, never a deployed servlet routing graph.

Uses the bounded no-external-input XML tree. Does not open class/JSP/schema
locations, collect parameter values, or evaluate container registration.
"""
from __future__ import annotations

from collections import Counter
import re

from pipeline_sql_xml import XmlNode

WEB_NAMESPACES = frozenset({
    "", "http://java.sun.com/xml/ns/j2ee", "http://java.sun.com/xml/ns/javaee",
    "http://xmlns.jcp.org/xml/ns/javaee", "https://jakarta.ee/xml/ns/jakartaee",
})
DISPATCHERS = frozenset({"REQUEST", "FORWARD", "INCLUDE", "ERROR", "ASYNC"})
_JAVA_NAME = re.compile(r"^[\w$]+(?:\.[\w$]+)*$", re.UNICODE)


def _static_text(value, limit=512):
    return (0 < len(value) <= limit and not any(ord(c) < 32 for c in value)
            and not any(token in value for token in ("${", "#{", "@{", "<", ">")))


def _pattern_type(value):
    if not value:
        return "context_root"
    if not _static_text(value, 2048) or any(c.isspace() for c in value) or any(c in value for c in "?#\\"):
        return None
    if value == "/":
        return "default"
    if value.startswith("/") and value.endswith("/*") and "*" not in value[:-1]:
        return "path"
    if value.startswith("*.") and "/" not in value and "*" not in value[1:] and len(value) > 2:
        return "extension"
    if value.startswith("/") and "*" not in value:
        return "exact"
    return None


def web_app_facts(root, add, file_id):
    """Keep parsing, selected declaration inventory and semantics separate."""
    detected, extracted, omitted, unsupported = Counter(), Counter(), Counter(), Counter()
    resolutions, reasons = Counter(), Counter()
    namespace_ok = root.namespace in WEB_NAMESPACES
    coverage = {"recognized": True, "namespaceSupported": namespace_ok, "semanticComplete": False,
                "parameterValuesCollected": False, "javaClassBindingsResolved": False}

    def emit(operation, name, node, **data):
        row = add("framework", name, node.line, framework="Servlet", operation=operation,
                  resolution="declared", limitations=["descriptor_declaration_not_container_registration_or_execution"], **data)
        row["span"]["lineEnd"] = node.end_line
        return row

    app = emit("web-app", "WebApplication", root, parent=file_id,
               descriptorNamespace=root.namespace if namespace_ok else None,
               descriptorVersion=root.attrs.get("version") if re.fullmatch(r"[0-9]+\.[0-9]+", root.attrs.get("version", "")) else None,
               metadataCompleteDeclared={"true": True, "false": False}.get(root.attrs.get("metadata-complete")))

    def relation(predicate, subject, node, *, object_id=None, resolution="file_static", **data):
        limitations = data.pop("limitations", ["static_descriptor_evidence_not_effective_request_routing"])
        row = add("assertion", predicate, node.line, predicate=predicate, subject=subject,
                  resolution=resolution, limitations=limitations, **data)
        row["span"]["lineEnd"] = node.end_line
        if object_id is not None:
            row["object"] = object_id
        return row

    relation("WEB_DESCRIPTOR", file_id, root, object_id=app["id"])

    def gap(subject, node, reason, category=None):
        reasons[reason] += 1
        if category:
            omitted[category] += 1
        relation("WEB_UNRESOLVED", subject, node, resolution="unresolved", reason=reason)

    def nodes(parent):
        return [n for n in parent.content if isinstance(n, XmlNode)]

    def children(parent, tag):
        return [n for n in nodes(parent) if n.namespace == root.namespace and n.tag == tag]

    def text(node):
        # A scalar containing nested markup is unsupported, never flattened
        # into a forged servlet name, Java class or URL pattern.
        if any(isinstance(n, XmlNode) for n in node.content):
            return None
        return "".join(n[0] for n in node.content).strip()

    def scalar(parent, tag, owner, *, required=False):
        found = children(parent, tag)
        if len(found) != 1:
            if found or required:
                gap(owner, parent, "missing_or_multiple_" + tag)
            return None
        value = text(found[0])
        if value is None or not _static_text(value):
            gap(owner, found[0], "dynamic_empty_or_unsupported_" + tag)
            return None
        return value

    def ignored_children(parent, supported, owner):
        for node in nodes(parent):
            if node.namespace != root.namespace or node.tag not in supported:
                label = node.tag if node.namespace == root.namespace else "foreign_namespace_element"
                unsupported[label] += 1
                # Aggregate counts retain the denominator; one evidence row
                # per unsupported setting preserves its original source span.
                gap(owner, node, "unsupported_web_setting")

    def parameters(parent, owner, tag="init-param"):
        for param in children(parent, tag):
            detected["parameter"] += 1
            name = scalar(param, "param-name", owner, required=True)
            if name is None:
                omitted["parameter"] += 1
                continue
            row = emit(tag, name, param, parent=owner, parameterName=name, valuesCollected=False)
            relation("WEB_PARAMETER_NAME", owner, param, object_id=row["id"])
            extracted["parameter"] += 1
            ignored_children(param, {"param-name", "param-value", "description"}, row["id"])

    if not namespace_ok:
        gap(app["id"], root, "unsupported_web_app_namespace")
        coverage.update(detected={}, extracted={}, omitted={}, unsupportedElements={}, unresolvedReasons=dict(reasons),
                        referenceResolutions={}, supportedInventoryComplete=False)
        return coverage

    local = {"servlet": {}, "filter": {}}
    declarations = {"servlet", "filter", "listener"}
    for node in nodes(root):
        if node.namespace != root.namespace or node.tag not in declarations:
            continue
        kind = node.tag
        detected[kind] += 1
        if kind == "listener":
            name = scalar(node, "listener-class", app["id"], required=True)
        else:
            name = scalar(node, kind + "-name", app["id"], required=True)
        if name is None:
            omitted[kind] += 1
            continue
        row = emit(kind, name, node, parent=app["id"], declaredName=name)
        relation("WEB_DECLARES", app["id"], node, object_id=row["id"])
        extracted[kind] += 1
        if kind in local:
            local[kind].setdefault(name, []).append(row)
        class_tag = kind + "-class"
        classes, jsp = children(node, class_tag), children(node, "jsp-file") if kind == "servlet" else []
        if not classes and not jsp:
            gap(row["id"], node, "missing_component_implementation")
        if len(classes) + len(jsp) > 1:
            gap(row["id"], node, "ambiguous_component_implementation")
        for implementation in classes + jsp:
            detected["implementationReference"] += 1
            value = text(implementation)
            valid = value is not None and _static_text(value)
            if implementation.tag == "jsp-file":
                valid = valid and value.startswith("/")
            else:
                valid = valid and bool(_JAVA_NAME.fullmatch(value)) and all(not part[0].isdigit() for part in value.split("."))
            if not valid:
                gap(row["id"], implementation, "dynamic_or_unsupported_implementation", "implementationReference")
                continue
            relation("WEB_JSP_REFERENCE" if implementation.tag == "jsp-file" else "WEB_CLASS_REFERENCE",
                     row["id"], implementation, resolution="declared_name", targetName=value,
                     limitations=["declared_reference_not_java_source_binding_class_loading_or_execution"])
            extracted["implementationReference"] += 1
        for tag in ("async-supported", "load-on-startup"):
            found = children(node, tag)
            if not found:
                continue
            value = scalar(node, tag, row["id"])
            if tag == "async-supported" and value in {"true", "false"}:
                row["asyncSupportedDeclared"] = value == "true"
            elif tag == "load-on-startup" and value is not None and re.fullmatch(r"-?[0-9]{1,10}", value) and -2147483648 <= int(value) <= 2147483647:
                row["loadOnStartupDeclared"] = int(value)
            else:
                gap(row["id"], node, "unsupported_" + tag)
        parameters(node, row["id"])
        ignored_children(node, {kind + "-name", class_tag, "jsp-file", "init-param", "async-supported", "load-on-startup",
                                "description", "display-name", "icon"}, row["id"])

    def bind(predicate, mapping, target_node, kind):
        detected["namedReference"] += 1
        value = text(target_node)
        valid = value is not None and _static_text(value)
        candidates = local[kind].get(value, []) if valid else []
        resolution = ("file_static" if len(candidates) == 1 else "ambiguous" if candidates else "unresolved")
        if predicate == "WEB_FILTER_SERVLET_TARGET" and value == "*":
            resolution, candidates = "wildcard_unresolved", []
        relation(predicate, mapping["id"], target_node, targetName=value if valid else None,
                 object_id=candidates[0]["id"] if len(candidates) == 1 else None, resolution=resolution)
        resolutions[resolution] += 1
        extracted["namedReference"] += 1
        if resolution != "file_static":
            gap(mapping["id"], target_node, "missing_ambiguous_dynamic_or_wildcard_target")

    order = Counter()
    for node in nodes(root):
        if node.namespace != root.namespace or node.tag not in {"servlet-mapping", "filter-mapping"}:
            continue
        kind = node.tag.split("-", 1)[0]
        order[kind] += 1
        detected[node.tag] += 1
        mapping = emit(node.tag, "ServletMapping" if kind == "servlet" else "FilterMapping", node,
                       parent=app["id"], descriptorOrder=order[kind], runtimeOrderKnown=False)
        relation("WEB_DECLARES", app["id"], node, object_id=mapping["id"])
        extracted[node.tag] += 1
        targets = children(node, kind + "-name")
        if len(targets) == 1:
            bind("WEB_SERVLET_MAPPING" if kind == "servlet" else "WEB_FILTER_MAPPING", mapping, targets[0], kind)
        else:
            gap(mapping["id"], node, "missing_or_multiple_mapping_name")
            detected["namedReference"] += max(1, len(targets))
            omitted["namedReference"] += max(1, len(targets))
        patterns = children(node, "url-pattern")
        servlet_targets = children(node, "servlet-name") if kind == "filter" else []
        if not patterns and not servlet_targets:
            gap(mapping["id"], node, "missing_mapping_target")
        for target in servlet_targets:
            bind("WEB_FILTER_SERVLET_TARGET", mapping, target, "servlet")
        for pattern in patterns:
            detected["url-pattern"] += 1
            value = text(pattern)
            pattern_type = _pattern_type(value) if value is not None else None
            if pattern_type is None:
                gap(mapping["id"], pattern, "dynamic_or_unsupported_url_pattern", "url-pattern")
                continue
            route = emit("url-pattern", value if value else "ContextRootUrlPattern", pattern, parent=mapping["id"],
                         routePattern=value, patternType=pattern_type)
            relation("WEB_URL_PATTERN", mapping["id"], pattern, object_id=route["id"])
            extracted["url-pattern"] += 1
        for dispatcher in children(node, "dispatcher") if kind == "filter" else []:
            detected["dispatcher"] += 1
            value = text(dispatcher)
            if value not in DISPATCHERS:
                gap(mapping["id"], dispatcher, "unsupported_dispatcher", "dispatcher")
                continue
            record = emit("dispatcher", value, dispatcher, parent=mapping["id"], declaredDispatcher=value)
            relation("WEB_DISPATCHER", mapping["id"], dispatcher, object_id=record["id"])
            extracted["dispatcher"] += 1
        supported = {kind + "-name", "url-pattern", "servlet-name", "description"}
        if kind == "filter":
            supported.add("dispatcher")
        ignored_children(node, supported, mapping["id"])
    parameters(root, app["id"], "context-param")
    ignored_children(root, declarations | {"servlet-mapping", "filter-mapping", "context-param", "description", "display-name", "icon"}, app["id"])
    coverage.update(detected=dict(detected), extracted=dict(extracted), omitted=dict(omitted),
                    unsupportedElements=dict(unsupported), unresolvedReasons=dict(reasons),
                    referenceResolutions=dict(resolutions),
                    supportedInventoryComplete=not omitted and all(detected[k] == extracted[k] for k in detected),
                    hasUnsupportedSettings=bool(unsupported), hasUnresolvedEvidence=bool(reasons),
                    namedReferencesResolved=not any(v for k, v in resolutions.items() if k != "file_static"))
    return coverage
