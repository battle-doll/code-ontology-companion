"""Explicit CLI-only comparison input, never a new source of executable rules."""
from __future__ import annotations

import csv
import hashlib
import io
from pathlib import Path
import re

import pipeline_acl
import pipeline_store as store
import privacy_guard


def read_values(workspace, snapshot_id, filename):
    """Bind a small numeric reference sheet to exact sealed rule IDs."""
    if not store.SNAPSHOT_RE.fullmatch(snapshot_id):
        raise store.PipelineError("reference_snapshot_invalid")
    permissions = ["read_policy", "read_evidence"]
    grant = pipeline_acl.authorize_many(workspace, permissions, snapshot_id)
    path = Path(filename).expanduser().absolute()
    if path.suffix.lower() != ".csv" or ".." in path.parts:
        raise store.PipelineError("reference_file_invalid")
    raw = store._read(path, 256 * 1024, path.parent)
    try:
        rows = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        if next(rows, None) != ["snapshot_id", "rule_id", "value"]:
            raise store.PipelineError("reference_header_invalid")
        values = {}
        with store.open_reader(workspace, snapshot_id) as reader:
            for row in rows:
                if (len(row) != 3 or row[0] != snapshot_id or len(values) >= 100 or row[1] in values
                        or not re.fullmatch(r"policy:[a-f0-9]{32}", row[1])
                        or not re.fullmatch(r"-?(?:0|[1-9][0-9]{0,37})(?:\.[0-9]{1,28})?", row[2])):
                    raise store.PipelineError("reference_row_invalid")
                record = reader.get_record(row[1])
                if not record or record["kind"] != "policy_rule" or record.get("returnType") not in {"decimal", "int", "double"}:
                    raise store.PipelineError("reference_rule_invalid")
                if record["returnType"] == "int" and "." in row[2]:
                    raise store.PipelineError("reference_integer_required")
                values[row[1]] = {"ruleId": row[1], "line": rows.line_num, "value": row[2],
                                  "sourceAssertionIds": record["sourceAssertionIds"]}
    except (csv.Error, UnicodeError):
        raise store.PipelineError("reference_csv_invalid") from None
    if not values or grant != pipeline_acl.authorize_many(workspace, permissions, snapshot_id):
        raise store.PipelineError("reference_empty_or_access_changed")
    result = {"snapshotId": snapshot_id, "basis": "documented_input", "runtimeVerified": False,
              "appliedToRules": False, "csvSha256": hashlib.sha256(raw).hexdigest(), "records": list(values.values())}
    privacy_guard.ensure_public_safe(result, context_roots=(Path(workspace),))
    return result
