"""Bounded SQL candidates and MyBatis declarations; never executes or resolves DTDs.

No SQL text, parameter values, OGNL expressions or DTD contents are persisted.
Positions come from the original parser input, including CDATA and entities.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from xml.parsers import expat

_DOLLAR = re.compile(r"\$(?:[A-Za-z_]\w*)?\$")
_ORACLE = re.compile(r"[qQ]'(.)")
_WORD = re.compile(r"[A-Za-z_](?:[A-Za-z0-9_#]|\$(?!\{))*")

# Inert external-subset labels only. These public grammar references are never
# fetched; ENTITY declarations, internal subsets and resolver callbacks remain
# forbidden. A filename or a matching PUBLIC label alone grants no admission.
_EXTERNAL_GRAMMARS = {
    "sqlMap": {"http://ibatis.apache.org/dtd/sql-map-2.dtd", "https://ibatis.apache.org/dtd/sql-map-2.dtd"},
    "beans": {"http://www.springframework.org/dtd/spring-beans-2.0.dtd", "https://www.springframework.org/dtd/spring-beans-2.0.dtd"},
    "suppressions": {"http://checkstyle.org/dtds/suppressions_1_2.dtd", "https://checkstyle.org/dtds/suppressions_1_2.dtd"},
    "taglib": {"http://java.sun.com/dtd/web-jsptaglibrary_1_2.dtd", "https://java.sun.com/dtd/web-jsptaglibrary_1_2.dtd"},
    "mapper": {"http://mybatis.org/dtd/mybatis-3-mapper.dtd", "https://mybatis.org/dtd/mybatis-3-mapper.dtd"},
    "configuration": {"http://mybatis.org/dtd/mybatis-3-config.dtd", "https://mybatis.org/dtd/mybatis-3-config.dtd"},
    "tiles-definitions": {"http://tiles.apache.org/dtds/tiles-config_3_0.dtd", "https://tiles.apache.org/dtds/tiles-config_3_0.dtd"},
    "module": {"http://www.puppycrawl.com/dtds/configuration_1_3.dtd", "https://www.puppycrawl.com/dtds/configuration_1_3.dtd",
               "https://checkstyle.org/dtds/configuration_1_3.dtd", "http://checkstyle.org/dtds/configuration_1_3.dtd"},
}

_PUBLIC_IDS = {
    "sqlMap": "-//ibatis.apache.org//DTD SQL Map 2.0//EN",
    "beans": "-//SPRING//DTD BEAN 2.0//EN",
    "suppressions": "-//Checkstyle//DTD SuppressionFilter Configuration 1.2//EN",
    "mapper": "-//mybatis.org//DTD Mapper 3.0//EN",
    "configuration": "-//mybatis.org//DTD Config 3.0//EN",
    "taglib": "-//Sun Microsystems, Inc.//DTD JSP Tag Library 1.2//EN",
    "tiles-definitions": "-//Apache Software Foundation//DTD Tiles Configuration 3.0//EN",
    "module": "-//Puppy Crawl//DTD Check Configuration 1.3//EN",
}
# Keep the complete authority and path. A URL parser can silently drop an
# empty port, userinfo, query or fragment, incorrectly admitting a near-match.
_HOST_PART = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_DTD_LABEL = re.compile(rf"(https?://{_HOST_PART}(?:[.]{_HOST_PART})*)(/[a-z0-9_./~-]+[.]dtd)",
                        re.ASCII | re.IGNORECASE)
_ENTITY_CANDIDATE = re.compile(rb"&(?!#|amp;|lt;|gt;|quot;|apos;)")


class SqlXmlError(ValueError):
    pass


class UncataloguedDtd(SqlXmlError):
    """Well-formed document with an unsupported inert external reference."""


@dataclass
class XmlNode:
    tag: str
    attrs: dict
    line: int
    end_line: int = 1
    content: list = field(default_factory=list)
    namespace: str = ""


def parse_xml(source, max_nodes=20000, max_depth=100):
    """Accept an explicit catalog of inert, external-only grammar declarations.

    Expat does not fetch external subsets. Parameter entity parsing is NEVER;
    all entity declarations/references that could request external input fail.
    Limits are checked during parsing, before allocating an oversized tree.
    """
    if type(max_nodes) is not int or not 1<=max_nodes<=200000 or type(max_depth) is not int or not 1<=max_depth<=120:
        raise SqlXmlError('xml_budget_invalid')
    parser = expat.ParserCreate(namespace_separator="}")
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    stack, state = [], {"nodes": 0, "doctype": None}

    def forbidden(*args):
        raise SqlXmlError("xml_entity_forbidden")

    def doctype(name, system, public, internal):
        if internal:
            raise SqlXmlError("xml_internal_subset_forbidden")
        match = _DTD_LABEL.fullmatch(system) if system and len(system) <= 2048 else None
        if not match or any(part in {"", ".", ".."} for part in match[2][1:].split("/")):
            raise SqlXmlError("external_xml_declaration_forbidden")
        reference = match[1].lower() + match[2]
        standard = public is None or public == _PUBLIC_IDS.get(name)
        # Preserve the older catalog's inert legacy labels. For newly admitted
        # PUBLIC declarations require both the exact ID and the catalog URL.
        if (reference not in _EXTERNAL_GRAMMARS.get(name, ())
                or (name in {"sqlMap", "beans", "suppressions"} and not standard)):
            state["excluded"] = True
        state["publicIdStandard"] = standard
        state["doctype"] = "mybatis_mapper_3_external_not_loaded" if name == "mapper" else name + "_external_not_loaded"
        state["doctypeRoot"] = name

    def start(tag, attrs):
        state["nodes"] += 1
        if state["nodes"] > max_nodes or len(stack) >= max_depth:
            raise SqlXmlError("xml_budget_exceeded")
        if not stack and state["doctype"] and tag != state["doctypeRoot"]:
            raise SqlXmlError("xml_doctype_root_mismatch")
        node = XmlNode(tag.rsplit("}", 1)[-1], attrs, parser.CurrentLineNumber)
        node.namespace = tag.rsplit("}", 1)[0] if "}" in tag else ""
        if stack:
            stack[-1].content.append(node)
        else:
            state["root"] = node
            if state["doctype"]:
                state["rootByte"] = parser.CurrentByteIndex
        stack.append(node)

    def end(tag):
        stack.pop().end_line = parser.CurrentLineNumber

    def data(value):
        if stack:
            # Expat may split character data at entities/CDATA. Keep each
            # callback's original line instead of searching decoded strings.
            stack[-1].content.append((value, parser.CurrentLineNumber))

    parser.StartDoctypeDeclHandler = doctype
    parser.EntityDeclHandler = forbidden
    parser.UnparsedEntityDeclHandler = forbidden
    parser.ExternalEntityRefHandler = forbidden
    parser.SkippedEntityHandler = forbidden
    parser.StartElementHandler, parser.EndElementHandler = start, end
    parser.CharacterDataHandler = data
    try:
        parser.Parse(source, True)
    except expat.ExpatError:
        raise SqlXmlError("xml_syntax_error") from None
    if state["doctype"]:
        # With an external subset Expat can silently replace undeclared
        # attribute entities with empty strings, bypassing SkippedEntityHandler.
        # Recheck only potential references, without the prolog, after the
        # bounded parse. Comments, CDATA and predefined escapes remain legal.
        wire = source.encode("utf-8") if isinstance(source, str) else source
        offset = state.pop("rootByte")
        if _ENTITY_CANDIDATE.search(wire, offset):
            check = expat.ParserCreate()
            check.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
            check.StartDoctypeDeclHandler = check.ExternalEntityRefHandler = forbidden
            try:
                check.Parse(wire[offset:], True)
            except expat.ExpatError:
                raise SqlXmlError("xml_entity_forbidden") from None
        if state.get("excluded"):
            raise UncataloguedDtd("external_xml_declaration_forbidden")
    return state["root"], {k: v for k, v in state.items() if k != "root"}


@dataclass
class Token:
    kind: str
    value: str
    start: int
    end: int
    line: int


def sql_tokens(text, lines, max_tokens=200000, max_depth=120):
    """Tokenize a conservative SQL subset, retaining quoted identifiers only."""
    tokens, i, size, depth = [], 0, len(text), 0
    while i < size:
        if len(tokens) > max_tokens:
            raise SqlXmlError("sql_token_budget_exceeded")
        start = i
        ch = text[i]
        if ch.isspace():
            i += 1
            continue
        if text.startswith("--", i) or (ch == "#" and not text.startswith("#{", i)):
            end = text.find("\n", i)
            i = size if end < 0 else end
            continue
        if text.startswith("/*", i):
            depth, i = 1, i + 2
            while i < size and depth:
                if text.startswith("/*", i):
                    depth += 1
                    if depth > 100:
                        raise SqlXmlError("sql_comment_depth_exceeded")
                    i += 2
                elif text.startswith("*/", i):
                    depth -= 1
                    i += 2
                else:
                    i += 1
            if depth:
                raise SqlXmlError("unterminated_comment")
            continue
        if text.startswith(("${", "#{"), i):
            end = text.find("}", i + 2)
            if end < 0:
                raise SqlXmlError("sql_placeholder_syntax_error")
            i = end + 1
            tokens.append(Token("dynamic", "dollar_substitution" if ch == "$" else "parameter_binding", start, i, lines[start]))
            continue
        dollar = _DOLLAR.match(text, i) if ch == "$" else None
        oracle = _ORACLE.match(text, i)
        if dollar:
            delim = dollar.group()
            end = text.find(delim, i + len(delim))
            if end < 0:
                raise SqlXmlError("unterminated_literal")
            i = end + len(delim)
            tokens.append(Token("literal", "", start, i, lines[start]))
            continue
        if oracle:
            opener = oracle.group(1)
            closer = {"[": "]", "{": "}", "(": ")", "<": ">"}.get(opener, opener)
            end = text.find(closer + "'", i + 3)
            if end < 0:
                raise SqlXmlError("unterminated_literal")
            i = end + 2
            tokens.append(Token("literal", "", start, i, lines[start]))
            continue
        if ch in "'\"`[":
            closer = "]" if ch == "[" else ch
            i += 1
            value = []
            while i < size:
                if text[i] == closer:
                    if i + 1 < size and text[i + 1] == closer:
                        value.append(closer)
                        i += 2
                        continue
                    i += 1
                    break
                if ch == "'" and text[i] == "\\":
                    i += 2
                else:
                    value.append(text[i])
                    i += 1
            else:
                raise SqlXmlError("unterminated_literal")
            tokens.append(Token("literal" if ch == "'" else "quoted", "" if ch == "'" else "".join(value), start, i, lines[start]))
            continue
        match = _WORD.match(text, i)
        if match:
            i += len(match.group())
            tokens.append(Token("word", match.group(), start, i, lines[start]))
        else:
            i += 1
            if ch == '(':
                depth += 1
                if depth > max_depth:
                    raise SqlXmlError("sql_parenthesis_depth_budget")
            elif ch == ')':
                depth = max(0, depth - 1)
            tokens.append(Token("punct", ch, start, i, lines[start]))
    if len(tokens) > max_tokens:
        raise SqlXmlError("sql_token_budget_exceeded")
    return tokens


def _cte_visibility(tokens, upper):
    """Index complete WITH lists within their enclosing statement or subquery."""
    pairs, bounds, frames = {}, {}, [(None, [])]
    for i, token in enumerate(tokens):
        if upper[i] == "WITH":
            frames[-1][1].append(i)
        if token.kind != "punct":
            continue
        if token.value == "(":
            frames.append((i, []))
        elif token.value == ")" and len(frames) > 1:
            opening, clauses = frames.pop()
            pairs[opening] = i
            bounds.update((clause, i) for clause in clauses)
        elif token.value == ";":
            clauses = frames[-1][1]
            bounds.update((clause, i) for clause in clauses)
            clauses.clear()
    bounds.update((clause, len(tokens)) for clause in frames[0][1])

    starts, ends = {}, {}
    for clause, end in bounds.items():
        j = clause + 1
        recursive = j < end and upper[j] == "RECURSIVE"
        j += recursive
        definitions = []
        while j < end and tokens[j].kind in {"word", "quoted"}:
            name = tokens[j]
            j += 1
            if j in pairs:
                j = pairs[j] + 1  # optional CTE column list
            if j >= end or upper[j] != "AS":
                break
            j += 1
            if upper[j:j+2] == ["NOT", "MATERIALIZED"]:
                j += 2
            elif j < end and upper[j] == "MATERIALIZED":
                j += 1
            if j not in pairs or pairs[j] >= end:
                break
            body = j + 1
            j = pairs[j] + 1
            definitions.append((name, body, j))
            if j < end and tokens[j].kind == "punct" and tokens[j].value == ",":
                j += 1
                continue
            if j < end and upper[j] in {"SELECT", "INSERT", "UPDATE", "DELETE", "MERGE", "VALUES", "TABLE"}:
                # Nonrecursive definitions enter scope after their own body.
                for token, _, following in definitions:
                    key = _cte_name(token)
                    first = definitions[0][1] if recursive else following
                    starts.setdefault(first, []).append(key)
                    ends.setdefault(end, []).append(key)
            break
    return starts, ends


def _cte_name(token):
    return token.value if token.kind == "quoted" else token.value.casefold()


def sql_facts(text, lines, add, subject, *, conditional=False, emit_placeholders=True):
    """Emit lexical relation candidates, never a DB binding or executed SQL."""
    from collections import Counter

    tokens = sql_tokens(text, lines)
    upper = [t.value.upper() if t.kind == "word" else "" for t in tokens]
    cte_starts, cte_ends = _cte_visibility(tokens, upper)
    visible_ctes = Counter()

    def relation(j, allow_columns=False):
        if j >= len(tokens) or tokens[j].kind not in {"word", "quoted"}:
            return None
        first = j
        if upper[j] in {"SELECT", "VALUES", "SET", "ONLY", "LATERAL", "TABLE", "IF"}:
            return None
        parts = [tokens[j].value]
        j += 1
        while j < len(tokens) and tokens[j].value == ".":
            j += 1
            if j >= len(tokens) or tokens[j].kind not in {"word", "quoted"}:
                return None
            parts.append(tokens[j].value)
            j += 1
        if j < len(tokens) and (tokens[j].kind == "dynamic" and tokens[j].start == tokens[j-1].end):
            return None
        if j < len(tokens) and (tokens[j].value == "@" or (tokens[j].value == "(" and not allow_columns)):
            return None  # table-valued functions and remote DB links unresolved
        name = ".".join(parts)
        if len(name) > 512 or any(not p or any(c in p for c in "\r\n${}") for p in parts):
            return None
        return name, first, j

    emitted, declarations, references, sites, unresolved = set(), 0, 0, 0, 0
    relation_sites = []
    parens, from_active = [], {0: False}
    special_from = {"EXTRACT", "SUBSTRING", "TRIM", "OVERLAY", "POSITION"}
    for i, token in enumerate(tokens):
        for name in cte_ends.get(i, ()):
            visible_ctes[name] -= 1
        visible_ctes.update(cte_starts.get(i, ()))
        kw, depth = upper[i], len(parens)
        if token.kind == "dynamic" and emit_placeholders:
            add("assertion", "SQL_UNRESOLVED", token.line, subject=subject, predicate="SQL_UNRESOLVED",
                resolution="unresolved", reason=token.value, limitations=["dynamic_sql_not_evaluated"])
        if token.value == "(":
            parens.append(upper[i-1] if i else "")
            from_active[len(parens)] = False
        elif token.value == ")":
            from_active.pop(depth, None)
            if parens:
                parens.pop()
        elif token.value == ";":
            from_active[depth] = False
        if kw in {"WHERE", "GROUP", "HAVING", "ORDER", "UNION", "EXCEPT", "INTERSECT", "SET", "RETURNING", "CONNECT", "START"}:
            from_active[depth] = False
        if kw == "CREATE":
            j = i + 1
            if upper[j:j+2] == ["OR", "REPLACE"]:
                j += 2
            while j < len(tokens) and upper[j] in {"GLOBAL", "LOCAL", "TEMP", "TEMPORARY", "MATERIALIZED"}:
                j += 1
            if j < len(tokens) and upper[j] in {"TABLE", "VIEW"}:
                kind, j = upper[j].lower(), j + 1
                if upper[j:j+3] == ["IF", "NOT", "EXISTS"]:
                    j += 3
                result = relation(j, allow_columns=True)
                if result:
                    name, first, _ = result
                    add("symbol", name, tokens[first].line, type="SqlRelation", qualifiedName=name, relationKind=kind,
                        resolution="declared", limitations=["sql_declaration_not_database_presence"])
                    declarations += 1
        ref = kw in {"FROM", "JOIN"} and not (parens and parens[-1] in special_from)
        ref = ref or (kw == "UPDATE" and (i == 0 or upper[i-1] not in {"FOR", "KEY", "THEN", "DO"}))
        ref = ref or (kw == "INTO" and i > 0 and upper[i-1] in {"INSERT", "MERGE", "ALL", "FIRST"})
        ref = ref or (kw == "TABLE" and i > 0 and upper[i-1] in {"TRUNCATE", "ALTER", "DROP"})
        if kw == "FROM" and ref:
            from_active[depth] = True
        ref = ref or (token.value == "," and from_active.get(depth, False))
        if ref:
            sites += 1
            result = relation(i + 1, allow_columns=kw == "INTO")
            if result:
                name, first, end = result
                if first not in emitted:
                    emitted.add(first)
                    read_site = kw in {"FROM", "JOIN"} or token.value == ","
                    write_target = kw == "FROM" and i > 0 and upper[i - 1] == "DELETE"
                    cte = (read_site and not write_target and end == first + 1
                           and visible_ctes[_cte_name(tokens[first])] > 0)
                    add("assertion", "SQL_REFERENCES", tokens[first].line, subject=subject, predicate="SQL_REFERENCES",
                        targetName=name, resolution="static_candidate", basis="lexical_candidate", conditional=conditional,
                        relationKind="cte_or_relation_candidate" if cte else "relation_candidate",
                        limitations=["static_reference_not_execution_or_db_binding", "sql_scope_dialect_alias_resolution_incomplete"])
                    references += 1
                    relation_sites.append((None if cte else name, first, end))
            else:
                unresolved += 1
                add("assertion", "SQL_UNRESOLVED", token.line, subject=subject, predicate="SQL_UNRESOLVED",
                    resolution="unresolved", reason="nonliteral_or_unsupported_relation_site",
                    limitations=["subqueries_functions_dynamic_and_dialect_syntax_not_bound"])
    from pipeline_sql_columns import column_candidates
    from pipeline_sql_predicates import predicate_candidates
    columns = column_candidates(tokens, relation_sites, add, subject, conditional=conditional)
    predicates = predicate_candidates(tokens, add, subject, conditional=conditional)
    return {"declarations": declarations, "referenceCandidates": references, **columns, **predicates,
            "lexicalReferenceSites": sites, "unresolvedReferenceSites": unresolved,
            "semanticComplete": False}


def source_lines(text, start=1):
    line, result = start, []
    for char in text:
        result.append(line)
        line += char == "\n"
    return result


_NAME = re.compile(r"^[\w$]+(?:[./:-][\w$@-]+)*$")
_DYNAMIC = {"if", "choose", "when", "otherwise", "foreach", "bind", "trim", "where", "set"}
_DECLARATIONS = {"select", "insert", "update", "delete", "resultMap", "sql"}


def valid_name(value):
    return len(value) <= 512 and bool(_NAME.fullmatch(value))


def xml_facts(source, add, file_id, max_nodes):
    root, parsed = parse_xml(source, max_nodes)
    coverage = {"parseSucceeded": True, "xmlNodes": parsed["nodes"], "doctype": parsed["doctype"],
                "doctypePublicIdStandard": parsed.get("publicIdStandard"),
                "isMapper": root.tag == "mapper", "declarationsDetected": 0, "declarationsExtracted": 0,
                "declarationsOmitted": 0, "includeReferences": 0, "staticSqlReferenceCandidates": 0,
                "dynamicBoundaries": 0, "omissionReasons": {}, "semanticComplete": False}
    coverage.update(staticSqlColumnCandidates=0, staticSqlJoinCandidates=0)
    coverage.update(resultMappingDeclarations=0,unresolvedResultMappings=0)
    if root.tag != "mapper":
        if root.tag == "web-app":
            from pipeline_web_xml import web_app_facts
            coverage["webApp"] = web_app_facts(root, add, file_id)
        from pipeline_config_xml import configuration_facts
        config = configuration_facts(root, add, file_id)
        coverage["configuration"] = config
        if root.tag == "sqlMap":
            coverage.update(declarationsDetected=config["declarations"] + config["unresolved"],
                            declarationsExtracted=config["declarations"], declarationsOmitted=config["unresolved"])
            if config["unresolved"]:
                coverage["omissionReasons"]["missing_or_unsupported_id"] = config["unresolved"]
        return coverage
    namespace = root.attrs.get("namespace", "")
    valid_namespace = valid_name(namespace)
    mapper = add("framework", "MyBatisMapper", root.line, framework="MyBatis", operation="mapper",
                 namespace=namespace if valid_namespace else None, resolution="declared" if valid_namespace else "unresolved",
                 javaAssociation="unresolved", limitations=["namespace_not_java_binding", "runtime_unknown"])
    mapper["span"]["lineEnd"] = root.end_line
    local, pending = {}, []

    def boundary(owner, reason, line, end=None):
        row = add("assertion", "MYBATIS_UNRESOLVED", line, subject=owner, predicate="MYBATIS_UNRESOLVED",
                  resolution="unresolved", reason=reason, limitations=["dynamic_sql_not_evaluated"])
        row["span"]["lineEnd"] = end or line
        coverage["dynamicBoundaries"] += 1

    if not valid_namespace:
        boundary(mapper["id"], "missing_or_unsupported_namespace", root.line)
    # Only direct mapper children are statement/resultMap/sql declarations.
    for node in root.content:
        if not isinstance(node, XmlNode):
            continue
        if node.tag not in _DECLARATIONS:
            coverage["omissionReasons"]["unsupported_mapper_child"] = coverage["omissionReasons"].get("unsupported_mapper_child", 0) + 1
            boundary(mapper["id"], "unsupported_mapper_child", node.line, node.end_line)
            continue
        coverage["declarationsDetected"] += 1
        name = node.attrs.get("id", "")
        if not valid_name(name):
            coverage["declarationsOmitted"] += 1
            reasons = coverage["omissionReasons"]
            reasons["missing_or_unsupported_id"] = reasons.get("missing_or_unsupported_id", 0) + 1
            boundary(mapper["id"], "missing_or_unsupported_id", node.line, node.end_line)
            continue
        row = add("framework", name, node.line, framework="MyBatis", operation=node.tag,
                  namespace=namespace if valid_namespace else None, statementId=name,
                  qualifiedName=namespace + "." + name if valid_namespace else name,
                  parent=mapper["id"], resolution="declared", dynamic=False,
                  limitations=["static_mapping_not_execution_or_db_binding"])
        type_pattern=r'[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*'
        type_attributes=(('type','declaredResultType'),) if node.tag=='resultMap' else (('parameterType','declaredParameterType'),('resultType','declaredResultType')) if node.tag in {'select','insert','update','delete'} else ()
        for attribute,field in type_attributes:
            if attribute in node.attrs:
                value=node.attrs[attribute]
                row[field]=value if re.fullmatch(type_pattern,value) else None
        row["span"]["lineEnd"] = node.end_line
        local.setdefault(name, []).append(row)
        pending.append((node, row))
        coverage["declarationsExtracted"] += 1

    def reference(owner, node, attribute, predicate, expected):
        raw = node.attrs.get(attribute, "")
        # resultMap can list multiple IDs; include refid cannot.
        values = raw.split(",") if attribute == "resultMap" else [raw]
        for value in values:
            value = value.strip()
            valid = valid_name(value)
            local_name = value[len(namespace)+1:] if valid_namespace and value.startswith(namespace + ".") else value
            candidates = [r for r in local.get(local_name, []) if r["operation"] in expected] if valid else []
            record = add("assertion", predicate, node.line, subject=owner, predicate=predicate,
                         targetName=value if valid else None, resolution="file_static" if len(candidates) == 1 else "ambiguous" if candidates else "unresolved",
                         limitations=["cross_file_resolution_and_execution_unresolved"])
            if len(candidates) == 1:
                record["object"] = candidates[0]["id"]
            if not valid:
                boundary(owner, "dynamic_or_unsupported_" + attribute, node.line)
            if predicate == "MYBATIS_INCLUDE":
                coverage["includeReferences"] += 1

    for declaration, row in pending:
        sql_enabled = declaration.tag != "resultMap"
        if not sql_enabled:
            mappings=[(declaration,[],row['id'],False,[])]
            while mappings:
                node,prefix,parent,conditional,prefixes=mappings.pop()
                child_prefix=prefix;child_parent=parent;child_prefixes=prefixes
                if node is not declaration and node.tag in {'id','result','association','collection','arg','idArg','discriminator'}:
                    prop=node.attrs.get('property',node.attrs.get('name'))
                    prop_valid=bool(prop and re.fullmatch(type_pattern,prop))
                    column=node.attrs.get('column');column_valid=bool(column and re.fullmatch(r'[A-Za-z_][\w$#]*(?:\.[A-Za-z_][\w$#]*)*',column))
                    path=prefix+prop.split('.') if prefix is not None and prop_valid else None
                    unresolved=bool((prop is not None and not prop_valid) or (column is not None and not column_valid) or prop is None and column is None)
                    record=add('assertion','MYBATIS_RESULT_PROPERTY_CANDIDATE',node.line,subject=row['id'],
                        predicate='MYBATIS_RESULT_PROPERTY_CANDIDATE',mappingParentId=parent,mappingKind=node.tag,
                        columnName=column if column_valid else None,propertyPath=path,columnPrefixes=prefixes,
                        declaredJdbcType=node.attrs.get('jdbcType') if re.fullmatch(r'[A-Za-z_]{1,64}',node.attrs.get('jdbcType','')) else None,
                        declaredJavaType=node.attrs.get('javaType') if re.fullmatch(type_pattern,node.attrs.get('javaType','')) else None,
                        declaredElementType=node.attrs.get('ofType') if node.tag=='collection' and re.fullmatch(type_pattern,node.attrs.get('ofType','')) else None,
                        resolution='unresolved' if unresolved else 'declared_mapping_candidate',conditional=conditional,
                        discriminatorValues='NOT_COLLECTED',physicalSchemaVerified=False,
                        limitations=['result_set_alias_not_physical_database_column','bean_property_type_handlers_and_effective_mapping_unverified'])
                    record['span']['lineEnd']=node.end_line
                    coverage['resultMappingDeclarations']+=1;coverage['unresolvedResultMappings']+=int(unresolved)
                    child_parent=record['id']
                    if node.tag in {'association','collection'}:child_prefix=path
                    if 'columnPrefix' in node.attrs:
                        value=node.attrs['columnPrefix']
                        child_prefixes=(prefixes+[value]) if prefixes is not None and re.fullmatch(r'[A-Za-z_][\w$#]*',value) else None
                for child in reversed(node.content):
                    if isinstance(child,XmlNode):mappings.append((child,child_prefix,child_parent,conditional or child.tag in {'case','discriminator'},child_prefixes))
        if "resultMap" in declaration.attrs:
            reference(row["id"], declaration, "resultMap", "MYBATIS_RESULT_MAP", {"resultMap"})
        stack = [(declaration, False)]
        while stack:
            node, conditional = stack.pop()
            is_dynamic = node.tag in _DYNAMIC
            if is_dynamic:
                row["dynamic"] = True
                boundary(row["id"], "dynamic_element_" + node.tag, node.line, node.end_line)
            if node.tag == "include":
                row["dynamic"] = True
                reference(row["id"], node, "refid", "MYBATIS_INCLUDE", {"sql"})
                boundary(row["id"], "include_expansion_not_performed", node.line, node.end_line)
            if any("${" in value for value in node.attrs.values()):
                row["dynamic"] = True
                boundary(row["id"], "dollar_substitution_in_attribute", node.line)
            if node.tag not in _DYNAMIC | _DECLARATIONS | {"include", "property", "selectKey", "id", "result", "association", "collection", "constructor", "arg", "idArg", "discriminator", "case"}:
                boundary(row["id"], "unsupported_mapper_element", node.line, node.end_line)
            for attribute in ("extends",):
                if node.tag == "resultMap" and attribute in node.attrs:
                    reference(row["id"], node, attribute, "MYBATIS_RESULT_MAP", {"resultMap"})
            # Do not join SQL across XML elements: branches/foreach/include can
            # change tokens. Static text within a branch remains conditional.
            text, lines = [], []

            def flush():
                if not text:
                    return
                combined = "".join(text)
                for match in re.finditer(r"\$\{|#\{", combined):
                    reason = "dollar_substitution" if match.group() == "${" else "parameter_binding"
                    boundary(row["id"], reason, lines[match.start()])
                    if reason == "dollar_substitution":
                        row["dynamic"] = True
                if sql_enabled:
                    try:
                        result = sql_facts(combined, lines, add, row["id"], conditional=conditional or is_dynamic,
                                           emit_placeholders=False)
                        coverage["staticSqlReferenceCandidates"] += result["referenceCandidates"]
                        coverage["staticSqlColumnCandidates"] += result["columnReferenceCandidates"]
                        coverage["staticSqlJoinCandidates"] += result["joinRelationCandidates"]
                    except SqlXmlError as error:
                        # XML parsing success is distinct from SQL extraction.
                        boundary(row["id"], "embedded_" + str(error), lines[0])
                        reasons = coverage["omissionReasons"]
                        reasons[str(error)] = reasons.get(str(error), 0) + 1
                text.clear()
                lines.clear()

            children = []
            for child in node.content:
                if isinstance(child, XmlNode):
                    flush()
                    children.append((child, conditional or is_dynamic))
                else:
                    value, line = child
                    text.append(value)
                    lines.extend(source_lines(value, line))
            flush()
            stack.extend(reversed(children))
    coverage["declarationInventoryComplete"] = coverage["declarationsOmitted"] == 0
    return coverage


def mybatis_java_bindings(facts, lookup, identify):
    """Namespace ↔ one exact Java interface declaration, with both source pins.

    No name-substring, filename or mapper suffix heuristics. No statement-method
    or DB/runtime association is inferred from the namespace match.
    """
    for mapper in facts["records"]:
        if mapper.get("framework") != "MyBatis" or mapper.get("operation") != "mapper":
            continue
        namespace = mapper.get("namespace")
        candidates = lookup(namespace) if namespace else []
        candidates = [r for r in candidates if r.get("language") == "Java" and r.get("type") == "Interface"
                      and r.get("qualifiedName") == namespace]
        record = {k: mapper[k] for k in ("path", "language", "module", "modulePath", "sourceDigest", "ruleVersion", "span", "status")}
        record.update(id=identify(facts["path"], "mybatis-java-namespace", mapper["id"]), kind="assertion",
                      name="MYBATIS_JAVA_NAMESPACE", predicate="MYBATIS_JAVA_NAMESPACE", subject=mapper["id"],
                      targetName=namespace, basis="declared_namespace_exact_source_match",
                      resolution="file_static" if len(candidates) == 1 else "ambiguous" if candidates else "unresolved",
                      limitations=["namespace_match_not_runtime_mapper_registration", "statement_method_overloads_and_db_binding_unresolved"])
        if len(candidates) == 1:
            target = candidates[0]
            record.update(object=target["id"], targetEvidence={k: target[k] for k in ("path", "sourceDigest", "span")})
        yield record
