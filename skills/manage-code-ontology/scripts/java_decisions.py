"""Closed Java numeric decision grammar for pipeline_policy.

Uses the policy token cursor and typed expression IR. No class loading, call
resolution outside the compilation unit, general strings or implicit coercion.
"""
from __future__ import annotations

import ast
import re
from decimal import Decimal

DECIMAL = re.compile(r"-?(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,12})?")
DOUBLE = re.compile(r"-?(?:0|[1-9][0-9]{0,11})\.[0-9]{1,12}")
SENSITIVE = re.compile(r"password|passwd|secret|credential|private_?key|api_?key|access_?token|authorization|email", re.I)
ROUNDINGS = {"ROUND_" + mode for mode in ("HALF_EVEN", "HALF_UP", "HALF_DOWN", "DOWN", "UP", "FLOOR", "CEILING")}
TYPES = {"BigDecimal": "decimal", "double": "double", "String": "string", "boolean": "bool"}
MODIFIERS = {"private", "public", "protected", "static", "final", "strictfp"}
RESERVED = {"BigDecimal", "String", "RoundingMode"}


class Unsupported(Exception):
    def __init__(self, reason):
        self.reason = reason


def require(ok, reason="unsupported_java_decision"):
    if not ok:
        raise Unsupported(reason)


def accept(reader, token):
    if reader.peek() != token:
        return False
    reader.take()
    return True


def modifiers(reader):
    found = set()
    while reader.peek() in MODIFIERS:
        name = reader.take()[0]
        require(name not in found)
        found.add(name)
    return found


def literal(kind, value):
    return {"op": "literal", "type": kind, "value": value}


def located(reader, start, value):
    return {"op": "java_value", "type": value["type"], "value": value,
            "lineStart": reader.tokens[start][1], "lineEnd": reader.tokens[reader.at - 1][1]}


def decimal_argument(reader):
    token = reader.take()[0]
    require(token.startswith('"') and token.endswith('"') and DECIMAL.fullmatch(token[1:-1]),
            "unsupported_decimal_constructor")
    decimal = Decimal(token[1:-1])
    return literal("decimal", format(decimal.copy_abs() if decimal.is_zero() else decimal, "f"))


def number(reader):
    start = reader.at
    if accept(reader, "new"):
        reader.take("BigDecimal")
        reader.take("(")
        value = decimal_argument(reader)
        reader.take(")")
    elif accept(reader, "BigDecimal"):
        reader.take(".")
        token = reader.take()[0]
        require(token in {"ZERO", "ONE", "TEN"})
        value = literal("decimal", {"ZERO": "0", "ONE": "1", "TEN": "10"}[token])
    else:
        token = ("-" if accept(reader, "-") else "") + reader.take()[0]
        token = token[:-1] if token.endswith(("d", "D")) else token
        require(DOUBLE.fullmatch(token))
        value = literal("double", token)
    return located(reader, start, value)


def choice(condition, yes, no):
    require(condition["type"] == "bool" and yes["type"] == no["type"] and yes["type"] in {"decimal", "double"})
    return {"op": "java_select", "type": yes["type"], "condition": condition, "then": yes, "else": no}


def match(selector, label, operator="eq"):
    return {"op": "compare", "type": "bool", "operator": operator,
            "left": selector, "right": literal(selector["type"], label)}


def table(selector, rows, default, domain):
    require(rows and len(rows) <= 32)
    if default is None:
        require(domain and set(rows) == set(domain), "non_exhaustive_java_decision")
        default = rows.pop(next(reversed(rows)))
    for label, value in reversed(list(rows.items())):
        default = choice(match(selector, label), value, default)
    return default


