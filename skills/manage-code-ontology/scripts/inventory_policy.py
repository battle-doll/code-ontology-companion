"""Explicit, operator-selected inventory classifications; never source directives.

The policy contains relative paths and metadata only. Excluded entries remain
in the whole-source denominator. It cannot make a protected/link file readable.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import PurePosixPath

FORMAT = "companion.inventory-policy.v1"
CATEGORIES = frozenset({"generated_ide_catalog", "generated_url_index",
    "third_party_distribution", "agent_configuration", "unrelated_agent_artifact"})


def validate(value):
    if not isinstance(value, dict) or set(value) != {"format", "entries"} or value["format"] != FORMAT:
        raise ValueError("inventory_policy_format_invalid")
    entries = value["entries"]
    if not isinstance(entries, list) or len(entries) > 100000:
        raise ValueError("inventory_policy_budget")
    seen = set()
    for row in entries:
        if not isinstance(row, dict) or set(row) != {"path", "category", "bytes"}:
            raise ValueError("inventory_policy_entry_invalid")
        path = row["path"]
        if (not isinstance(path, str) or not path or len(path) > 2048 or path in seen
                or PurePosixPath(path).is_absolute() or "\\" in path or ":" in path
                or any(p in {"", ".", ".."} for p in path.split("/"))
                or any(ord(c) < 32 for c in path)):
            raise ValueError("inventory_policy_path_invalid")
        if row["category"] not in CATEGORIES or type(row["bytes"]) is not int or row["bytes"] < 0:
            raise ValueError("inventory_policy_classification_invalid")
        seen.add(path)
    return {"format": FORMAT, "entries": sorted(entries, key=lambda r: r["path"])}


def identity(value):
    return hashlib.sha256(json.dumps(validate(value), ensure_ascii=False,
        sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def classifier(value):
    selected = {r["path"]: r for r in validate(value)["entries"]}

    def classify(path, byte_size):
        row = selected.get(path)
        if row is None:
            return None
        if row["bytes"] != byte_size:
            raise ValueError("inventory_policy_source_metadata_changed")
        return "reviewed_" + row["category"]
    return classify
