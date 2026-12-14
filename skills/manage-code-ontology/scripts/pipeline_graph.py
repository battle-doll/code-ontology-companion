"""Bounded, source-free graph traversal over published pipeline snapshots."""
from __future__ import annotations

from collections import deque
from contextlib import nullcontext
import re

import pipeline_acl as acl
import pipeline_store as store
import privacy_guard


_READ = ("read_structure", "read_evidence", "read_policy")
_HISTORY = ("read_structure",)
_MAX_PAGE = 100
_MAX_WORK = 1024
_MAX_BYTES = 16 * 1024 * 1024
_MAX_RESPONSE = 240 * 1024


def _check(workspace, snapshot_id, limit, depth=1, actions=_READ):
    if not isinstance(snapshot_id, str) or not store.SNAPSHOT_RE.fullmatch(snapshot_id):
        raise store.PipelineError("invalid_snapshot_id")
    if type(limit) is not int or not 1 <= limit <= _MAX_PAGE or type(depth) is not int or not 1 <= depth <= 5:
        raise store.PipelineError("graph_budget_invalid")
    acl.authorize_many(workspace, actions, snapshot_id=snapshot_id)


def _result(workspace, snapshot_id, **data):
    result = dict(snapshotId=snapshot_id, sourceAccess="not_read", runtimeStatus="runtime_unknown",
                  completeness="PARTIAL", **data)
    if len(store._json(result)) > _MAX_RESPONSE:
        raise store.PipelineError("graph_response_budget_exceeded")
    privacy_guard.ensure_public_safe(result, context_roots=(workspace,))
    return result


def _path(value):
    if (not isinstance(value, str) or not store.core._portable_relative_path(value)
            or "\\" in value or ":" in value or set(value.split("/")) & {"", ".", ".."}):
        raise store.PipelineError("graph_path_invalid")
    return value


def _summary(reader):
    meta = reader.metadata
    result = {key: meta[key] for key in ("snapshotId", "createdAt", "sourceFingerprint", "analysisSpecId")}
    result["failedFiles"] = meta["coverage"].get("failedFiles")
    git = meta.get("git")
    if isinstance(git, dict):
        commit, branch = git.get("commit"), git.get("branch")
        if isinstance(commit, str) and re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", commit):
            result["git"] = {"commit": commit, "headOnly": True}
            if (isinstance(branch, str) and len(branch) <= 200 and ".." not in branch
                    and all(re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*", part)
                            and not part.endswith((".", ".lock")) for part in branch.split("/"))):
                result["git"]["branch"] = branch
    return result


def _span(record):
    if record["kind"] == "policy_rule":
        return {k: record[k] for k in ("lineStart", "lineEnd")}
    metadata = record.get("metadata", {})
    if "line_start" in metadata and "line_end" in metadata:
        return {"lineStart": metadata["line_start"], "lineEnd": metadata["line_end"]}
    return record.get("declarationSpan", record.get("span"))


def _project(record):
    fields = ("id", "name", "kind", "type", "language")
    return {**{key: record[key] for key in fields if key in record},
            "path": _path(record["path"]), "span": _span(record)}


def _matches(symbol, rule):
    if (symbol.get("type") not in {"Function", "Method"} or symbol["language"] != rule["language"]
            or symbol["sourceDigest"] != rule["sourceDigest"] or symbol["path"] != rule["path"]):
        return False
    name = symbol["name"]
    if symbol["language"] == "Java":
        name = symbol["owner"].rsplit(".", 1)[-1] + "__" + name
    return name == rule["name"] and _span(symbol) == _span(rule)