def enum_declaration(reader, name):
    """Plain enum, or a single final numeric field initialized bijectively."""
    rows = {}
    string_arguments = set()
    while reader.peek() and reader.peek() != ";":
        label = reader.identifier()
        require(label not in rows and len(rows) < 32 and not SENSITIVE.search(label))
        value = None
        if accept(reader, "("):
            if reader.peek().startswith('"'):
                string_arguments.add(label)
                value = located(reader, reader.at, decimal_argument(reader))
            else:
                value = number(reader)
            reader.take(")")
        rows[label] = value
        if not accept(reader, ","):
            break
    require(rows)
    separator = accept(reader, ";")
    if not reader.peek():
        require(all(value is None for value in rows.values()))
        return list(rows), None
    require(separator)
    start = reader.at
    require(modifiers(reader) in ({"private", "final"}, {"final"}))
    kind = reader.take()[0]
    require(kind in {"BigDecimal", "double"} and all(v and v["type"] == TYPES[kind] for v in rows.values()))
    field = reader.identifier()
    reader.take(";")
    accept(reader, "private")
    reader.take(name)
    reader.take("(")
    accept(reader, "final")
    if string_arguments:
        require(kind == "BigDecimal" and string_arguments == set(rows))
    reader.take("String" if string_arguments else kind)
    argument = reader.identifier()
    reader.take(")")
    reader.take("{")
    reader.take("this")
    reader.take(".")
    reader.take(field)
    reader.take("=")
    if string_arguments:
        for token in ("new", "BigDecimal", "(", argument, ")"):
            reader.take(token)
    else:
        reader.take(argument)
    reader.take(";")
    reader.take("}")
    line = reader.tokens[reader.at][1] if reader.peek() else None
    require(modifiers(reader) <= {"public", "final"})
    reader.take(kind)
    getter = reader.identifier()
    for token in ("(", ")", "{", "return"):
        reader.take(token)
    if accept(reader, "this"):
        reader.take(".")
    reader.take(field)
    reader.take(";")
    end = reader.take("}")[1]
    require(not reader.peek() and not any(SENSITIVE.search(t) for t, _ in reader.tokens[start:]))
    return list(rows), (getter, rows, line, end)


def function(name, start, end, compiled):
    node = ast.FunctionDef(name=name, args=ast.arguments(posonlyargs=[], args=[], kwonlyargs=[], kw_defaults=[], defaults=[]),
                           body=[], decorator_list=[], returns=None, lineno=start, end_lineno=end)
    node.java_decision = compiled
    return node


def enum_parameter(name, domain):
    return {"name": name, "type": "enum", "finiteValues": domain}


def input_node(parameter):
    return {"op": "input", "type": parameter["type"], "name": parameter["name"]}


def compiled(parameters, value):
    return parameters, value["type"], {"op": "return", "value": value}