class _Graph:
    def __init__(self, reader, limit):
        self.reader = reader
        self.limit = limit
        self.work = _MAX_WORK
        self.remaining = _MAX_BYTES
        self.truncated = False
        self.records = {}
        self.files = {}

    def _charge(self, data):
        self.work -= 1
        self.remaining -= len(store._json(data))
        if self.work < 0 or self.remaining < 0:
            raise store.PipelineError("graph_read_budget_exceeded")

    def record(self, rid):
        if rid not in self.records:
            row = self.reader.get_record(rid)
            self._charge(row)
            self.records[rid] = row
        return self.records[rid]

    def _page(self, **selectors):
        page = self.reader.query(**selectors, limit=200)
        rows = page["records"]
        self._charge(rows)
        self.truncated |= page["truncated"]
        return rows, page["truncated"]

    def file(self, path):
        # Never infer a unique declaration from an incomplete candidate page.
        if path not in self.files:
            symbols, partial = self._page(path=path, kind="symbol")
            rules, _ = self._page(path=path, kind="policy_rule")
            bindings = {}
            if not partial:
                for rule in rules:
                    matches = [s for s in symbols if _matches(s, rule)]
                    if len(matches) == 1:
                        bindings[rule["id"]] = matches[0]
            self.files[path] = symbols, rules, bindings, partial
        return self.files[path]

    def anchor(self, rid):
        if not isinstance(rid, str) or not 1 <= len(rid) <= 256:
            raise store.PipelineError("record_selector_invalid")
        record = self.record(rid)
        if not record:
            raise store.PipelineError("graph_record_not_found")
        if record["kind"] == "policy_rule":
            symbol = self.file(record["path"])[2].get(rid)
            if symbol is None:
                raise store.PipelineError("graph_policy_declaration_unavailable")
            return record, symbol
        return record, record

    def _python_alias(self, symbol, target_type):
        # Python call assertions point at file-local ExternalCallable nodes.
        # Only pair a lexical reference with a unique same-file declaration.
        if symbol["language"] != "Python" or symbol.get("type") not in {"Function", "ExternalCallable"}:
            return None
        symbols, _, _, partial = self.file(symbol["path"])
        if partial:
            return None
        matches = [r for r in symbols if r.get("type") == target_type
                   and r.get("qualifiedName") == symbol.get("qualifiedName") and r["sourceDigest"] == symbol["sourceDigest"]]
        return matches[0] if len(matches) == 1 else None

    def _call(self, edge):
        source, target = self.record(edge["subject"]), self.record(edge["object"])
        if not source or not target or source["path"] != edge["path"] or source["sourceDigest"] != edge["sourceDigest"]:
            return None
        if edge.get("language") == "Java" and edge.get("resolution") == "exact" and edge.get("callsiteId"):
            site = self.record(edge["callsiteId"])
            if (site and site["kind"] == "callsite" and site.get("resolution") == "exact"
                    and site["path"] == source["path"] and site["sourceDigest"] == source["sourceDigest"]
                    and site.get("caller") and site["caller"] == source.get("originalSymbolId")
                    and site.get("target") and site["target"] == target.get("originalSymbolId")
                    and source.get("type") == target.get("type") == "Method"):
                return source, target, "exact_static_declaration"
        if (edge.get("language") == "Python" and edge.get("resolution") == "file_static"
                and source["path"] == target["path"] and target.get("type") == "ExternalCallable"
                and any(item.get("rule_id") == "python.call.lexical_resolution"
                        and item.get("basis") == "resolved_static" for item in edge.get("evidence", []))):
            declaration = self._python_alias(target, "Function")
            if declaration:
                return source, declaration, "same_file_lexical"
        return None

    def adjacent(self, symbol, direction, *, calls_only=False):
        selectors = []
        if direction != "out":
            selectors.append(("in", {"object_id": symbol["id"]}))
            if symbol.get("type") == "Function":
                alias = self._python_alias(symbol, "ExternalCallable")
                if alias:
                    selectors.append(("in", {"object_id": alias["id"], "predicate": "CALLS"}))
        if direction != "in":
            selectors.append(("out", {"subject_id": symbol["id"]}))
        for side, selector in selectors:
            if calls_only:
                selector["predicate"] = "CALLS"
            rows, _ = self._page(kind="assertion", **selector)
            for edge in rows:
                if not edge.get("subject") or not edge.get("object") or not edge.get("predicate"):
                    continue
                if edge["predicate"] == "CALLS":
                    pair = self._call(edge)
                    if not pair:
                        continue
                    source, target, basis = pair
                    if (target if side == "in" else source)["id"] != symbol["id"]:
                        continue
                    other = source if side == "in" else target
                else:
                    other = self.record(edge["subject" if side == "in" else "object"])
                    if not other:
                        continue
                    basis = edge.get("resolution") or edge.get("basis")
                yield other, dict(direction=side, predicate=edge["predicate"], assertionId=edge["id"],
                                  basis=basis, path=_path(edge["path"]), span=_span(edge))

    def traverse(self, roots, rules, depth):
        """Multi-source BFS. Every caller is attributed to one shortest static path."""
        queue = deque()
        symbols, policies = {}, {}

        def add(bucket, row, distance, reason, **extra):
            if row["id"] in bucket:
                return False
            if len(bucket) >= self.limit:
                self.truncated = True
                return False
            bucket[row["id"]] = dict(_project(row), depth=distance, basis=reason, **extra)
            return True

        for rule in rules or ():
            add(policies, rule, 0, "changed_file")
        for root in roots:
            if add(symbols, root, 0, "changed_file" if rules is not None else "selected"):
                queue.append((root, 0))
        while queue:
            row, distance = queue.popleft()
            if row.get("type") not in {"Function", "Method"}:
                continue
            _, candidates, bindings, _ = self.file(row["path"])
            for rule in candidates:
                if bindings.get(rule["id"], {}).get("id") == row["id"]:
                    add(policies, rule, distance, "declaration_span", symbolId=row["id"])
            if distance == depth:
                continue
            for caller, via in self.adjacent(row, "in", calls_only=True):
                if caller["id"] in symbols:
                    continue
                if add(symbols, caller, distance + 1, via["basis"], viaId=row["id"], assertionId=via["assertionId"]):
                    queue.append((caller, distance + 1))
                else:
                    break
        return dict(impactedSymbols=list(symbols.values()), impactedPolicies=list(policies.values()),
                    truncated=self.truncated)