class Method:
    def __init__(self, header, body, fields, enums):
        self.body = body
        self.enums = enums
        self.env = dict(fields)
        self.selectors = {}
        self.labels = {label for labels, _ in enums.values() for label in labels}
        self.parameters = []
        self.return_type = TYPES[header.take()[0]]
        self.name = header.identifier()
        header.take("(")
        if header.peek() != ")":
            while True:
                accept(header, "final")
                kind = header.take()[0]
                name = header.identifier()
                require(name not in self.env and name not in RESERVED and name not in enums and len(self.parameters) < 16)
                if kind in enums:
                    param = enum_parameter(name, enums[kind][0])
                    self.selectors[name] = kind
                else:
                    require(kind in {"boolean", "BigDecimal", "String"}, "unsupported_type")
                    param = {"name": name, "type": TYPES[kind], "finiteValues": [False, True] if kind == "boolean" else None}
                self.env[name] = input_node(param)
                self.parameters.append(param)
                if not accept(header, ","):
                    break
        header.take(")")
        require(not header.peek())

    def string_label(self, label):
        # Quoted text is opaque. Admit only labels independently present as
        # declared enum identifiers, never arbitrary source string literals.
        require(label.startswith('"') and label.endswith('"') and label[1:-1] in self.labels,
                "unverified_java_label")
        return label[1:-1]

    def expression(self):
        r = self.body
        if accept(r, "("):
            value = self.expression()
            r.take(")")
        elif r.peek() == "switch":
            _, value = self.switch(True)
        elif r.peek() in self.enums:
            kind = r.take()[0]
            r.take(".")
            label = r.identifier()
            require(label in self.enums[kind][0])
            op = r.take()[0]
            require(op in {"==", "!=", "."})
            if op == ".":
                r.take("equals")
                r.take("(")
            name = r.identifier()
            require(self.selectors.get(name) == kind)
            if op == ".":
                r.take(")")
            value = match(self.env[name], label, "ne" if op == "!=" else "eq")
        elif r.peek().startswith('"'):
            label = self.string_label(r.take()[0])
            for token in (".", "equals", "("):
                r.take(token)
            target = self.env.get(r.identifier())
            require(target and target["type"] == "string")
            value = match(target, label)
            r.take(")")
        elif r.peek() in self.env:
            value = self.env[r.take()[0]]
            require(value is not None)
            if value["type"] == "enum":
                kind = self.selectors[value["name"]]
                domain, mapping = self.enums[kind]
                if r.peek() in {"==", "!="}:
                    operator = "eq" if r.take()[0] == "==" else "ne"
                    r.take(kind)
                    r.take(".")
                    label = r.identifier()
                    require(label in domain)
                    value = match(value, label, operator)
                else:
                    r.take(".")
                    if accept(r, "equals"):
                        r.take("(")
                        r.take(kind)
                        r.take(".")
                        label = r.identifier()
                        require(label in domain)
                        r.take(")")
                        value = match(value, label)
                    else:
                        require(mapping is not None)
                        r.take(mapping[0])
                        r.take("(")
                        r.take(")")
                        value = table(value, dict(mapping[1]), None, domain)
            elif value["type"] == "string":
                for token in (".", "equals", "("):
                    r.take(token)
                value = match(value, self.string_label(r.take()[0]))
                r.take(")")
        else:
            value = number(r)
        while accept(r, "."):
            require(value["type"] == "decimal")
            op = r.take()[0]
            r.take("(")
            if op in {"add", "multiply"}:
                right = self.expression()
                require(right["type"] == "decimal")
                value = {"op": "mul" if op == "multiply" else "add", "type": "decimal", "left": value, "right": right}
            elif op == "setScale":
                scale = r.take()[0]
                require(re.fullmatch(r"0|[1-9][0-9]?", scale) and int(scale) <= 28)
                for token in (",", "RoundingMode", "."):
                    r.take(token)
                mode = "ROUND_" + r.take()[0]
                require(mode in ROUNDINGS, "unsupported_rounding")
                quantum = "1" if scale == "0" else "0." + "0" * (int(scale) - 1) + "1"
                value = {"op": "quantize", "type": "decimal", "value": value,
                         "quantum": literal("decimal", quantum), "rounding": mode}
            else:
                raise Unsupported("unresolved_call")
            r.take(")")
        if accept(r, "?"):
            yes = self.expression()
            r.take(":")
            value = choice(value, yes, self.expression())
        return value

    def switch(self, expression):
        r = self.body
        r.take("switch")
        r.take("(")
        name = r.identifier()
        r.take(")")
        r.take("{")
        selector = self.env.get(name)
        require(selector and selector["type"] in {"enum", "string"})
        domain = self.enums[self.selectors[name]][0] if selector["type"] == "enum" else None
        rows = {}
        default = target = None
        while r.peek() != "}":
            require(default is None and len(rows) <= 32)
            label = None
            if not accept(r, "default"):
                r.take("case")
                label = r.identifier() if domain else self.string_label(r.take()[0])
                require((not domain or label in domain) and label not in rows)
            if expression:
                r.take("->")
                value = self.expression()
                r.take(";")
            else:
                r.take(":")
                branch, value = self.statement()
                require(target is None or target == branch)
                target = branch
                if target != "return" and not accept(r, "break"):
                    require(r.peek() == "}", "java_switch_fallthrough")
                elif target != "return":
                    r.take(";")
            if label is None:
                default = value
            else:
                rows[label] = value
        r.take("}")
        return target, table(selector, rows, default, domain)

    def statement(self):
        r = self.body
        if accept(r, "{"):
            result = self.statement()
            r.take("}")
            return result
        if accept(r, "if"):
            r.take("(")
            condition = self.expression()
            r.take(")")
            target, yes = self.statement()
            require(accept(r, "else") or target == "return")
            other, no = self.statement()
            require(other == target)
            return target, choice(condition, yes, no)
        if r.peek() == "switch":
            return self.switch(False)
        target = r.take()[0]
        if target != "return":
            require(target in self.env and self.env[target] is None)
            r.take("=")
        value = self.expression()
        r.take(";")
        return target, value

    def parse(self):
        r = self.body
        while r.peek() in {"BigDecimal", "double", "final"}:
            accept(r, "final")
            kind = r.take()[0]
            require(kind in {"BigDecimal", "double"})
            name = r.identifier()
            require(name not in self.env and name not in self.enums and name not in RESERVED)
            self.env[name] = None
            if accept(r, "="):
                value = self.expression()
                r.take(";")
            else:
                r.take(";")
                target, value = self.statement()
                require(target == name)
            require(value["type"] == TYPES[kind])
            self.env[name] = value
        target, value = self.statement()
        require(target == "return" and not r.peek() and value["type"] == self.return_type)
        return compiled(self.parameters, value)