def neighbors(workspace, snapshot_id, record_id, *, direction="both", limit=50):
    _check(workspace, snapshot_id, limit)
    if direction not in ("in", "out", "both"):
        raise store.PipelineError("graph_direction_invalid")
    with store.open_reader(workspace, snapshot_id) as reader:
        graph = _Graph(reader, limit)
        record, anchor = graph.anchor(record_id)
        rows = []
        for other, edge in graph.adjacent(anchor, direction):
            if len(rows) == limit:
                graph.truncated = True
                break
            rows.append(dict(edge, record=_project(other)))
        return _result(workspace, snapshot_id, record=_project(record), anchorId=anchor["id"],
                       neighbors=rows, truncated=graph.truncated)


def impact(workspace, snapshot_id, record_id, *, depth=3, limit=50):
    _check(workspace, snapshot_id, limit, depth)
    with store.open_reader(workspace, snapshot_id) as reader:
        graph = _Graph(reader, limit)
        record, anchor = graph.anchor(record_id)
        if anchor["kind"] != "symbol":
            raise store.PipelineError("graph_symbol_required")
        return _result(workspace, snapshot_id, record=_project(record), anchorId=anchor["id"],
                       **graph.traverse([anchor], None, depth))


def _digests(reader):
    data = store._load(reader.directory / "source-manifest.json", store.INVENTORY_JSON_MAX, reader.directory)
    files = data["files"]
    if len(files) > store.MAX_BUDGETS["max_files"] or store._fingerprint(files) != reader.metadata["sourceFingerprint"]:
        raise store.PipelineError("graph_source_manifest_invalid")
    return {_path(path): entry["digest"] for path, entry in files.items()}


def _side(reader, paths, depth, limit):
    graph = _Graph(reader, limit)
    roots, rules = [], []
    for path in paths:
        symbols, policies, _, _ = graph.file(path)
        roots.extend(s for s in symbols if s.get("type") not in {"File", "PipelineRole"}
                     and not s.get("type", "").startswith("External"))
        rules.extend(policies)
    roots.sort(key=lambda row: row.get("type") not in {"Method", "Function"})
    return {**_summary(reader), **graph.traverse(roots, rules, depth)}


def changes(workspace, snapshot_id, base_snapshot_id, *, depth=3, offset=0, limit=50):
    """Compare selected file bytes, including uncommitted edits, never a Git tree diff."""
    _check(workspace, snapshot_id, limit, depth)
    _check(workspace, base_snapshot_id, limit, depth)
    if type(offset) is not int or not 0 <= offset <= 1_000_000:
        raise store.PipelineError("graph_budget_invalid")
    with store.open_reader(workspace, base_snapshot_id) as base, store.open_reader(workspace, snapshot_id) as head:
        old, new = _digests(base), _digests(head)
        changed = sorted(p for p in old.keys() | new.keys() if old.get(p) != new.get(p))
        page = changed[offset:offset+limit]
        following = offset + len(page) if offset + len(page) < len(changed) else None
        rows = [{"path": p, "change": "added" if p not in old else "deleted" if p not in new else "modified"}
                for p in page]
        before = _side(base, [p for p in page if p in old], depth, limit)
        after = _side(head, [p for p in page if p in new], depth, limit)
        return _result(workspace, snapshot_id, baseSnapshotId=base_snapshot_id, changedFiles=rows,
                       changedFileCount=len(changed), offset=offset, nextOffset=following, before=before, after=after,
                       comparisonBasis="selected_file_digests_including_uncommitted_edits",
                       truncated=following is not None or before["truncated"] or after["truncated"])


def history(workspace, snapshot_id, *, offset=0, limit=20):
    """Page backwards from a pin. Only return verified, authorized publications."""
    _check(workspace, snapshot_id, limit, actions=_HISTORY)
    if type(offset) is not int or not 0 <= offset <= 1_000_000:
        raise store.PipelineError("graph_budget_invalid")
    with store.open_reader(workspace, snapshot_id) as pin:
        ledger = store._load(pin.workspace / "ledger.json", 16 * 1024 * 1024, pin.workspace)
        events = ledger["events"]
        ids = []
        for event in events:
            if event["previousSnapshot"] != (ids[-1] if ids else None):
                raise store.PipelineError("graph_history_invalid")
            ids.append(event["snapshotId"])
        if len(set(ids)) != len(ids):
            raise store.PipelineError("graph_history_invalid")
        ids.reverse()
        if snapshot_id not in ids:
            raise store.PipelineError("graph_history_unpublished")
        ids = ids[ids.index(snapshot_id):]
        if pin.metadata["previousSnapshot"] != (ids[1] if len(ids) > 1 else None):
            raise store.PipelineError("graph_history_invalid")
        rows = []
        for index, sid in enumerate(ids[offset:offset+limit], offset):
            _check(workspace, sid, limit, actions=_HISTORY)
            with (nullcontext(pin) if sid == snapshot_id else store.open_reader(workspace, sid)) as reader:
                previous = ids[index + 1] if index + 1 < len(ids) else None
                if reader.metadata["previousSnapshot"] != previous:
                    raise store.PipelineError("graph_history_invalid")
                rows.append(_summary(reader))
        following = offset + len(rows)
        if following < len(ids):
            _check(workspace, ids[following], limit, actions=_HISTORY)
        else:
            following = None
        return _result(workspace, snapshot_id, snapshots=rows, offset=offset,
                       nextOffset=following, truncated=following is not None)