def java_module(grammar):
    """Collect declarations before compiling methods, regardless of source order."""
    def reader(tokens):
        cursor = type(grammar)(tokens, "Java")
        cursor.syntax_error = "unsupported_java_decision"
        return cursor

    imports, types, enums, classes = set(), set(), {}, []
    bad_binding = False
    while grammar.peek():
        if grammar.peek() in {"package", "import"}:
            directive = grammar.take()[0]
            parts = []
            while grammar.peek() and grammar.peek() != ";":
                value = grammar.take()[0]
                require(re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*|[.*]", value), "unsupported_import")
                parts.append(value)
            grammar.take(";")
            if directive == "import":
                require(parts and all((part == ".") == (index % 2 == 1) for index, part in enumerate(parts))
                        or parts[:1] == ["static"], "unsupported_import")
                path = "".join(parts)
                if ("static" in parts or ("*" in parts and path != "java.math.*") or
                        (parts[-1:] and parts[-1] in RESERVED and path not in
                         {"java.lang.String", "java.math.BigDecimal", "java.math.RoundingMode"})):
                    bad_binding = True
                imports.add(path)
            continue
        if accept(grammar, "@"):
            grammar.identifier()
            if grammar.peek() == "(":
                grammar.balanced("(", ")")
            grammar.issues.add("java_annotation_semantics_unresolved")
            continue
        accept(grammar, "abstract")
        modifiers(grammar)
        accept(grammar, "abstract")
        kind = grammar.take()[0]
        require(kind in {"class", "enum"}, "unsupported_class_boundary")
        name = grammar.identifier()
        require(name not in types, "ambiguous_java_type")
        types.add(name)
        body, _, _ = grammar.balanced()
        if kind == "enum":
            enums[name] = body
        else:
            classes.append((name, body))

    def check_bindings(tokens):
        names = set(t for t, _ in tokens)
        require(not bad_binding and not types & RESERVED and not any(SENSITIVE.search(t) for t in names),
                "unverified_java_binding")
        for kind in ("BigDecimal", "RoundingMode"):
            if kind in names:
                # Match the semantic extractor's explicit-import requirement
                # before interpreting quoted constructor arguments.
                require("java.math." + kind in imports, "unverified_java_binding")

    def parse_enum(name, tokens):
        try:
            check_bindings(tokens)
            require(len(tokens) <= 768 and not SENSITIVE.search(name) and name not in RESERVED and not any(i.endswith("." + name) for i in imports))
            return enum_declaration(reader(tokens), name)
        except Unsupported:
            grammar.issues.add("unsupported_java_enum")
            return None

    def add_getter(owner, parsed):
        labels, mapping = parsed
        if mapping:
            getter, rows, start, end = mapping
            parameter = enum_parameter("variant", labels)
            value = table(input_node(parameter), rows.copy(), None, labels)
            grammar.functions.append(function(owner + "__" + getter, start, end, compiled([parameter], value)))

    declarations = {}
    require(len(enums) <= 64, "ir_budget")
    for name, tokens in enums.items():
        parsed = parse_enum(name, tokens)
        if parsed:
            declarations[name] = parsed
            add_getter(name, parsed)

    for owner, tokens in classes:
        members = reader(tokens)
        fields, local, methods = {}, dict(declarations), []
        valid = not SENSITIVE.search(owner) and len(local) <= 64
        while members.peek():
            header = []
            start = members.tokens[members.at][1]
            while members.peek() and members.peek() not in {"{", "}", ";"}:
                header.append(members.take())
            if accept(members, ";"):
                try:
                    check_bindings(header)
                    field = reader(header)
                    flags = modifiers(field)
                    require({"static", "final"} <= flags)
                    kind = field.take()[0]
                    require(kind in {"BigDecimal", "double"})
                    name = field.identifier()
                    require(name not in fields and name not in RESERVED and len(fields) < 64)
                    field.take("=")
                    value = number(field)
                    require(not field.peek() and value["type"] == TYPES[kind])
                    fields[name] = value
                except Unsupported:
                    grammar.issues.add("unsupported_class_member")
                    valid = False
                continue
            body, _, end = members.balanced()
            names = [t for t, _ in header]
            if "enum" in names:
                nested = reader(header)
                modifiers(nested)
                nested.take("enum")
                name = nested.identifier()
                require(not nested.peek() and name not in types and name not in local, "ambiguous_java_type")
                parsed = parse_enum(name, body)
                if parsed and len(local) < 64 and not SENSITIVE.search(owner):
                    local[name] = parsed
                    add_getter(owner + "__" + name, parsed)
                else:
                    valid = False
            elif "(" in names and not {"class", "interface", "@"}.intersection(names):
                methods.append((header, body, start, end))
            else:
                grammar.issues.add("unsupported_class_member")
                valid = False
        for header, body, start, end in methods:
            prefix = reader(header)
            modifiers(prefix)
            if prefix.peek() not in {"BigDecimal", "double"}:
                grammar.function(header, body, start, end, owner)
                # Preserve overload ambiguity even if a sibling has an unsupported signature.
                if hasattr(grammar.functions[-1], "_policy_processing_reason"):
                    opening = next((i for i, token in enumerate(header) if token[0] == "("), 0)
                    if opening:
                        grammar.functions[-1].name = owner + "__" + header[opening - 1][0]
                continue
            name = owner + "__" + header[prefix.at + 1][0] if prefix.at + 1 < len(header) else ""
            try:
                require(valid and not fields.keys() & local.keys(), "unverified_java_binding")
                require(len(header) + len(body) <= 768, "ir_budget")
                check_bindings(header + body)
                method = Method(prefix, reader(body), fields, local)
                grammar.functions.append(function(owner + "__" + method.name, start, end, method.parse()))
            except (Unsupported, RecursionError) as error:
                reason = error.reason if isinstance(error, Unsupported) else "ir_budget"
                grammar.issues.add(reason)
                node = function(name, start, end, None)
                node._policy_processing_reason = reason
                grammar.functions.append(node)


def context(kind):
    return {"precision": 132 if kind == "decimal" else 53,
            "rounding": "explicit_setScale" if kind == "decimal" else "binary64_literal",
            "unit": "unspecified", "currency": None}


def validate(rule, identifier):
    """Check the closed Java IR separately so Python's type system stays closed."""
    kind = rule["returnType"]
    require(kind in {"decimal", "double"} and rule["numericContext"] == context(kind))
    parameters = {p["name"]: p for p in rule["parameters"]}
    for name, param in parameters.items():
        require(identifier(name) and set(param) == {"name", "type", "finiteValues"})
        values = param["finiteValues"]
        if param["type"] == "enum":
            require(isinstance(values, list) and 1 <= len(values) <= 32 and len(set(values)) == len(values)
                    and all(identifier(v) and not SENSITIVE.search(v) for v in values))
        elif param["type"] == "bool":
            require(values == [False, True] and all(type(v) is bool for v in values))
        else:
            require(param["type"] in {"decimal", "string"} and values is None)

    def expression(node, expected):
        require(isinstance(node, dict) and node.get("type") == expected)
        op = node["op"]
        keys = set(node) - {"op", "type"}
        if op == "input":
            require(keys == {"name"} and parameters[node["name"]]["type"] == expected)
        elif op == "java_value":
            require(keys == {"lineStart", "lineEnd", "value"} and expected in {"decimal", "double"})
            require(type(node["lineStart"]) is int and type(node["lineEnd"]) is int and
                    1 <= node["lineStart"] <= node["lineEnd"] <= 10_000_000)
            value = node["value"]
            require(set(value) == {"op", "type", "value"} and value["op"] == "literal" and value["type"] == expected)
            require((DECIMAL if expected == "decimal" else DOUBLE).fullmatch(value["value"]))
        elif op == "compare":
            require(keys == {"operator", "left", "right"} and expected == "bool" and node["operator"] in {"eq", "ne"})
            left, right = node["left"], node["right"]
            require(left["op"] == "input" and left["type"] in {"enum", "string"})
            expression(left, left["type"])
            require(identifier(right["value"]) and right == literal(left["type"], right["value"]))
            if left["type"] == "enum":
                require(right["value"] in parameters[left["name"]]["finiteValues"])
        elif op == "java_select":
            require(keys == {"condition", "then", "else"} and expected in {"decimal", "double"})
            expression(node["condition"], "bool")
            expression(node["then"], expected)
            expression(node["else"], expected)
        elif op in {"add", "mul"}:
            require(keys == {"left", "right"} and expected == "decimal")
            expression(node["left"], expected)
            expression(node["right"], expected)
        elif op == "quantize":
            require(keys == {"value", "quantum", "rounding"} and expected == "decimal" and node["rounding"] in ROUNDINGS)
            quantum = node["quantum"]
            require(quantum == literal("decimal", quantum["value"]) and re.fullmatch(r"1|0\.0{0,27}1", quantum["value"]))
            expression(node["value"], expected)
        else:
            raise Unsupported("invalid_ir")

    program = rule["program"]
    require(set(program) == {"op", "value"} and program["op"] == "return")
    expression(program["value"], kind)
