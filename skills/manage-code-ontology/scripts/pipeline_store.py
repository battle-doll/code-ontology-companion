"""Local, bounded SQLite pipeline with immutable, pinned, source-free reads.

One process publishes at a time. A durable receipt coordinates catalog, ledger
and snapshot files; this is recoverable coordination, not a multi-file atomic
transaction. Hashes provide integrity, not authentication against their owner.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import sqlite3
import stat
import time
import uuid
from collections import Counter
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import quote

import code_ontology_core as core
import pipeline_adapters as adapters
import privacy_guard

STORE_VERSION = "pipeline-store-1"
INVENTORY_JSON_MAX = 128 * 1024 * 1024
SNAPSHOT_RE = re.compile(r"ps-[0-9a-f]{32}\Z")
DEFAULT_BUDGETS = {"max_files": 25000, "max_total_bytes": 512 * 1024 * 1024,
                   "max_source_bytes": 2 * 1024 * 1024, "max_records": 500000,
                   "max_file_records": 20000, "max_ast_nodes": 20000, "max_depth": 64,
                   "max_run_seconds": 600, "max_output_bytes": 1024 * 1024 * 1024,
                   "max_policy_rules": 10000, "partition_count": 8, "workers": 1}
MAX_BUDGETS = {**DEFAULT_BUDGETS, "workers": 4, "max_files": 250000, "max_total_bytes": 4 * 1024 ** 3,
               "max_records": 20000000, "max_output_bytes": 64 * 1024 ** 3, "max_run_seconds": 14400,
               "max_ast_nodes": 200000, "max_file_records":100000,"max_source_bytes":8*1024*1024}
SCHEMA = """
CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY,digest TEXT NOT NULL,facts TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,kind TEXT NOT NULL,name TEXT NOT NULL,
 path TEXT NOT NULL,module TEXT NOT NULL,payload TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS records_kind ON records(kind,id);
CREATE INDEX IF NOT EXISTS records_path ON records(path,id);
CREATE INDEX IF NOT EXISTS records_module ON records(module,id);
CREATE TABLE IF NOT EXISTS relationships(record_id TEXT PRIMARY KEY,subject TEXT,object TEXT,predicate TEXT);
CREATE INDEX IF NOT EXISTS relationships_subject ON relationships(subject,record_id);
CREATE INDEX IF NOT EXISTS relationships_object ON relationships(object,record_id);
CREATE INDEX IF NOT EXISTS relationships_predicate ON relationships(predicate,record_id);
CREATE TABLE IF NOT EXISTS domains(id TEXT NOT NULL,domain TEXT NOT NULL,PRIMARY KEY(id,domain));
CREATE INDEX IF NOT EXISTS domain_name ON domains(domain,id);
"""


class PipelineError(RuntimeError):
    pass


class PipelineCancelled(PipelineError):
    pass


def _json(value: Any) -> bytes:
    return adapters.canonical(value)


def _now() -> str:
    import datetime
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _checkpoint(stage: str) -> None:
    """Failure-injection seam; never executes target code."""


def _link(info: os.stat_result) -> bool:
    return core._is_link_like(info)


def _directory(path: str | Path) -> Path:
    p = Path(path).expanduser()
    try:
        info = p.lstat()
        if _link(info) or not stat.S_ISDIR(info.st_mode):
            raise PipelineError("directory_boundary_invalid")
        return p.resolve(strict=True)
    except OSError:
        raise PipelineError("directory_unavailable") from None


def _ancestors(root: Path, path: Path) -> None:
    try:
        relative = path.relative_to(root)
    except ValueError:
        raise PipelineError("path_outside_registered_root") from None
    current = root
    for part in relative.parts[:-1]:
        current /= part
        try:
            info = current.lstat()
        except OSError:
            raise PipelineError("ancestor_unavailable") from None
        if _link(info) or not stat.S_ISDIR(info.st_mode):
            raise PipelineError("linked_ancestor_forbidden")


def _read(path: Path, maximum: int, root: Path | None = None) -> bytes:
    if root is not None:
        _ancestors(root, path)
    try:
        before = path.lstat()
        if _link(before) or not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > maximum:
            raise PipelineError("file_boundary_or_budget_invalid")
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
        with os.fdopen(fd, "rb") as handle:
            opened = os.fstat(handle.fileno())
            if core._stable_file_metadata(before) != core._stable_file_metadata(opened) or not core._same_file(before, opened):
                raise PipelineError("file_changed_before_read")
            result = handle.read(maximum + 1)
            after = os.fstat(handle.fileno())
        current = path.lstat()
        if (len(result) > maximum or not core._same_file(after, current)
                or core._stable_file_metadata(before) != core._stable_file_metadata(after)
                or core._stable_file_metadata(after) != core._stable_file_metadata(current) or _link(current)):
            raise PipelineError("file_changed_during_read")
        if root is not None:
            _ancestors(root, path)
        return result
    except OSError:
        raise PipelineError("file_read_failed") from None


def _load(path: Path, maximum: int = 1024 * 1024, root: Path | None = None) -> dict[str, Any]:
    try:
        value = json.loads(_read(path, maximum, root))
    except (ValueError, UnicodeError, RecursionError):
        raise PipelineError("invalid_json_artifact") from None
    if not isinstance(value, dict):
        raise PipelineError("invalid_json_shape")
    return value


def _sync_dir(path: Path) -> None:
    if os.name == "nt":
        return
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _atomic(path: Path, value: Any) -> None:
    raw = value if isinstance(value, bytes) else _json(value)
    if path.exists() and (_link(path.lstat()) or not path.is_file() or path.stat().st_nlink != 1):
        raise PipelineError("write_destination_invalid")
    temporary = path.parent / (".tmp-" + uuid.uuid4().hex)
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            _private_handle(handle.fileno())
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        _sync_dir(path.parent)
    finally:
        if temporary.exists():
            temporary.unlink()


@contextlib.contextmanager
def _atomic_text(path: Path):
    """Stream into an exclusive private file; never truncate a resumed link."""
    temporary = path.parent / (".tmp-" + uuid.uuid4().hex)
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            _private_handle(handle.fileno())
            yield handle
            handle.flush()
            os.fsync(handle.fileno())
        if path.exists() or path.is_symlink():
            info = path.lstat()
            if _link(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise PipelineError("write_destination_invalid")
        os.replace(temporary, path)
        _sync_dir(path.parent)
    finally:
        if temporary.exists():
            temporary.unlink()


def _mkdir(parent: Path, name: str) -> Path:
    path = parent / name
    try:
        path.mkdir(mode=0o700)
    except FileExistsError:
        pass
    if _directory(path).parent != parent:
        raise PipelineError("managed_directory_invalid")
    return path


def _config(workspace_path: str | Path) -> tuple[Path, dict[str, Any]]:
    workspace = _directory(workspace_path)
    if os.name != "nt" and (workspace.stat().st_mode & 0o077 or workspace.stat().st_uid != os.getuid()):
        raise PipelineError("workspace_permissions_invalid")
    _private_file(workspace / "pipeline.json")
    _private_file(workspace / ".resource-key")
    config = _load(workspace / "pipeline.json", root=workspace)
    if (config.get("schemaVersion") != 1 or config.get("mode") != "pipeline"
            or not re.fullmatch(r"pw-[a-f0-9]{32}", str(config.get("workspaceId", "")))
            or not isinstance(config.get("sourceRoots"), list)
            or any(not isinstance(x, str) or (x != "." and not core._portable_relative_path(x)) for x in config["sourceRoots"])
            or not isinstance(config.get("repositoryRoot"), str)
            or not isinstance(config.get("budgets"), dict)):
        raise PipelineError("not_a_pipeline_workspace")
    if _budgets(config["budgets"]) != config["budgets"]:
        raise PipelineError("workspace_budget_invalid")
    return workspace, config


def _private_handle(fd: int) -> None:
    privacy_guard._check_private_file_metadata(os.fstat(fd))
    if os.name == "nt":
        privacy_guard._windows_profile_security(fd)


def _private_file(path: Path) -> None:
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0))
        try:
            _private_handle(fd)
            if not core._same_file(os.fstat(fd), path.lstat()) or _link(path.lstat()):
                raise PipelineError("private_file_changed")
        finally:
            os.close(fd)
    except OSError:
        raise PipelineError("private_file_unavailable") from None


@contextlib.contextmanager
def _lock(workspace: Path):
    path = workspace / ".pipeline.lock"
    if path.exists() and (_link(path.lstat()) or path.stat().st_nlink != 1):
        raise PipelineError("lock_boundary_invalid")
    fd = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    locked = False
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode) or os.fstat(fd).st_nlink != 1:
            raise PipelineError("lock_boundary_invalid")
        try:
            if os.name == "nt":
                import msvcrt
                if os.fstat(fd).st_size == 0:
                    os.write(fd, b"0")
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            locked = True
        except OSError:
            raise PipelineError("pipeline_writer_busy") from None
        yield
    finally:
        if locked:
            if os.name == "nt":
                import msvcrt
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def _state(workspace: Path) -> dict[str, Any]:
    return _load(workspace / "state.json", root=workspace)


def _budgets(values: dict[str, Any]) -> dict[str, int]:
    result = dict(DEFAULT_BUDGETS)
    if set(values) - set(result):
        raise PipelineError("unsupported_budget_option")
    for key, value in values.items():
        if type(value) is not int or not 1 <= value <= MAX_BUDGETS[key]:
            raise PipelineError("budget_out_of_range")
        result[key] = value
    return result


def _cancelled(cancel: Any, deadline: float | None = None) -> None:
    if cancel is not None and (cancel() if callable(cancel) else cancel.is_set()):
        raise PipelineCancelled("pipeline_cancelled_checkpoint_preserved")
    if deadline is not None and time.monotonic() > deadline:
        raise PipelineCancelled("pipeline_time_budget_checkpoint_preserved")


def _discover(repo: Path, roots: list[str], budgets: dict[str, int], cancel: Any = None,
              deadline: float | None = None, inventory_policy=None, retain_failures=False) -> tuple[dict[str, Any], dict[str, Any]]:
    import source_inventory
    from inventory_policy import classifier
    languages = {**adapters.LANGUAGES, **{suffix: "Config" for suffix in adapters.CONFIG_SUFFIXES}}
    inventory = source_inventory.inventory(repo, roots, languages,
        max_files=budgets["max_files"], max_source_bytes=budgets["max_source_bytes"],
        max_total_bytes=budgets["max_total_bytes"], max_entries=budgets["max_files"] * 20,
        max_depth=budgets["max_depth"], cancel=cancel, deadline=deadline,
        read_file=lambda path: _read(path, budgets["max_source_bytes"], repo),
        file_policy=classifier(inventory_policy) if inventory_policy is not None else None, wire_decoding=True)
    # Extensionless scripts require a safe bounded shebang check, not execution.
    for row in inventory["entries"]:
        if row["status"] == "eligible" and row["path"].lower().endswith('.gradle.kts'):
            row['language']='Gradle'
        if row["status"] == "unsupported" and not Path(row["path"]).suffix:
            try:
                raw = _read(repo / row["path"], budgets["max_source_bytes"], repo)
                if re.match(rb"^#![^\r\n]*(?:/|\s)(?:bash|sh|zsh|ksh)(?:\s|$)", raw[:256]):
                    row.update(status="eligible", reason=None, language="Shell",
                        sourceDigest=hashlib.sha256(raw).hexdigest(), bytes=len(raw))
            except PipelineError:
                row.update(status="blocked", reason="extensionless_source_read_failed")
    inventory["summary"] = source_inventory.summarize(inventory["entries"], inventory["frontiers"])
    inventory["scopeDigest"] = source_inventory.digest({k:v for k,v in inventory.items() if k not in {"summary", "scopeDigest"}})
    files = {row["path"]: {"digest": row["sourceDigest"], "size": row["bytes"], "language": row["language"],
                          **({"encoding": row["sourceEncoding"]} if row.get("sourceEncoding") else {})}
             for row in inventory["entries"] if row["status"] == "eligible"}
    total = sum(row["size"] for row in files.values())
    if len(files) > budgets["max_files"] or total > budgets["max_total_bytes"]:
        for row in inventory["entries"]:
            if row["status"] == "eligible": row.update(status="blocked", reason="source_count_or_byte_budget")
        inventory["summary"] = source_inventory.summarize(inventory["entries"], inventory["frontiers"])
    counts = {"detectedFiles": len(files), "sourceBytes": total,
        "unsupportedFiles": sum(row["status"] == "unsupported" for row in inventory["entries"]),
        "excludedFiles": sum(row["status"] == "excluded" for row in inventory["entries"]),
        "excludedDirectories": sum(row["reason"] == "ignored_directory" for row in inventory["entries"]),
        "inventory": inventory}
    if inventory["summary"]["state"] == "BLOCKED" and not retain_failures:
        error = PipelineError("selected_scope_blocked_inspect_coverage_report")
        error.inventory = inventory
        raise error
    return dict(sorted(files.items())), counts


def _fingerprint(files: dict[str, Any]) -> str:
    return hashlib.sha256(_json(files)).hexdigest()


def _analysis_inventory_digest(discovery):
    """Bind application selection; ignored Git object churn is not source drift.

    Preserve the complete initial inventory in the sealed coverage. Only rows
    already classified as ignored Git metadata may be omitted from this second
    comparison. Linked/unreadable boundaries, other exclusions and frontiers
    remain binding, as do every eligible path, original hash and byte count.
    """
    import source_inventory
    inventory = discovery["inventory"]
    entries = [row for row in inventory["entries"] if not (
        row.get("status") == "excluded" and row.get("reason") == "ignored_directory"
        and ".git" in Path(row["path"]).parts)]
    stable = {k:v for k,v in discovery.items()
              if k not in {"inventory", "excludedFiles", "excludedDirectories"}}
    stable["inventory"] = {k:v for k,v in inventory.items()
                           if k not in {"entries", "summary", "scopeDigest"}}
    stable["inventory"]["entries"] = entries
    return source_inventory.digest(stable)


def _inventory_recheck(before, after):
    def counts(value):
        return {"knownEntries": len(value["inventory"]["entries"]),
                **{key:value[key] for key in ("detectedFiles", "sourceBytes", "unsupportedFiles", "excludedFiles", "excludedDirectories")}}
    return {"status": "unchanged" if before == after else "ignored_git_metadata_changed",
            "initial": counts(before), "final": counts(after),
            "applicationSelectionUnchanged": True,
            "coverageDenominatorTime": "initial_discovery",
            "limitation": "Ignored Git metadata is not application source; all other inventory boundaries remain binding."}


def load_inventory_policy(path, repository):
    """An explicit external operator input, never auto-discovered in source."""
    from inventory_policy import validate
    candidate = Path(path).expanduser().absolute()
    repo = _directory(repository)
    if core._is_relative_to(candidate.resolve(), repo):
        raise PipelineError("inventory_policy_must_be_outside_source")
    try:
        return validate(_load(candidate, 4 * 1024 * 1024))
    except ValueError:
        raise PipelineError("inventory_policy_invalid") from None


def _spec(config: dict[str, Any]) -> str:
    names = ["pipeline_store.py", "pipeline_adapters.py", "pipeline_sql_xml.py", "pipeline_web_xml.py", "pipeline_policy.py", "java_decisions.py", "pipeline_shell.py",
             "code_ontology_core.py", "privacy_guard.py", "source_inventory.py", "coverage_contract.py",
             "policy_semantics.py", "policy_java_flow.py", "policy_java_contracts.py", "policy_java_platform.py", "pipeline_literals.py",
             "pipeline_documentation.py", "java_resolution.py", "pipeline_java.py", "source_lexical.py", "inventory_policy.py",
             "pipeline_ui.py", "pipeline_build_schema.py", "pipeline_java_scopes.py", "pipeline_sql_columns.py",
             "pipeline_sql_predicates.py", "pipeline_config_xml.py", "pipeline_java_routes.py", "pipeline_source_links.py"]
    code = {}
    for name in names:
        path = Path(__file__).with_name(name)
        if path.exists():
            code[name] = hashlib.sha256(_read(path, 4 * 1024 * 1024)).hexdigest()
    return "spec:" + hashlib.sha256(_json({"code": code, "scope": config["sourceRoots"],
                                            "budgets": config["budgets"], "modelIdentity": "modelNotUsed",
                                            "inventoryPolicy": config.get("inventoryPolicy"),
                                            "javaScope": config.get("javaScope", "global"),
                                            "failureMode": config.get("failureMode", "strict"),
                                            "javaStaticModel": adapters.core._load_bundled_helper("policy_java_platform").MODEL,
                                            "literalReviewSha256": hashlib.sha256(_json(config["literalReview"])).hexdigest()
                                            if config.get("literalReview") is not None else None,
                                            "documentationReviewSha256": hashlib.sha256(_json(config["documentationReview"])).hexdigest()
                                            if config.get("documentationReview") is not None else None,
                                            **({"localSourceAccessSha256": hashlib.sha256(_json(config["localSourceAccess"])).hexdigest()}
                                               if config.get("localSourceAccess") is not None else {})})).hexdigest()


def _literal_review(config, files):
    if config.get("literalReview") is None:
        return None
    from pipeline_literals import prepare_review, LiteralReviewError
    try:
        review = prepare_review(config["literalReview"], source_fingerprint=_fingerprint(files))
        if (not review.valid or review.summary()["rejectedEntries"]
                or any(entry["path"] not in files or files[entry["path"]]["digest"] != entry["sourceSha256"]
                       for entry in config["literalReview"]["entries"])):
            error = PipelineError("literal_review_source_or_contract_invalid")
            error.literal_review_summary = review.summary()
            raise error
        return review
    except LiteralReviewError:
        raise PipelineError("literal_review_source_or_contract_invalid") from None


def load_literal_review(path):
    """Read an explicitly selected private contract; never discover one."""
    selected = Path(path).expanduser()
    _private_file(selected)
    return _load(selected, 512 * 1024)


def load_documentation_review(path):
    """Documentation reviews use the same explicit private-file boundary."""
    return load_literal_review(path)


def _documentation_review(config, files):
    if config.get("documentationReview") is None:
        return None
    from pipeline_documentation import prepare_review, DocumentationReviewError
    try:
        review = prepare_review(config["documentationReview"], source_fingerprint=_fingerprint(files))
        if (not review.valid or review.summary()["rejectedEntries"]
                or any(entry["path"] not in files or files[entry["path"]]["digest"] != entry["sourceSha256"]
                       for entry in config["documentationReview"]["entries"])):
            error = PipelineError("documentation_review_source_or_contract_invalid")
            error.documentation_review_summary = review.summary()
            raise error
        return review
    except DocumentationReviewError:
        raise PipelineError("documentation_review_source_or_contract_invalid") from None


def load_local_source_access(path):
    """Read only an explicitly supplied private local disclosure receipt."""
    return load_literal_review(path)


def _local_source_access(workspace, config, files, discovery):
    receipt = config.get("localSourceAccess")
    if receipt is None: return None
    from pipeline_documentation import prepare_local_source_access, DocumentationReviewError
    try:
        _private_file(workspace / "access.json")
        profile = privacy_guard.load_profile((workspace,), required=True)
        access = prepare_local_source_access(receipt, source_fingerprint=_fingerprint(files),
            selected_scope=config["sourceRoots"], scope_digest=discovery["inventory"]["scopeDigest"],
            destination_id=config["workspaceId"], profile=profile,
            acl_sha256=hashlib.sha256(_read(workspace / "access.json", 64 * 1024, workspace)).hexdigest())
        if any(entry["path"] not in files or files[entry["path"]]["digest"] != entry["sourceSha256"]
               for entry in receipt["entries"]):
            raise DocumentationReviewError("local_source_access_source_invalid")
        return access
    except (DocumentationReviewError, privacy_guard.PrivacyError, OSError, ValueError, TypeError, KeyError):
        raise PipelineError("local_source_access_binding_invalid") from None


def _validate_local_access_snapshot(workspace, metadata):
    binding = metadata.get("localSourceAccess")
    if binding is None: return
    from pipeline_documentation import prepare_local_source_access, DocumentationReviewError
    try:
        _, config = _config(workspace)
        receipt = config.get("localSourceAccess")
        if receipt is None or hashlib.sha256(_json(receipt)).hexdigest() != binding["receiptSha256"]:
            raise ValueError()
        _private_file(workspace / "access.json")
        profile = privacy_guard.load_profile((workspace,), required=True)
        access = prepare_local_source_access(receipt, source_fingerprint=metadata["sourceFingerprint"],
            selected_scope=config["sourceRoots"], scope_digest=metadata["coverage"]["scopeDigest"],
            destination_id=config["workspaceId"], profile=profile,
            acl_sha256=hashlib.sha256(_read(workspace / "access.json", 64 * 1024, workspace)).hexdigest())
        if access.binding() != binding: raise ValueError()
    except (DocumentationReviewError, privacy_guard.PrivacyError, OSError, ValueError, TypeError, KeyError):
        raise PipelineError("local_source_access_snapshot_invalid") from None


def _review_attempt(workspace, discovery, files, error):
    import source_inventory
    reason = ("documentation_review_source_or_contract_invalid" if str(error) == "documentation_review_source_or_contract_invalid"
              else "local_source_access_binding_invalid" if str(error) == "local_source_access_binding_invalid"
              else "literal_review_source_or_contract_invalid")
    outcomes = {path: {"status": "blocked", "reason": reason}
                for path in files}
    attempt = source_inventory.finish(discovery["inventory"], outcomes)
    if hasattr(error, "literal_review_summary"):
        attempt["literalReview"] = error.literal_review_summary
    if hasattr(error, "documentation_review_summary"):
        attempt["documentationReview"] = error.documentation_review_summary
    _atomic(workspace / "last-coverage-attempt.json", attempt)


def _hash_file_unchecked(path: Path) -> tuple[str, int, tuple[int, ...]]:
    before = path.lstat()
    if _link(before) or not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise PipelineError("artifact_boundary_invalid")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    digest = hashlib.sha256()
    with os.fdopen(fd, "rb") as handle:
        if not core._same_file(before, os.fstat(handle.fileno())):
            raise PipelineError("artifact_changed")
        while True:
            block = handle.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
        after = os.fstat(handle.fileno())
    current = path.lstat()
    if (not core._same_file(after, current) or core._stable_file_metadata(before) != core._stable_file_metadata(after)
            or core._stable_file_metadata(after) != core._stable_file_metadata(current)):
        raise PipelineError("artifact_changed")
    return digest.hexdigest(), current.st_size, core._stable_file_metadata(current)


def _hash_file(path: Path) -> tuple[str, int, tuple[int, ...]]:
    try:
        return _hash_file_unchecked(path)
    except OSError:
        raise PipelineError("artifact_unavailable") from None


def _receipts(workspace: Path) -> list[tuple[Path, dict[str, Any]]]:
    jobs = _directory(workspace / ".jobs")
    rows = []
    for entry in sorted(jobs.iterdir()):
        if not re.fullmatch(r"run-[0-9a-f]{32}", entry.name):
            raise PipelineError("invalid_job_entry")
        _directory(entry)
        receipt = entry / "receipt.json"
        if receipt.exists():
            value = _load(receipt, INVENTORY_JSON_MAX, root=workspace)
            if value.get("runId") != entry.name or not SNAPSHOT_RE.fullmatch(str(value.get("snapshotId", ""))):
                raise PipelineError("receipt_identity_invalid")
            if value.get("status") in {"building", "paused", "prepared"}:
                rows.append((entry, value))
    return rows


def _uri(path: Path) -> str:
    return "file:" + quote(str(path), safe="/:") + "?mode=ro&immutable=1"


def _generation(workspace: Path, snapshot_id: str, expected_hash: str | None = None) -> tuple[Path, dict[str, Any], dict[str, tuple[int, ...]]]:
    if not isinstance(snapshot_id, str) or not SNAPSHOT_RE.fullmatch(snapshot_id):
        raise PipelineError("invalid_snapshot_id")
    parent = _directory(workspace / "snapshots")
    directory = _directory(parent / snapshot_id)
    if directory.parent != parent:
        raise PipelineError("snapshot_boundary_invalid")
    raw = _read(directory / "manifest.json", 2 * 1024 * 1024, workspace)
    if expected_hash and hashlib.sha256(raw).hexdigest() != expected_hash:
        raise PipelineError("manifest_integrity_failed")
    try:
        manifest = json.loads(raw)
        if manifest["snapshotId"] != snapshot_id or manifest["schemaVersion"] != 1:
            raise ValueError()
        artifacts = manifest["artifacts"]
        count = manifest["partitionCount"]
        required = {f"part-{i:02d}.sqlite" for i in range(count)} | {"policy.json", "source-manifest.json", "ontology.ttl", "lineage.ttl", "shapes.ttl"}
        if manifest.get("coverage", {}).get("scopeDigest"):
            required.add("coverage.json")
        if type(count) is not int or not 1 <= count <= 8 or not isinstance(artifacts, dict) or set(artifacts) != required:
            raise ValueError()
    except (KeyError, ValueError, TypeError):
        raise PipelineError("manifest_invalid") from None
    identities = {"manifest.json": core._stable_file_metadata((directory / "manifest.json").lstat())}
    for name, expected in artifacts.items():
        if not re.fullmatch(r"(?:part-[0-9]{2}\.sqlite|policy\.json|coverage\.json|source-manifest\.json|ontology\.ttl|lineage\.ttl|shapes\.ttl)", name):
            raise PipelineError("artifact_name_invalid")
        digest, size, identity = _hash_file(directory / name)
        _private_file(directory / name)
        if digest != expected.get("sha256") or size != expected.get("bytes"):
            raise PipelineError("artifact_integrity_failed")
        identities[name] = identity
    return directory, manifest, identities


def _connect(path: Path) -> sqlite3.Connection:
    if path.exists() and (_link(path.lstat()) or path.stat().st_nlink != 1):
        raise PipelineError("partition_boundary_invalid")
    connection = sqlite3.connect(path, timeout=0.1)
    os.chmod(path, 0o600)
    _private_file(path)
    connection.execute("PRAGMA journal_mode=DELETE")
    connection.execute("PRAGMA synchronous=FULL")
    connection.execute("PRAGMA trusted_schema=OFF")
    connection.executescript(SCHEMA)
    return connection


def _partition(path: str, count: int) -> int:
    return int(hashlib.sha256(path.encode()).hexdigest()[:8], 16) % count


def _domains(record: dict[str, Any]) -> list[str]:
    values = record.get("domains", record.get("domain", []))
    if isinstance(values, str):
        values = [values]
    names = [x.get("name") if isinstance(x, dict) else x for x in values]
    return sorted({x for x in names if isinstance(x, str) and len(x) <= 120})


def _contains_number(payload, term):
    """Match only typed numeric literals already present in sealed IR."""
    from decimal import Decimal
    target = Decimal(term)
    pending = [json.loads(payload)]
    while pending:
        node = pending.pop()
        if isinstance(node, list):
            pending.extend(node)
        elif isinstance(node, dict):
            if node.get("op") == "literal" and node.get("type") in {"int", "integer", "decimal", "double", "long", "float"}:
                value = str(node.get("value"))
                if re.fullmatch(r"-?[0-9]{1,38}(?:\.[0-9]{1,28})?", value) and Decimal(value) == target:
                    return 1
            pending.extend(node.values())
    return 0


def indexed_record_name(record):
    """Presentation/index name only; never replace canonical typed payload."""
    value = record.get("name")
    if isinstance(value, str): return value
    if value is None and "name" in record and record.get("kind") == "semantic_fragment":
        return "Unnamed source fragment"
    raise PipelineError("record_index_name_invalid")


def _write_facts(db: sqlite3.Connection, facts: dict[str, Any]) -> int:
    relative = facts["path"]
    records = list(facts["records"])
    for fact_key, coverage_name, coverage_namespace in (
            ("semantics", "SemanticCoverage", "semantic-coverage"),
            ("documentation", "DocumentationCoverage", "documentation-coverage")):
        semantics = facts.get(fact_key)
        if semantics is None:
            continue
        if semantics.get("path") != relative or semantics.get("sourceDigest") != facts["sourceDigest"]:
            raise PipelineError("semantic_source_binding_mismatch")
        semantic_coverage = semantics["coverage"]
        records.append({"id": adapters.identifier(coverage_namespace, relative, facts["sourceDigest"]),
            "kind": "semantic_fragment", "name": coverage_name, "category": "coverage",
            "path": relative, "module": facts["module"], "modulePath": facts["modulePath"],
            "language": facts["language"], "sourceDigest": facts["sourceDigest"],
            "span": semantics.get("sourceSpan", {"lineStart": 1, "lineEnd": 1}),
            "coverage": semantic_coverage,
            "unprocessedRegion": semantic_coverage.get("unprocessedRegion"),
            "representationStatus": "coverage_metadata", "expression": None, "references": [],
            "unsupportedReasons": semantic_coverage.get("reasons", []),
            "basis": "declared", "status": "runtime_unknown", "businessMeaningVerified": False,
            "extractorVersion": semantics["extractorVersion"]})
        fragments = list(semantics.get("fragments", []))
        for omission in semantics.get("omissions", []):
            if fact_key == "documentation":
                # The lexer reports unsupported regions as bounded metadata,
                # without pretending it identified a comment in that region.
                # Bind those explicit limitations to this validated file too.
                omission = dict(omission)
                omission.setdefault("path", relative)
                omission.setdefault("sourceDigest", facts["sourceDigest"])
                omission.setdefault("id", adapters.identifier("documentation-omission", relative,
                    facts["sourceDigest"], _json(omission).decode()))
                omission.setdefault("category", "documentation_omission")
                omission.setdefault("name", "Documentation limitation")
                omission.setdefault("representationStatus", "unsupported")
                omission.setdefault("expression", None)
                omission.setdefault("references", [])
                omission.setdefault("unsupportedReasons", [omission.get("reason", "documentation_region_unknown")])
                omission.setdefault("instructionAuthority", "none")
                omission.setdefault("businessMeaningVerified", False)
                omission.setdefault("extractorVersion", semantics["extractorVersion"])
            fragments.append(omission)
        for fragment in fragments:
            if fragment.get("path") != relative or fragment.get("sourceDigest") != facts["sourceDigest"]:
                raise PipelineError("semantic_fragment_binding_mismatch")
            row = dict(fragment)
            row.update(kind="semantic_fragment", name=fragment.get("name", fragment.get("category", "unprocessed")), path=relative,
                module=facts["module"], modulePath=facts["modulePath"], language=facts["language"],
                sourceDigest=facts["sourceDigest"], basis="declared", status="runtime_unknown")
            records.append(row)
    policy = facts.get("policy", {})
    for declaration in policy.get('sourceDeclarations',[]):
        if declaration.get('path')!=relative or declaration.get('sourceDigest')!=facts['sourceDigest']:
            raise PipelineError('semantic_fragment_binding_mismatch')
        row=dict(declaration)
        row.update(kind='semantic_fragment',name='SourcePolicyDeclaration',module=facts['module'],
            modulePath=facts['modulePath'],language=facts['language'],basis='declared',status='runtime_unknown')
        records.append(row)
    for outcome in policy.get('sourceFunctionOutcomes', []):
        if outcome.get('path') != relative or outcome.get('sourceDigest') != facts['sourceDigest']:
            raise PipelineError('semantic_fragment_binding_mismatch')
        row = dict(outcome)
        row.update(kind='semantic_fragment', name='SourcePolicyFunctionProcessing', module=facts['module'],
            modulePath=facts['modulePath'], language=facts['language'], basis='declared', status='runtime_unknown')
        records.append(row)
    for rule in policy.get("rules", []):
        row = dict(rule)
        row.update(kind="policy_rule", path=relative, module=facts["module"], modulePath=facts["modulePath"],
                   language=facts["language"], name=str(rule.get("name", rule.get("id", "PolicyRule"))), basis="resolved_static")
        records.append(row)
    for evidence in policy.get("evidence", []):
        row = dict(evidence)
        row.update(kind="assertion", name="PolicyEvidence", path=relative, module=facts["module"],
                   modulePath=facts["modulePath"], language=facts["language"],
                   span={"lineStart": evidence.get("lineStart", 1), "lineEnd": evidence.get("lineEnd", 1)})
        records.append(row)
    db.execute("DELETE FROM domains WHERE id IN (SELECT id FROM records WHERE path=?)", (relative,))
    db.execute("DELETE FROM records WHERE path=?", (relative,))
    for record in records:
        if not isinstance(record.get("id"), str) or len(record["id"]) > 256:
            raise PipelineError("record_id_invalid")
        encoded = _json(record).decode()
        db.execute("INSERT INTO records VALUES(?,?,?,?,?,?)", (record["id"], record["kind"], indexed_record_name(record), relative, facts["module"], encoded))
        db.executemany("INSERT INTO domains VALUES(?,?)", ((record["id"], domain) for domain in _domains(record)))
    db.execute("INSERT OR REPLACE INTO files VALUES(?,?,?)", (relative, facts["sourceDigest"], _json(facts).decode()))
    return len(records)


def _finalize_semantic_dependencies(db_list, cancel=None, deadline=None, literal_review=None, source_relation_context=None):
    """Close static evidence against staged, source-bound records before seal.

    Keyset iteration bounds memory to one file. A failed/interrupted pass leaves
    only unpublished staging data; recovery reruns this pass before publication.
    """
    import policy_semantics

    def one(db, sql, parameters):
        cursor = db.execute(sql, parameters)
        try:
            return cursor.fetchone()
        finally:
            cursor.close()

    def lookup(identity, path=None):
        choices = [db_list[_partition(path, len(db_list))]] if path is not None else db_list
        found = None
        for db in choices:
            value = one(db, "SELECT r.id,r.kind,r.path,r.payload,f.digest FROM records r "
                "JOIN files f ON f.path=r.path WHERE r.id=?", (identity,))
            if value is None: continue
            row = json.loads(value[3])
            if (found is not None or row.get("id") != value[0] or row.get("kind") != value[1]
                    or row.get("path") != value[2] or row.get("sourceDigest") != value[4]
                    or (path is not None and row.get("path") != path)):
                raise PipelineError("semantic_dependency_record_binding_invalid")
            found = row
        return found

    def inventory_lookup(path):
        # Current staged metadata only: no source or cached extraction fallback.
        db = db_list[_partition(path, len(db_list))]
        result = []
        for (encoded,) in db.execute("SELECT payload FROM records WHERE path=? AND kind IN ('symbol','callsite') ORDER BY id", (path,)):
            row = json.loads(encoded)
            if row.get("path") != path or row.get("kind") not in {"symbol", "callsite"}:
                raise PipelineError("semantic_dependency_record_binding_invalid")
            result.append(row)
        return result

    # Retire every occurrence first; otherwise an importer processed before the
    # later-revoked provider could still see an obsolete staged definition.
    for phase in (("review", "dependencies") if literal_review is not None else ("dependencies",)):
        for db in db_list:
            after = ""
            while True:
                _cancelled(cancel, deadline)
                entry = one(db, "SELECT path,facts FROM files WHERE path>? ORDER BY path LIMIT 1", (after,))
                if entry is None: break
                after, encoded = entry
                facts = json.loads(encoded)
                semantics = facts.get("semantics")
                if semantics is None: continue
                if phase == "review":
                    policy_semantics.finalize_literal_review(semantics, literal_review)
                else:
                    policy_semantics.finalize_dependencies(semantics, lookup=lookup, inventory_lookup=inventory_lookup,
                        source_relation_context=source_relation_context)
                    if semantics["coverage"]["dependencyClosure"]["status"] != "finalized":
                        raise PipelineError("semantic_dependency_finalization_incomplete")
                privacy_guard.ensure_public_safe(facts)
                _write_facts(db, facts)
    _checkpoint("after_semantic_dependencies")


def _resolve(db_list: list[sqlite3.Connection], scratch: Path, cancel=None, deadline=None) -> dict[str, int]:
    # Recompute every derived binding each generation. Cached file facts contain
    # only file-local observations, so deletions/renames cannot leave stale edges.
    symbols = sqlite3.connect(scratch)
    try:
        os.chmod(scratch, 0o600)
        _private_file(scratch)
        symbols.execute("CREATE TABLE exports(name TEXT NOT NULL,id TEXT NOT NULL)")
        symbols.execute("CREATE INDEX exports_name ON exports(name,id)")
        symbols.execute("CREATE TABLE java_interfaces(name TEXT NOT NULL,payload TEXT NOT NULL)")
        symbols.execute("CREATE INDEX java_interfaces_name ON java_interfaces(name)")
        for db in db_list:
            for index, (encoded,) in enumerate(db.execute("SELECT payload FROM records WHERE kind='symbol' ORDER BY id")):
                if index % 256 == 0:
                    _cancelled(cancel, deadline)
                record = json.loads(encoded)
                if record.get("language") == "Java" and record.get("type") == "Interface":
                    symbols.execute("INSERT INTO java_interfaces VALUES(?,?)", (record.get("qualifiedName", ""), encoded))
                if record.get("type") in {"External", "ExternalSymbol", "ExternalModule", "File"}:
                    continue
                for name in {record.get("qualifiedName", "")} - {""}:
                    symbols.execute("INSERT INTO exports VALUES(?,?)", (name, record["id"]))
        symbols.commit()
        counts: Counter[str] = Counter()
        for db in db_list:
            for index, (relative, encoded) in enumerate(db.execute("SELECT path,facts FROM files ORDER BY path")):
                if index % 256 == 0:
                    _cancelled(cancel, deadline)
                facts = json.loads(encoded)
                if facts["language"] == "XML":
                    from pipeline_sql_xml import mybatis_java_bindings
                    def lookup_java(namespace):
                        return [json.loads(row[0]) for row in symbols.execute(
                            "SELECT payload FROM java_interfaces WHERE name=? ORDER BY payload LIMIT 2", (namespace,))]
                    for row in mybatis_java_bindings(facts, lookup_java, adapters.identifier):
                        db.execute("INSERT OR REPLACE INTO records VALUES(?,?,?,?,?,?)", (row["id"], row["kind"], row["name"], relative, facts["module"], _json(row).decode()))
                for item in facts.get("imports", []):
                    target_name = item["module"].strip(".") + ("." + item["name"] if item.get("name") else "")
                    candidates = [row[0] for row in symbols.execute("SELECT DISTINCT id FROM exports WHERE name=? ORDER BY id LIMIT 2", (target_name,))] if not item["module"].startswith(".") else []
                    row = {"id": adapters.identifier(relative, "import-binding", item), "kind": "assertion", "name": "IMPORTS",
                           "path": relative, "module": facts["module"], "modulePath": facts["modulePath"], "language": facts["language"],
                           "span": {"lineStart": 1, "lineEnd": 1}, "subject": adapters.identifier("file", relative),
                           "predicate": "IMPORTS", "targetName": target_name, "basis": "declared", "sourceDigest": facts["sourceDigest"],
                           "ruleVersion": STORE_VERSION, "status": "runtime_unknown", "resolution": "resolved_unique_export" if len(candidates) == 1 else "ambiguous" if candidates else "unresolved",
                           "limitations": ["import_binding_not_runtime_call_resolution"]}
                    if len(candidates) == 1:
                        row["object"] = candidates[0]
                    counts[row["resolution"]] += 1
                    db.execute("INSERT OR REPLACE INTO records VALUES(?,?,?,?,?,?)", (row["id"], row["kind"], row["name"], relative, facts["module"], _json(row).decode()))
            db.commit()
        import pipeline_source_links
        counts.update(pipeline_source_links.resolve(db_list,symbols,adapters.identifier,lambda:_cancelled(cancel,deadline)))
        indexed=0
        for db in db_list:
            db.execute('DELETE FROM relationships')
            for i,(encoded,) in enumerate(db.execute("SELECT payload FROM records WHERE kind='assertion' ORDER BY id")):
                if i%256==0:_cancelled(cancel,deadline)
                row=json.loads(encoded)
                fields=[row.get(key) if isinstance(row.get(key),str) else None for key in ('subject','object','predicate')]
                db.execute('INSERT INTO relationships VALUES(?,?,?,?)',(row['id'],*fields));indexed+=1
            db.commit()
        counts['indexedRelationships']=indexed
        return dict(counts)
    finally:
        symbols.close()
        if scratch.exists():
            scratch.unlink()


def _policy_snapshot(db_list: list[sqlite3.Connection], snapshot: str, created: str, limit: int, cancel=None, deadline=None) -> dict[str, Any]:
    import pipeline_policy
    rules, evidence = [], []
    coverage = {"detectedRules": 0, "analyzedRules": 0, "unsupportedRules": 0,
                "complete": True, "unknownDenominator": False, "reasons": [],
                "scope": "selected_source_functions", "businessPolicyComplete": False}
    file_count = 0
    for db in db_list:
        for (encoded,) in db.execute("SELECT facts FROM files ORDER BY path"):
            file_count += 1
            if file_count % 256 == 0:
                _cancelled(cancel, deadline)
            policy = json.loads(encoded).get("policy", {})
            rules.extend(policy.get("rules", []))
            evidence.extend(policy.get("evidence", []))
            row = policy.get("coverage", {})
            pipeline_policy.merge_declaration_coverage(coverage,row)
            pipeline_policy.merge_function_processing(coverage,row)
            for key in ("detectedRules", "analyzedRules", "unsupportedRules"):
                coverage[key] += int(row.get(key, 0))
            coverage["complete"] &= row.get("complete") is True
            coverage["unknownDenominator"] |= row.get("unknownDenominator", True) is not False
            coverage["reasons"].extend(row.get("reasons", []))
            if len(rules) > limit or len(evidence) > limit * 20:
                raise PipelineError("policy_snapshot_budget_exceeded")
    rules.sort(key=lambda row: row["id"])
    evidence.sort(key=lambda row: row["id"])
    coverage["reasons"] = sorted(set(coverage["reasons"]))
    if not file_count:
        coverage.update(complete=False, unknownDenominator=True, reasons=["empty_source_scope"])
    value = {"schemaVersion": 1, "rules": rules, "evidence": evidence, "coverage": coverage,
             "catalogSnapshotId": snapshot, "policySnapshotId": snapshot, "createdAt": created,
             "sourceLastVerifiedAt": created, "modelIdentity": "modelNotUsed", "repeatability": "N/A"}
    value["rulesetDigest"] = pipeline_policy.policy_ruleset_digest(value)
    return value


def _semantic_coverage(db_list: list[sqlite3.Connection], cancel=None, deadline=None) -> dict[str, Any]:
    """Aggregate declared fragment inventories without treating them as rules.

    Full per-file failures and unsupported regions are also queryable records;
    a lexical failure with zero fragments must never disappear from delivery.
    """
    summary = {"scope": "Java expression-fragment inventory; other languages not included",
               "files": 0, "incompleteInventoryFiles": 0, "detectedFragments": 0,
               "recordedFragments": 0, "representedFragments": 0, "partialFragments": 0,
               "unsupportedFragments": 0, "omittedFragments": 0,
               "wholePolicyDenominator": "UNKNOWN", "semanticComplete": False,
               "businessPolicyComplete": False, "complete": False, "state": "PARTIAL",
               "reasonCounts": {}}
    reasons = Counter()
    literal_retention = None
    source_relations = {k: 0 for k in ("detected", "represented", "partial", "unknown", "denied", "unsupported", "omitted", "recorded")}
    for db in db_list:
        for (encoded,) in db.execute("SELECT payload FROM records WHERE kind='semantic_fragment' AND name='SemanticCoverage' ORDER BY id"):
            if summary["files"] % 256 == 0:
                _cancelled(cancel, deadline)
            record = json.loads(encoded)
            if record.get("category") != "coverage":
                continue
            coverage = record["coverage"]
            closure = coverage.get("dependencyClosure", {})
            if closure.get("status") != "finalized" or closure.get("pendingFragments") != 0:
                raise PipelineError("semantic_dependency_finalization_incomplete")
            summary["files"] += 1
            summary["incompleteInventoryFiles"] += coverage.get("inventoryComplete") is not True
            for key in ("detectedFragments", "recordedFragments", "representedFragments", "partialFragments", "unsupportedFragments"):
                summary[key] += coverage.get(key, 0)
            summary["omittedFragments"] += coverage.get("detectedFragments", 0) - coverage.get("recordedFragments", 0)
            reasons.update(coverage.get("reasons", []))
            relation_coverage = coverage.get("sourceRelations", {})
            if relation_coverage:
                if any(type(relation_coverage.get(k)) is not int or relation_coverage[k] < 0 for k in source_relations):
                    raise PipelineError("source_relation_coverage_invalid")
                if (relation_coverage["recorded"] != sum(relation_coverage[k] for k in ("represented", "partial", "unknown", "denied", "unsupported"))
                        or relation_coverage["detected"] != relation_coverage["recorded"] + relation_coverage["omitted"]):
                    raise PipelineError("source_relation_coverage_invalid")
                for key in source_relations: source_relations[key] += relation_coverage[key]
            retention = coverage.get("literalReviewDelivery")
            if retention is not None:
                if not isinstance(retention, dict):
                    raise PipelineError("literal_review_retention_invalid")
                admitted = retention.get("admittedEntries")
                retained = retention.get("retainedOccurrences")
                missing = retention.get("notRetainedRequestIndices")
                if (type(admitted) is not int or type(retained) is not int or not 0 <= retained <= admitted
                        or not isinstance(missing, list) or any(type(i) is not int or i < 0 for i in missing)
                        or len(set(missing)) != len(missing) or len(missing) != admitted - retained
                        or retention.get("completeForAdmitted") is not (admitted == retained)):
                    raise PipelineError("literal_review_retention_invalid")
                if literal_retention is None:
                    literal_retention = {"scope": "emitted_fragment_tree_not_mcp_or_policy_completeness",
                        "filesInspected": 0, "filesWithUnretainedOccurrences": 0,
                        "admittedEntries": 0, "retainedOccurrences": 0, "unretainedOccurrences": 0,
                        "details": "Per-file SemanticCoverage.coverage.literalReviewDelivery records",
                        "semanticCompleteness": "UNKNOWN"}
                literal_retention["filesInspected"] += 1
                literal_retention["admittedEntries"] += admitted
                literal_retention["retainedOccurrences"] += retained
                literal_retention["unretainedOccurrences"] += len(missing)
                literal_retention["filesWithUnretainedOccurrences"] += bool(missing)
                if missing:
                    reasons.update(["admitted_literal_not_retained"])
    if literal_retention is not None:
        literal_retention["state"] = ("NOT_APPLICABLE" if literal_retention["admittedEntries"] == 0 else
                                     "PARTIAL" if literal_retention["unretainedOccurrences"] else "COMPLETE")
        summary["literalReviewRetention"] = literal_retention
    summary["sourceRelations"] = {"scope": "bounded_source_relation_candidates_not_whole_code_or_policy", **source_relations,
        "wholeCodeDenominator": "UNKNOWN", "wholePolicyDenominator": "UNKNOWN", "semanticComplete": False}
    summary["reasonCounts"] = dict(sorted(reasons.items()))
    if summary["incompleteInventoryFiles"]:
        summary["state"] = "BLOCKED"
    return summary


def _documentation_coverage(db_list, cancel=None, deadline=None):
    """Comment inventory and reviewed claims are distinct from executable policy."""
    totals = {"scope": "recognized Java comment tokens; unsupported lexical regions remain explicit",
              "files": 0, "lexicallyIncompleteFiles": 0, "incompleteInventoryFiles": 0,
              "detectedFragments": 0, "recordedFragments": 0, "reviewedFragments": 0,
              "unreviewedFragments": 0, "blockedFragments": 0, "omittedFragments": 0, "localCapturedFragments": 0,
              "sourceCommentDenominator": "UNKNOWN", "semanticComplete": False,
              "enforcement": "UNKNOWN", "instructionAuthority": "none", "state": "PARTIAL"}
    reasons = Counter()
    for db in db_list:
        for (encoded,) in db.execute("SELECT payload FROM records WHERE kind='semantic_fragment' AND name='DocumentationCoverage' ORDER BY id"):
            if totals["files"] % 256 == 0:
                _cancelled(cancel, deadline)
            coverage = json.loads(encoded)["coverage"]
            totals["files"] += 1
            totals["lexicallyIncompleteFiles"] += coverage.get("lexicalComplete") is not True
            totals["incompleteInventoryFiles"] += coverage.get("inventoryComplete") is not True
            for key in ("detectedFragments", "recordedFragments", "reviewedFragments",
                        "unreviewedFragments", "blockedFragments", "omittedFragments", "localCapturedFragments"):
                totals[key] += coverage.get(key, 0)
            reasons.update(coverage.get("reasons", []))
    totals["reasonCounts"] = dict(sorted(reasons.items()))
    if totals["incompleteInventoryFiles"]:
        totals["state"] = "BLOCKED"
    return totals


def _rdf(stage: Path, db_list: list[sqlite3.Connection], snapshot: str, run_id: str, cancel=None, deadline=None, *, documentation_bindings=None) -> None:
    import pipeline_documentation
    if documentation_bindings is not None and type(documentation_bindings) is not pipeline_documentation.RdfDocumentationBindings:
        raise PipelineError("rdf_documentation_bindings_invalid")
    prefix = '@prefix co: <urn:code-ontology:pipeline:> .\n@prefix prov: <http://www.w3.org/ns/prov#> .\n'
    path = stage / "ontology.ttl"
    with _atomic_text(path) as handle:
        handle.write(prefix)
        for db in db_list:
            for index, (encoded,) in enumerate(db.execute("SELECT payload FROM records ORDER BY id")):
                if index % 256 == 0:
                    _cancelled(cancel, deadline)
                row = json.loads(encoded)
                required_version = "extractorVersion" if row["kind"] == "semantic_fragment" else "ruleVersion"
                version_keys = [required_version]
                if required_version != "ruleVersion" and "ruleVersion" in row:
                    version_keys.append("ruleVersion")
                for version_key in version_keys:
                    version = row.get(version_key)
                    if not isinstance(version, str) or not version.strip():
                        category = "extractor" if version_key == "extractorVersion" else "rule"
                        raise PipelineError("rdf_" + category + "_version_invalid")
                subject = "<urn:code-ontology:record:" + quote(row["id"], safe="") + ">"
                # Keep the legacy Symbol query surface, but distinguish the
                # semantic extractor's producer version from a rule version.
                kind = ("Assertion" if row["kind"] == "assertion" else
                        "PolicyRule" if row["kind"] == "policy_rule" else
                        "Symbol, co:SemanticFragment" if row["kind"] == "semantic_fragment" else "Symbol")
                handle.write(subject + ' a co:' + kind + ', prov:Entity ; co:label ' + json.dumps(indexed_record_name(row), ensure_ascii=False) + ' ; prov:wasGeneratedBy <urn:code-ontology:run:' + run_id + '> .\n')
                for key in ("path", "sourceDigest", "ruleVersion", "basis", "resolution", "predicate"):
                    if key in row:
                        handle.write(subject + ' co:' + key + ' ' + json.dumps(str(row[key]), ensure_ascii=False) + ' .\n')
                if row["kind"] == "semantic_fragment":
                    handle.write(subject + ' co:extractorVersion ' + json.dumps(row["extractorVersion"], ensure_ascii=False) + ' .\n')
                if row["kind"] == "semantic_fragment" and "sourceRelations" in row:
                    privacy_guard.ensure_public_safe(row["sourceRelations"], context_roots=(stage,))
                    handle.write(subject + ' co:sourceRelations ' + json.dumps(_json(row["sourceRelations"]).decode("utf-8"), ensure_ascii=False) + ' .\n')
                if (row.get("category") == "source_documentation" and "sourceText" in row
                        and documentation_bindings is not None):
                    if not documentation_bindings.allows(row):
                        reason = documentation_bindings.failure_reason(row)
                        error = PipelineError(reason)
                        error.documentation_failure = {"phase": "rdf_projection", "reason": reason,
                            "recordId": row.get("id"), "coverage": documentation_bindings.coverage()}
                        raise error
                    claim = pipeline_documentation.RdfDocumentationBindings.claim(row)
                    privacy_guard.ensure_public_safe(claim, context_roots=(stage,))
                    handle.write(subject + ' co:documentationEvidence ' + json.dumps(_json(claim).decode("utf-8"), ensure_ascii=False) + ' .\n')
                span = row.get("span", {"lineStart": row.get("lineStart", 1), "lineEnd": row.get("lineEnd", 1)})
                for key in ("lineStart", "lineEnd"):
                    handle.write(subject + ' co:' + key + ' ' + str(max(1, int(span.get(key, 1)))) + ' .\n')
                handle.write(subject + ' prov:wasDerivedFrom <urn:code-ontology:source:' + row["sourceDigest"] + '> .\n')
                for key in ("subject", "object"):
                    if row.get(key):
                        handle.write(subject + ' co:' + key + ' <urn:code-ontology:record:' + quote(str(row[key]), safe="") + '> .\n')
        handle.flush()
        os.fsync(handle.fileno())
    _atomic(stage / "lineage.ttl", (prefix + '<urn:code-ontology:run:' + run_id + '> a prov:Activity ; prov:wasAssociatedWith <urn:code-ontology:software:pipeline> .\n<urn:code-ontology:software:pipeline> a prov:Agent .\n<urn:code-ontology:snapshot:' + snapshot + '> a prov:Entity ; prov:wasGeneratedBy <urn:code-ontology:run:' + run_id + '> .\n').encode())
    shapes = '''@prefix co: <urn:code-ontology:pipeline:> .
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix prov: <http://www.w3.org/ns/prov#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
co:EvidenceShape a sh:NodeShape ; sh:targetClass co:Assertion, co:PolicyRule, co:Symbol, co:SemanticFragment ;
 sh:property [ sh:path co:path ; sh:minCount 1 ; sh:maxCount 1 ; sh:datatype xsd:string ] ;
 sh:property [ sh:path co:sourceDigest ; sh:minCount 1 ; sh:pattern "^[a-f0-9]{64}$" ] ;
 sh:property [ sh:path co:basis ; sh:minCount 1 ; sh:datatype xsd:string ] ;
 sh:property [ sh:path co:lineStart ; sh:minCount 1 ; sh:datatype xsd:integer ; sh:minInclusive 1 ] ;
 sh:property [ sh:path co:lineEnd ; sh:minCount 1 ; sh:datatype xsd:integer ; sh:minInclusive 1 ] ;
 sh:property [ sh:path prov:wasGeneratedBy ; sh:minCount 1 ; sh:nodeKind sh:IRI ] ;
 sh:property [ sh:path prov:wasDerivedFrom ; sh:minCount 1 ; sh:nodeKind sh:IRI ] .
co:RuleVersionShape a sh:NodeShape ; sh:targetClass co:Assertion, co:PolicyRule ;
 sh:property [ sh:path co:ruleVersion ; sh:minCount 1 ; sh:datatype xsd:string ; sh:minLength 1 ; sh:pattern "[^\\\\s]" ] .
co:SymbolVersionShape a sh:NodeShape ; sh:targetClass co:Symbol ;
 sh:or ( [ sh:class co:SemanticFragment ] [ sh:node co:RuleVersionShape ] ) .
co:SemanticFragmentShape a sh:NodeShape ; sh:targetClass co:SemanticFragment ;
 sh:class co:Symbol ;
 sh:property [ sh:path co:extractorVersion ; sh:minCount 1 ; sh:maxCount 1 ; sh:datatype xsd:string ; sh:minLength 1 ; sh:pattern "[^\\\\s]" ] .
co:RelationShape a sh:NodeShape ; sh:targetSubjectsOf co:predicate ;
 sh:property [ sh:path co:subject ; sh:minCount 1 ; sh:maxCount 1 ; sh:nodeKind sh:IRI ] ;
 sh:property [ sh:path co:predicate ; sh:minCount 1 ; sh:maxCount 1 ; sh:datatype xsd:string ] ;
 sh:property [ sh:path co:object ; sh:maxCount 1 ; sh:nodeKind sh:IRI ] .
'''
    _atomic(stage / "shapes.ttl", shapes.encode())


def _publish(workspace: Path, receipt_path: Path, receipt: dict[str, Any]) -> None:
    current = _state(workspace)
    if current.get("currentSnapshot") not in {receipt["previousSnapshot"], receipt["snapshotId"]}:
        raise PipelineError("catalog_compare_and_swap_conflict")
    directory, manifest, _identities = _generation(workspace, receipt["snapshotId"], receipt["manifestSha256"])
    _validate_local_access_snapshot(workspace, manifest)
    if manifest["workspaceId"] != receipt["workspaceId"] or manifest["previousSnapshot"] != receipt["previousSnapshot"]:
        raise PipelineError("receipt_binding_invalid")
    if current.get("currentSnapshot") != receipt["snapshotId"]:
        _atomic(workspace / "state.json", {"schemaVersion": 1, "currentSnapshot": receipt["snapshotId"],
                "manifestSha256": receipt["manifestSha256"], "sourceLastVerifiedAt": _now()})
    _checkpoint("after_pointer")
    ledger = _load(workspace / "ledger.json", 16 * 1024 * 1024, workspace)
    if not any(row.get("runId") == receipt["runId"] for row in ledger["events"]):
        ledger["events"].append({"runId": receipt["runId"], "snapshotId": receipt["snapshotId"],
                               "manifestSha256": receipt["manifestSha256"], "previousSnapshot": receipt["previousSnapshot"],
                               "createdAt": receipt["createdAt"]})
        _atomic(workspace / "ledger.json", ledger)
    _checkpoint("after_ledger")
    receipt["status"] = "completed"
    _atomic(receipt_path, receipt)


def _git_head(repo):
    """Record local HEAD as context only. Never execute Git, follow gitdir pointers or inspect remotes."""
    root = repo / ".git"
    try:
        head = _read(root / "HEAD", 512, repo).decode("ascii").strip()
        branch = None
        if head.startswith("ref: refs/heads/"):
            ref = head[5:]
            branch = ref[len("refs/heads/"):]
            if (not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./-]{0,99}", branch)
                    or any(x in {"", ".", ".."} for x in branch.split("/")) or ".." in branch):
                return None
            try:
                head = _read(root / ref, 100, repo).decode("ascii").strip()
            except PipelineError as error:
                if str(error) not in {"file_read_failed", "ancestor_unavailable", "file_unavailable"}:
                    return None
                lines = _read(root / "packed-refs", 4 * 1024**2, repo).splitlines()
                matches = [line.split(b" ", 1)[0] for line in lines if line.endswith(b" " + ref.encode())]
                if len(matches) != 1:
                    return None
                head = matches[0].decode("ascii")
            try:
                privacy_guard.ensure_public_safe(branch, context_roots=(repo,))
            except privacy_guard.PrivacyError:
                branch = None
        if re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", head):
            return {"commit": head, "branch": branch, "headOnly": True}
    except (OSError, PipelineError, UnicodeError):
        pass
    return None


def _source_batch(files, workers, parse, pool):
    # Limit in-flight work to one ordered batch. Only the coordinator writes,
    # handles errors, resolves Java links or applies disclosure permissions.
    if pool is None:
        for path, info in files.items():
            yield path, info, None
        return
    from itertools import islice
    pending = iter(files.items())
    while True:
        batch = list(islice(pending, workers))
        if not batch:
            break
        jobs = [(path, info, pool.submit(parse, path, info)) for path, info in batch]
        yield from jobs


def _failed_facts(relative, info, error):
    """Preserve file identity only for failures and safe catalog exclusions."""
    excluded = isinstance(error, adapters.ExcludedXmlDeclaration)
    outcome = 'excluded' if excluded else 'failed'
    reason=str(error)
    if not re.fullmatch(r'[a-z_]{1,100}',reason):reason='source_parser_or_declaration_failure'
    module_path=relative.split('/',1)[0] if '/' in relative else '.'
    module=adapters.identifier('module',module_path)
    base={'path':relative,'sourceDigest':info['digest'],'language':info['language'],
          'module':module,'modulePath':module_path,'span':{'lineStart':1,'lineEnd':1},
          'basis':'declared','status':'analysis_' + outcome,'ruleVersion':adapters.ADAPTER_VERSION}
    record={**base,'id':adapters.identifier('file',relative),'kind':'symbol','name':Path(relative).name,'type':'File'}
    failure={**base,'id':adapters.identifier('file-exclusion' if excluded else 'file-failure',relative,info['digest']),
             'kind':'framework','name':'SourceAnalysisExclusion' if excluded else 'SourceAnalysisFailure','reason':reason,
             'semanticComplete':False,'semanticDenominator':'UNKNOWN','runtimeVerified':False}
    return {**base,'records':[record,failure],'imports':[],'exports':[],
            'analysisOutcome':{'status':outcome,'reason':reason},
            'coverage':{'syntax':outcome,'semanticComplete':False,'reason':reason}}


def _build(workspace: Path, config: dict[str, Any], files: dict[str, Any], discovery: dict[str, int],
           spec: str, *, cancel: Any = None, resume: tuple[Path, dict[str, Any]] | None = None,
           force_reparse: bool = False, literal_review=None, documentation_review=None, local_source_access=None) -> dict[str, Any]:
    import pipeline_policy
    import pipeline_documentation
    import policy_semantics
    from source_lexical import decode_source
    source_relation_context = policy_semantics.SourceRelationBuildContext()
    def reusable_relations(facts):
        return all(relation.get("admissibility", {}).get("status") != "pending_emitted_ir"
            for row in facts.get("semantics", {}).get("fragments", [])
            for relation in row.get("sourceRelations", {}).get("relations", []))
    repo = _directory(config["repositoryRoot"])
    budgets = config["budgets"]
    deadline = time.monotonic() + budgets["max_run_seconds"]
    previous = _state(workspace).get("currentSnapshot")
    if resume:
        job, receipt = resume
    else:
        run_id = "run-" + uuid.uuid4().hex
        job = _mkdir(_mkdir(workspace, ".jobs"), run_id)
        receipt = {"schemaVersion": 1, "status": "building", "runId": run_id, "snapshotId": "ps-" + uuid.uuid4().hex,
                   "previousSnapshot": previous, "workspaceId": config["workspaceId"], "createdAt": _now(),
                   "sourceFingerprint": _fingerprint(files), "analysisSpecId": spec, "completedFiles": 0,
                   "discovery": discovery, "forceReparse": force_reparse}
        _atomic(job / "receipt.json", receipt)
    stage = _mkdir(job, "snapshot")
    connections: list[sqlite3.Connection] = []
    old = None
    parsed = reused = resumed = 0
    outcomes = {}
    active_relative = None
    phase = "java_index"
    pool = None
    git_head = _git_head(repo)
    try:
        if previous:
            try:
                old = SnapshotReader(workspace, previous)
                old.__enter__()
            except PipelineError as error:
                if str(error) != "local_source_access_snapshot_invalid": raise
                if old is not None and old.connection is not None: old.connection.close()
                old = None
        java_sources = {}
        for relative, info in files.items():
            if info["language"] != "Java":
                continue
            _cancelled(cancel, deadline)
            raw = _read(repo / relative, budgets["max_source_bytes"], repo)
            if hashlib.sha256(raw).hexdigest() != info["digest"]:
                raise PipelineError("source_changed_before_java_index")
            try:
                java_sources[relative] = decode_source(raw, allow_legacy=True)[0]
            except ValueError:
                active_relative = relative
                raise PipelineError("source_encoding_unsupported") from None
        encodings={p:i.get('encoding','utf-8') for p,i in files.items() if i['language']=='Java'}
        scoped_java = None
        if config.get('javaScope','global') == 'lexical-module':
            from pipeline_java_scopes import build_scoped_indexes
            scoped_java=build_scoped_indexes(java_sources,source_encodings=encodings,lazy=True)
            receipt['javaScopeCoverage']=scoped_java.coverage
            java_index=None
        else:
            java_index = core.build_java_index(java_sources, source_encodings=encodings)
        java_sources.clear()
        for index in range(budgets["partition_count"]):
            connections.append(_connect(stage / f"part-{index:02d}.sqlite"))
        count = sum(row.execute("SELECT count(*) FROM records").fetchone()[0] for row in connections)
        completed_since_flush = 0
        def parse(relative, info):
            raw = _read(repo / relative, budgets["max_source_bytes"], repo)
            if hashlib.sha256(raw).hexdigest() != info["digest"]:
                raise PipelineError("source_changed_during_analysis")
            try:
                source, source_encoding = decode_source(raw, allow_legacy=info["language"] in {"Java", "JavaScript", "UI", "Style"})
            except ValueError:
                raise PipelineError("source_encoding_unsupported") from None
            if source_encoding != "utf-8" and any(x is not None for x in (literal_review, documentation_review, local_source_access)):
                # Occurrence permissions currently bind UTF-8 byte spans.
                # Never reinterpret them against a different wire encoding.
                raise PipelineError("review_requires_original_utf8_source")
            facts = adapters.analyze_file(relative, source, info["digest"], resource_key=_read(workspace / ".resource-key", 64, workspace),
                max_records=budgets["max_file_records"], max_ast_nodes=budgets["max_ast_nodes"],max_source_bytes=budgets['max_source_bytes'])
            return source, source_encoding, facts

        workers = 1 if previous or resume else min(budgets["workers"], max(1, len(files)))
        if workers > 1:
            from concurrent.futures import ThreadPoolExecutor
            pool = ThreadPoolExecutor(max_workers=workers)
        for relative, info, prepared in _source_batch(files, workers, parse, pool):
            phase = "file_analysis"
            active_relative = relative
            db = connections[_partition(relative, len(connections))]
            try:
                if info['language']=='Java' and scoped_java is not None:
                    java_index=scoped_java.for_file(relative)
                _cancelled(cancel, deadline)
                db = connections[_partition(relative, len(connections))]
                existing = db.execute("SELECT digest,facts FROM files WHERE path=?", (relative,)).fetchone()
                if literal_review is None and documentation_review is None and local_source_access is None and existing and existing[0] == info["digest"] and reusable_relations(json.loads(existing[1])) and (info["language"] != "Java" or json.loads(existing[1]).get("javaIndexHash") == java_index.fingerprint):
                    resumed += 1
                    outcomes[relative] = json.loads(existing[1]).get("analysisOutcome", {"status": "analyzed", "reason": None})
                    continue
                facts = old.file_facts(relative) if literal_review is None and documentation_review is None and local_source_access is None and old and not receipt.get("forceReparse", False) and old.metadata["analysisSpecId"] == spec else None
                if facts is not None and facts["sourceDigest"] == info["digest"] and reusable_relations(facts) and (info["language"] != "Java" or facts.get("javaIndexHash") == java_index.fingerprint):
                    reused += 1
                else:
                    source, source_encoding, facts = prepared.result() if prepared else parse(relative, info)
                    if source_encoding != "utf-8":
                        facts["sourceEncoding"] = source_encoding
                        facts["coverage"]["sourceCoordinates"] = "original_decoded_characters_and_lines_with_raw_byte_digest"
                    if info["language"] == "Java":
                        import pipeline_java
                        import policy_semantics
                        facts = pipeline_java.enrich(facts, java_index)
                        if scoped_java is not None:
                            facts['coverage']['javaScope']={'mode':'lexical-module','scope':java_index.identity_scope,
                                'crossModuleClasspath':'UNKNOWN','fileFallback': '/file:' in java_index.identity_scope}
                        facts["semantics"] = policy_semantics.extract_semantics(source, "Java", relative, info["digest"],
                            max_fragments=min(policy_semantics.MAX_FRAGMENTS,budgets["max_file_records"]),
                            java_type_context=pipeline_java.semantic_type_context(facts, java_index),
                            literal_review=literal_review, defer_external_dependencies=True,
                            source_relation_context=source_relation_context, source_encoding=source_encoding)
                        if literal_review is not None:
                            facts["semantics"]["coverage"]["literalReview"] = literal_review.coverage(path=relative)
                        if facts["semantics"]["coverage"].get("inventoryComplete") is not True:
                            outcomes[relative] = {"status": "failed", "reason": "semantic_fragment_inventory_incomplete"}
                            error = PipelineError("semantic_fragment_inventory_incomplete")
                            error.semantic_failure = {"path": relative, "sourceDigest": info["digest"],
                                "sourceSpan": facts["semantics"]["sourceSpan"],
                                "omissions": facts["semantics"]["omissions"],
                                "coverage": facts["semantics"]["coverage"]}
                            raise error
                    facts["documentation"] = pipeline_documentation.extract_documentation(
                        source, info["language"], relative, info["digest"], review=documentation_review, local_access=local_source_access,
                        source_encoding=source_encoding, max_fragments=min(pipeline_documentation.MAX_FRAGMENTS,max(0, budgets["max_file_records"] -
                            len(facts.get("semantics", {}).get("fragments", [])) -
                            len(facts.get("semantics", {}).get("omissions", [])))))
                    if documentation_review is not None:
                        facts["documentation"]["coverage"]["documentationReview"] = documentation_review.coverage(path=relative)
                    if facts["documentation"]["coverage"].get("inventoryComplete") is not True:
                        outcomes[relative] = {"status": "failed", "reason": "documentation_inventory_incomplete"}
                        error = PipelineError("documentation_inventory_incomplete")
                        error.documentation_failure = {"path": relative, "sourceDigest": info["digest"],
                            "sourceSpan": facts["documentation"]["sourceSpan"], "omissions": facts["documentation"]["omissions"],
                            "coverage": facts["documentation"]["coverage"]}
                        raise error
                    facts["policy"] = pipeline_policy.extract_policy_rules(source, info["language"], relative, info["digest"],
                        max_rules=min(256, budgets["max_policy_rules"]), max_ast_nodes=budgets["max_ast_nodes"],
                        max_source_bytes=budgets['max_source_bytes'], source_encoding=source_encoding,
                        max_declarations=min(256,max(0,budgets['max_file_records']-
                            sum(len(facts.get(kind,{}).get(key,[])) for kind in ('semantics','documentation') for key in ('fragments','omissions')))))
                    declaration_coverage=facts['policy']['coverage'].get('sourceDeclarationCoverage',{})
                    if declaration_coverage.get('omittedDeclarations',0):
                        outcomes[relative]={'status':'failed','reason':'policy_declaration_inventory_incomplete'}
                        error=PipelineError('policy_declaration_inventory_incomplete')
                        error.semantic_failure={'path':relative,'sourceDigest':info['digest'],
                            'sourceSpan':None,'omissions':[],'coverage':declaration_coverage}
                        raise error
                    privacy_guard.ensure_public_safe(facts, context_roots=(repo, workspace))
                    parsed += 1
            except (adapters.AdapterError, core.DuplicateDeclarationError, policy_semantics.SemanticError,
                    pipeline_documentation.DocumentationReviewError, PipelineError) as error:
                retainable=(not isinstance(error, PipelineError) or str(error) in {
                    'semantic_fragment_inventory_incomplete','documentation_inventory_incomplete',
                    'policy_declaration_inventory_incomplete'})
                if not isinstance(error, adapters.ExcludedXmlDeclaration) and (
                        config.get('failureMode') != 'retain' or not retainable):
                    raise
                facts=_failed_facts(relative,info,error)
                privacy_guard.ensure_public_safe(facts,context_roots=(repo,workspace))
                parsed+=1
            replaced_count = db.execute("SELECT count(*) FROM records WHERE path=?", (relative,)).fetchone()[0]
            count += _write_facts(db, facts) - replaced_count
            outcomes[relative] = facts.get("analysisOutcome", {"status": "analyzed", "reason": None})
            receipt["completedFiles"] = parsed + reused + resumed
            completed_since_flush += 1
            if completed_since_flush >= 64:
                for connection in connections:
                    connection.commit()
                _atomic(job / "receipt.json", receipt)
                completed_since_flush = 0
            _checkpoint("after_file")
            if count > budgets["max_records"]:
                raise PipelineError("record_budget_exceeded")
            if completed_since_flush == 0 and sum(path.stat().st_size for path in stage.iterdir() if path.is_file()) > budgets["max_output_bytes"]:
                raise PipelineError("output_budget_exceeded")
        active_relative = None
        phase = "semantic_dependencies"
        if old:
            old.__exit__(None, None, None)
            old = None
        _cancelled(cancel, deadline)
        _finalize_semantic_dependencies(connections, cancel, deadline, literal_review, source_relation_context)
        for connection in connections:
            connection.commit()
        _atomic(job / "receipt.json", receipt)
        scratch = stage / ".resolution.sqlite"
        # This derived index is rebuildable; remove interrupted scratch state
        # without touching authoritative per-file partitions or their journals.
        for name in (".resolution.sqlite", ".resolution.sqlite-journal", ".resolution.sqlite-wal", ".resolution.sqlite-shm"):
            abandoned = stage / name
            if abandoned.exists() or abandoned.is_symlink():
                _hash_file(abandoned)
                abandoned.unlink()
        phase = "source_relationships"
        resolution = _resolve(connections, scratch, cancel, deadline)
        phase = "coverage_aggregation"
        policy = _policy_snapshot(connections, receipt["snapshotId"], receipt["createdAt"], budgets["max_policy_rules"], cancel, deadline)
        semantic_coverage = _semantic_coverage(connections, cancel, deadline)
        documentation_coverage = _documentation_coverage(connections, cancel, deadline)
        if (discovery.get("unsupportedFiles") or discovery.get("excludedFiles") or discovery.get("excludedDirectories")
                or any(value["status"] == "excluded" for value in outcomes.values())):
            policy["coverage"]["complete"] = False
            policy["coverage"]["unknownDenominator"] = True
            policy["coverage"]["reasons"].append("excluded_or_unsupported_source_scope")
            policy["rulesetDigest"] = pipeline_policy.policy_ruleset_digest(policy)
        privacy_guard.ensure_public_safe(policy, context_roots=(repo, workspace))
        _atomic(stage / "policy.json", policy)
        _atomic(stage / "source-manifest.json", {**({"git": git_head} if git_head else {}), "files": files, "scopeDigest": discovery["inventory"]["scopeDigest"]})
        import source_inventory
        source_coverage = source_inventory.finish(discovery["inventory"], outcomes)
        if literal_review is not None:
            source_coverage["literalReview"] = literal_review.coverage()
            for entry in source_coverage["entries"]:
                reviewed = literal_review.coverage(path=entry.get("path"))
                if reviewed["requestedEntries"]:
                    entry["literalReview"] = reviewed
        if documentation_review is not None:
            source_coverage["documentationReview"] = documentation_review.coverage()
            for entry in source_coverage["entries"]:
                reviewed = documentation_review.coverage(path=entry.get("path"))
                if reviewed["requestedEntries"]:
                    entry["documentationReview"] = reviewed
        if local_source_access is not None:
            source_coverage["localSourceAccess"] = local_source_access.coverage()
        documentation_bindings = None
        if documentation_review is not None or local_source_access is not None:
            def documentation_rows():
                for db in connections:
                    for (encoded,) in db.execute("SELECT payload FROM records WHERE kind='semantic_fragment' ORDER BY id"):
                        yield json.loads(encoded)
            documentation_bindings = pipeline_documentation.RdfDocumentationBindings(documentation_rows(),
                review=documentation_review, local_access=local_source_access)
        phase = "rdf_projection"
        _rdf(stage, connections, receipt["snapshotId"], receipt["runId"], cancel, deadline,
            documentation_bindings=documentation_bindings)
        if documentation_bindings is not None:
            source_coverage["rdfDocumentationEvidence"] = documentation_bindings.coverage()
            documentation_coverage["rdfEvidence"] = documentation_bindings.coverage()
        _atomic(stage / "coverage.json", source_coverage)
        record_count = sum(db.execute("SELECT count(*) FROM records").fetchone()[0] for db in connections)
        if record_count > budgets["max_records"]:
            raise PipelineError("record_budget_exceeded")
        phase = "partition_integrity"
        for db in connections:
            db.commit()
            if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise PipelineError("sqlite_integrity_failed")
            db.close()
        connections.clear()
        phase = "source_recheck"
        _checkpoint("before_source_recheck")
        checked, checked_discovery = _discover(repo, config["sourceRoots"], budgets, cancel, deadline,inventory_policy=config.get('inventoryPolicy'),retain_failures=config.get('failureMode')=='retain')
        _, current_config = _config(workspace)
        inventory_digest = _analysis_inventory_digest(discovery)
        if git_head != _git_head(repo):
            raise PipelineError("git_head_changed_during_analysis")
        if checked != files or _analysis_inventory_digest(checked_discovery) != inventory_digest or _spec(config) != spec or current_config != config:
            raise PipelineError("source_or_generator_changed_during_analysis")
        source_coverage["inventoryRecheck"] = _inventory_recheck(discovery, checked_discovery)
        _atomic(stage / "coverage.json", source_coverage)
        if local_source_access is not None:
            _local_source_access(workspace, config, files, discovery)
        phase = "artifact_seal"
        artifacts = {}
        output_size = 0
        for path in sorted(stage.iterdir()):
            if path.name == "manifest.json":
                continue
            digest, size, _ = _hash_file(path)
            output_size += size
            if output_size > budgets["max_output_bytes"]:
                raise PipelineError("output_budget_exceeded")
            artifacts[path.name] = {"sha256": digest, "bytes": size}
        manifest = {**({"git": git_head} if git_head else {}), "schemaVersion": 1, "workspaceId": config["workspaceId"], "snapshotId": receipt["snapshotId"],
                    "previousSnapshot": receipt["previousSnapshot"], "analysisSpecId": spec,
                    "javaStaticModel": adapters.core._load_bundled_helper("policy_java_platform").MODEL,
                    "sourceFingerprint": receipt["sourceFingerprint"], "createdAt": receipt["createdAt"],
                    "sourceLastVerifiedAt": _now(), "artifacts": artifacts, "recordCount": record_count,
                    "partitionCount": budgets["partition_count"], "rulesetDigest": policy["rulesetDigest"],
                    "coverage": {**{k:v for k,v in discovery.items() if k != "inventory"},
                                 "scopeDigest": source_coverage["scopeDigest"], "sourceProcessing": source_coverage["summary"],
                                 "excludedFiles": source_coverage["summary"]["counts"].get("excluded", 0),
                                 "analysisInventoryDigest": inventory_digest, "inventoryRecheck": source_coverage["inventoryRecheck"],
                                 "completeness": "PARTIAL", "analyzedFiles": sum(v["status"]=="analyzed" for v in outcomes.values()), "failedFiles": sum(v["status"]=="failed" for v in outcomes.values()), "semanticComplete": False,
                                 "runtimeStatus": "runtime_unknown", "resolution": resolution,
                                 "semantics": semantic_coverage,
                                 "documentation": documentation_coverage,
                                 **({"literalReview": literal_review.summary()} if literal_review is not None else {}),
                                 **({"documentationReview": documentation_review.summary()} if documentation_review is not None else {}),
                                 "calls": scoped_java.summary() if scoped_java is not None else {k:v for k,v in java_index.summary().items() if k != "callsites"}},
                    "buildStats": {"parsedFiles": parsed, "reusedFiles": reused, "resumedFiles": resumed,
                                   "resolutionRebuilt": True, "workers": workers},
                    "rdfValidation": {"structural": "emitted", "independentParser": "not_run", "shacl": "not_run"},
                    "durability": "file_flush_only" if os.name == "nt" else "file_and_directory_fsync"}
        if local_source_access is not None:
            manifest["localSourceAccess"] = local_source_access.binding()
        privacy_guard.ensure_public_safe(manifest, context_roots=(repo, workspace))
        _atomic(stage / "manifest.json", manifest)
        _checkpoint("after_manifest")
        receipt["manifestSha256"] = hashlib.sha256(_json(manifest)).hexdigest()
        receipt["status"] = "prepared"
        _atomic(job / "receipt.json", receipt)
        _checkpoint("after_prepared_receipt")
        destination = _mkdir(workspace, "snapshots") / receipt["snapshotId"]
        if destination.exists():
            raise PipelineError("snapshot_already_exists")
        os.replace(stage, destination)
        _sync_dir(destination.parent)
        _checkpoint("after_snapshot_rename")
        phase = "publication"
        _publish(workspace, job / "receipt.json", receipt)
        result = status(workspace)
        result["status"] = "created" if previous is None else "updated"
        return result
    except PipelineCancelled:
        import source_inventory
        _atomic(workspace / "last-coverage-attempt.json", source_inventory.finish(discovery["inventory"], outcomes))
        if receipt["status"] == "building":
            receipt["status"] = "paused"
            _atomic(job / "receipt.json", receipt)
        raise
    except (PipelineError, adapters.AdapterError, privacy_guard.PrivacyError, core.OntologyError,
            pipeline_documentation.DocumentationReviewError, pipeline_policy.PolicyError, sqlite3.Error) as exc:
        import source_inventory
        if active_relative:
            if outcomes.get(active_relative, {}).get("status") != "failed":
                reason = 'policy_' + exc.code if isinstance(exc, pipeline_policy.PolicyError) else 'parse_encoding_privacy_or_resource_failure'
                if isinstance(exc, (adapters.AdapterError, PipelineError)) and re.fullmatch(r"[a-z_]{1,90}", str(exc)):
                    reason = str(exc)
                outcomes[active_relative] = {"status": "failed", "reason": reason}
        if active_relative and not isinstance(exc, privacy_guard.PrivacyError):
            exc.source_failure = (active_relative, outcomes[active_relative]["reason"])
        attempt = source_inventory.finish(discovery["inventory"], outcomes)
        if hasattr(exc, "semantic_failure"):
            attempt["semanticFailures"] = [exc.semantic_failure]
        if hasattr(exc, "documentation_failure"):
            attempt["documentationFailures"] = [exc.documentation_failure]
        _atomic(workspace / "last-coverage-attempt.json", attempt)
        if receipt["status"] == "building":
            receipt["status"] = "failed"
            code = str(exc) if isinstance(exc, PipelineError) else (
                "policy_" + exc.code if isinstance(exc, pipeline_policy.PolicyError) else "source_validation_failed")
            receipt["failure"] = {"phase": phase,
                "code": code if re.fullmatch(r"[a-z0-9_]{1,100}", code) else "source_validation_failed"}
            _atomic(job / "receipt.json", receipt)
        raise
    finally:
        if pool is not None:
            pool.shutdown(wait=True, cancel_futures=True)
        for db in connections:
            db.close()
        if old:
            old.__exit__(None, None, None)


def initialize(repo_path: str | Path, workspace_path: str | Path, source_roots=None, *, label=None,
               prepare_workspace=None, literal_review=None, documentation_review=None, local_source_access=None,
               inventory_policy=None, java_scope="global", failure_mode="strict", **budgets) -> dict[str, Any]:
    # Trusted in-process initialization hook, never a model-supplied callable.
    # ACL provisioning must precede the first recoverable analysis checkpoint.
    if prepare_workspace is not None and not callable(prepare_workspace):
        raise PipelineError("workspace_preparation_invalid")
    repo = _directory(repo_path)
    raw = Path(workspace_path).expanduser()
    parent = _directory(raw.parent)
    workspace = parent / raw.name
    if workspace.exists() or workspace.is_symlink() or core._is_relative_to(workspace, repo) or core._is_relative_to(repo, workspace):
        raise PipelineError("new_workspace_boundary_invalid")
    try:
        roots = core.normalize_source_roots(repo, source_roots)
    except core.OntologyError:
        raise PipelineError("source_scope_invalid") from None
    if label is None:
        label = repo.name if re.fullmatch(r"[\w][\w. -]{0,119}", repo.name) else "Local ontology"
        try:
            privacy_guard.ensure_public_safe(label, context_roots=(repo,))
        except privacy_guard.PrivacyError:
            label = "Local ontology"
    config = {"schemaVersion": 1, "mode": "pipeline", "workspaceId": "pw-" + uuid.uuid4().hex,
              "repositoryRoot": str(repo), "repositoryLabel": label, "sourceRoots": roots,
              "budgets": _budgets(budgets)}
    if java_scope not in {'global','lexical-module'}:raise PipelineError('java_scope_invalid')
    if java_scope!='global':config['javaScope']=java_scope
    if failure_mode not in {'strict','retain'}:raise PipelineError('failure_mode_invalid')
    if failure_mode!='strict':config['failureMode']=failure_mode
    if inventory_policy is not None:
        from inventory_policy import validate
        config["inventoryPolicy"] = validate(inventory_policy)
    if not isinstance(label, str) or not 1 <= len(label) <= 120:
        raise PipelineError("repository_label_invalid")
    privacy_guard.ensure_public_safe(label, context_roots=(repo,))
    workspace.mkdir(mode=0o700)
    _mkdir(workspace, ".jobs")
    _mkdir(workspace, "snapshots")
    _atomic(workspace / "pipeline.json", config)
    _atomic(workspace / ".resource-key", os.urandom(32))
    _atomic(workspace / "state.json", {"schemaVersion": 1, "currentSnapshot": None})
    _atomic(workspace / "ledger.json", {"schemaVersion": 1, "events": []})
    if prepare_workspace is not None:
        prepare_workspace(workspace)
    return sync(workspace, literal_review=literal_review, documentation_review=documentation_review, local_source_access=local_source_access)


def revoke_local_source_access(workspace_path):
    """Immediate local revocation; never open source or regenerate a snapshot."""
    workspace, _ = _config(workspace_path)
    with _lock(workspace):
        _, config = _config(workspace)
        existed = config.pop("localSourceAccess", None) is not None
        _atomic(workspace / "pipeline.json", config)
        return {"status": "local_source_access_revoked", "workspaceId": config["workspaceId"],
            "snapshotId": _state(workspace).get("currentSnapshot"), "permissionRemoved": existed,
            "sourceAccess": "not_read", "generationPerformed": False,
            "capturedSnapshotAccess": "blocked_until_current_permission_matches"}


def sync(workspace_path: str | Path, *, force: bool = False, cancel: Any = None,
         literal_review=None, clear_literal_review: bool = False,
         documentation_review=None, clear_documentation_review: bool = False,
         local_source_access=None, clear_local_source_access: bool = False) -> dict[str, Any]:
    if local_source_access is not None and clear_local_source_access:
        raise PipelineError("local_source_access_options_conflict")
    if clear_local_source_access:
        return revoke_local_source_access(workspace_path)
    workspace, config = _config(workspace_path)
    with _lock(workspace):
        _, config = _config(workspace)
        if _receipts(workspace):
            raise PipelineError("pending_run_requires_recovery")
        repo = _directory(config["repositoryRoot"])
        try:
            files, counts = _discover(repo, config["sourceRoots"], config["budgets"], cancel,
                                      time.monotonic() + config["budgets"]["max_run_seconds"],
                                      inventory_policy=config.get("inventoryPolicy"),retain_failures=config.get("failureMode")=="retain")
        except PipelineError as exc:
            if hasattr(exc, "inventory"):
                _atomic(workspace / "last-coverage-attempt.json", exc.inventory)
            raise
        if literal_review is not None and clear_literal_review:
            raise PipelineError("literal_review_options_conflict")
        if documentation_review is not None and clear_documentation_review:
            raise PipelineError("documentation_review_options_conflict")
        if local_source_access is not None and clear_local_source_access:
            raise PipelineError("local_source_access_options_conflict")
        selected_config = dict(config)
        if local_source_access is not None: selected_config["localSourceAccess"] = local_source_access
        elif clear_local_source_access: selected_config.pop("localSourceAccess", None)
        if literal_review is not None:
            selected_config["literalReview"] = literal_review
        elif clear_literal_review:
            selected_config.pop("literalReview", None)
        if documentation_review is not None:
            selected_config["documentationReview"] = documentation_review
        elif clear_documentation_review:
            selected_config.pop("documentationReview", None)
        try:
            review = _literal_review(selected_config, files)
            document_review = _documentation_review(selected_config, files)
            source_access = _local_source_access(workspace, selected_config, files, counts)
        except PipelineError as exc:
            _review_attempt(workspace, counts, files, exc)
            raise
        if selected_config != config:
            if len(_json(selected_config)) > 1024 * 1024:
                raise PipelineError("literal_review_config_budget_exceeded")
            _atomic(workspace / "pipeline.json", selected_config)
            config = selected_config
        spec = _spec(config)
        current = _state(workspace)
        if current.get("currentSnapshot"):
            try:
                with SnapshotReader(workspace, current["currentSnapshot"]) as reader:
                    same_discovery = all(reader.metadata["coverage"].get(key, 0) == counts.get(key, 0)
                                         for key in ("detectedFiles", "sourceBytes", "unsupportedFiles", "excludedFiles", "excludedDirectories"))
                    inventory_matches = (reader.metadata["coverage"].get("analysisInventoryDigest") == _analysis_inventory_digest(counts)
                        if reader.metadata["coverage"].get("analysisInventoryDigest") else
                        same_discovery and reader.metadata["coverage"].get("scopeDigest") == counts["inventory"]["scopeDigest"])
                    if not force and inventory_matches and reader.metadata.get("git") == _git_head(repo) and reader.metadata["sourceFingerprint"] == _fingerprint(files) and reader.metadata["analysisSpecId"] == spec:
                        current["sourceLastVerifiedAt"] = _now()
                        _atomic(workspace / "state.json", current)
                        result = dict(reader.metadata)
                        result.update(status="no_change", workspaceId=config["workspaceId"], sourceLastVerifiedAt=current["sourceLastVerifiedAt"])
                        return result
            except PipelineError as error:
                if str(error) != "local_source_access_snapshot_invalid": raise
        return _build(workspace, config, files, counts, spec, cancel=cancel, force_reparse=force, literal_review=review, documentation_review=document_review, local_source_access=source_access)


def recover(workspace_path: str | Path, *, cancel: Any = None) -> dict[str, Any]:
    workspace, config = _config(workspace_path)
    with _lock(workspace):
        pending = _receipts(workspace)
        if len(pending) > 1:
            raise PipelineError("multiple_pending_runs")
        if not pending:
            result = status(workspace)
            result["recoveredRunCount"] = 0
            return result
        job, receipt = pending[0]
        if receipt.get("workspaceId") != config["workspaceId"]:
            raise PipelineError("receipt_workspace_invalid")
        files, counts = _discover(_directory(config["repositoryRoot"]), config["sourceRoots"], config["budgets"], cancel,inventory_policy=config.get('inventoryPolicy'),retain_failures=config.get('failureMode')=='retain')
        spec = _spec(config)
        if receipt["sourceFingerprint"] != _fingerprint(files) or receipt["analysisSpecId"] != spec or _analysis_inventory_digest(receipt["discovery"]) != _analysis_inventory_digest(counts):
            if _state(workspace).get("currentSnapshot") == receipt["snapshotId"]:
                _publish(workspace, job / "receipt.json", receipt)
            else:
                receipt["status"] = "abandoned_source_changed"
                _atomic(job / "receipt.json", receipt)
            return {"status": "recovery_finished_source_changed", "workspaceId": config["workspaceId"],
                    "snapshotId": _state(workspace).get("currentSnapshot"), "recoveredRunCount": 1}
        if receipt["status"] == "prepared":
            destination = workspace / "snapshots" / receipt["snapshotId"]
            if not destination.exists():
                staged = _directory(job / "snapshot")
                raw = _read(staged / "manifest.json", 2 * 1024 * 1024, workspace)
                if hashlib.sha256(raw).hexdigest() != receipt["manifestSha256"]:
                    raise PipelineError("prepared_manifest_integrity_failed")
                os.replace(staged, destination)
                _sync_dir(destination.parent)
            _publish(workspace, job / "receipt.json", receipt)
            result = status(workspace)
        else:
            if _state(workspace).get("currentSnapshot") != receipt["previousSnapshot"]:
                raise PipelineError("recovery_predecessor_conflict")
            receipt["status"] = "building"
            _atomic(job / "receipt.json", receipt)
            try:
                review = _literal_review(config, files)
                document_review = _documentation_review(config, files)
                source_access = _local_source_access(workspace, config, files, counts)
            except PipelineError as exc:
                _review_attempt(workspace, counts, files, exc)
                raise
            result = _build(workspace, config, files, counts, spec, cancel=cancel, resume=(job, receipt), literal_review=review, documentation_review=document_review, local_source_access=source_access)
        result["recoveredRunCount"] = 1
        return result


READER_BOUNDED_MEMORY_POLICY = "bounded_memory_v1"
READER_SQLITE_HEAP_MAX = 128 * 1024 * 1024


def configure_reader_resource_policy(connection, resource_policy=None):
    """Explicit fresh-child reader policy; never set a process heap limit."""
    if resource_policy is None: return None
    if type(resource_policy) is not str or resource_policy != READER_BOUNDED_MEMORY_POLICY:
        raise PipelineError("reader_resource_policy_invalid")
    try:
        row = connection.execute("PRAGMA hard_heap_limit").fetchone()
        if row is None or len(row) != 1 or type(row[0]) is not int or not 0 < row[0] <= READER_SQLITE_HEAP_MAX:
            raise PipelineError("reader_resource_policy_heap_unavailable")
        compiled = [value[0] for value in connection.execute("PRAGMA compile_options").fetchall()
            if len(value) == 1 and isinstance(value[0], str) and value[0].startswith("TEMP_STORE=")]
        if len(compiled) != 1 or compiled[0] not in {"TEMP_STORE=1", "TEMP_STORE=2", "TEMP_STORE=3"}:
            raise PipelineError("reader_resource_policy_unsupported")
        connection.execute("PRAGMA temp_store=MEMORY")
        if connection.execute("PRAGMA temp_store").fetchone() != (2,):
            raise PipelineError("reader_resource_policy_unsupported")
    except (sqlite3.DatabaseError, MemoryError):
        raise PipelineError("reader_resource_policy_unsupported") from None
    return {"policy": resource_policy, "hardHeapLimit": row[0], "tempStore": 2}


class SnapshotReader:
    """A verified, pinned read session; verification is amortized over pages."""
    def __init__(self, workspace_path: str | Path, snapshot_id: str | None = None, *, resource_policy=None):
        if resource_policy is not None and (type(resource_policy) is not str or resource_policy != READER_BOUNDED_MEMORY_POLICY):
            raise PipelineError("reader_resource_policy_invalid")
        self.resource_policy = resource_policy
        self.workspace, self.config = _config(workspace_path)
        state = _state(self.workspace)
        self.snapshot_id = snapshot_id or state.get("currentSnapshot")
        if not self.snapshot_id:
            raise PipelineError("no_completed_snapshot")
        if self.snapshot_id == state.get("currentSnapshot"):
            expected = state.get("manifestSha256")
        else:
            ledger = _load(self.workspace / "ledger.json", 16 * 1024 * 1024, self.workspace)
            event = next((x for x in ledger["events"] if x["snapshotId"] == self.snapshot_id), None)
            if event is None:
                raise PipelineError("snapshot_not_published")
            expected = event["manifestSha256"]
        self.directory, self.metadata, self.identities = _generation(self.workspace, self.snapshot_id, expected)
        _validate_local_access_snapshot(self.workspace, self.metadata)
        if self.metadata["workspaceId"] != self.config["workspaceId"]:
            raise PipelineError("snapshot_workspace_mismatch")
        self.metadata = dict(self.metadata)
        self.metadata.update(workspaceId=self.config["workspaceId"], sourceAccess="not_read", freshness="not_checked")
        if self.snapshot_id == state.get("currentSnapshot"):
            self.metadata["sourceLastVerifiedAt"] = state.get("sourceLastVerifiedAt", self.metadata.get("sourceLastVerifiedAt"))
        self.connection: sqlite3.Connection | None = None

    def __enter__(self):
        self.connection = sqlite3.connect(":memory:", uri=True)
        try:
            configure_reader_resource_policy(self.connection, self.resource_policy)
        except BaseException:
            self.connection.close(); self.connection = None
            raise
        self.connection.execute("PRAGMA trusted_schema=OFF")
        self.partitions = sorted(name for name in self.metadata["artifacts"] if name.endswith(".sqlite"))
        for i, name in enumerate(self.partitions):
            self.connection.execute(f"ATTACH DATABASE ? AS p{i}", (_uri(self.directory / name),))
        self.connection.execute("PRAGMA query_only=ON")
        self._stable()
        self.relationship_index_available=all(self.connection.execute(
            f"SELECT count(*) FROM p{i}.sqlite_master WHERE type='table' AND name='relationships'").fetchone()[0]==1
            for i in range(len(self.partitions)))
        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            if self.connection:
                self.connection.close()
                self.connection = None
        finally:
            self._stable()

    def _stable(self):
        _validate_local_access_snapshot(self.workspace, self.metadata)
        try:
            _directory(self.directory)
            _ancestors(self.workspace, self.directory / "manifest.json")
            for name, expected in self.identities.items():
                info = (self.directory / name).lstat()
                if _link(info) or core._stable_file_metadata(info) != expected or info.st_nlink != 1:
                    raise PipelineError("pinned_snapshot_changed")
        except OSError:
            raise PipelineError("pinned_snapshot_unavailable") from None

    def _union(self, table="records"):
        return " UNION ALL ".join(f"SELECT * FROM p{i}.{table}" for i in range(len(self.partitions)))

    def _fetch(self, sql: str, values=()):
        if self.connection is None:
            raise PipelineError("reader_session_not_open")
        self._stable()
        try:
            rows = self.connection.execute(sql, values).fetchall()
        except sqlite3.DatabaseError:
            raise PipelineError("snapshot_query_failed") from None
        self._stable()
        return rows

    def query(self, *, kind=None, term="", offset=0, limit=50, module=None, domain=None, record_ids=None,
              subject_id=None,object_id=None,predicate=None,path=None):
        if (type(offset) is not int or not 0 <= offset <= max(1000000,self.config['budgets']['max_records']) or type(limit) is not int or not 1 <= limit <= 200
                or not isinstance(term, str) or len(term) > 200):
            raise PipelineError("query_budget_invalid")
        where, args = [], []
        relation_where=[];relation_args=[]
        for column,value,maximum in (('subject',subject_id,256),('object',object_id,256),('predicate',predicate,100)):
            if value is not None:
                if not isinstance(value,str) or not 1<=len(value)<=maximum:raise PipelineError('relationship_selector_invalid')
                relation_where.append(column+'=?');relation_args.append(value)
        if relation_where:
            if not self.relationship_index_available:raise PipelineError('snapshot_relationship_index_unavailable_reanalyze')
            where.append('id IN (SELECT record_id FROM ('+self._union('relationships')+') WHERE '+' AND '.join(relation_where)+')')
            args.extend(relation_args)
        if path is not None:
            if not isinstance(path,str) or len(path)>1024 or not core._portable_relative_path(path):raise PipelineError('query_path_selector_invalid')
            where.append('path=?');args.append(path)
        if record_ids is not None:
            if not isinstance(record_ids, list) or not 1 <= len(record_ids) <= 100 or any(not isinstance(x, str) or not 1 <= len(x) <= 256 for x in record_ids) or len(set(record_ids)) != len(record_ids):
                raise PipelineError("record_identity_selector_invalid")
            where.append("id IN (" + ",".join("?" for _ in record_ids) + ")")
            args.extend(record_ids)
        for column, value in (("kind", kind), ("module", module)):
            if value is not None:
                if not isinstance(value, str) or len(value) > 256:
                    raise PipelineError("query_selector_invalid")
                where.append(column + "=?")
                args.append(value)
        if term:
            if re.fullmatch(r"-?[0-9]{1,38}(?:\.[0-9]{1,28})?", term):
                self.connection.create_function("has_number", 2, _contains_number, deterministic=True)
                where.append("(instr(lower(name),lower(?))>0 OR CASE WHEN kind IN ('policy_rule','semantic_fragment') THEN has_number(payload,?) ELSE 0 END)")
                args.extend([term, term])
            else:
                where.append("instr(lower(name),lower(?))>0")
                args.append(term)
        if domain is not None:
            if not isinstance(domain, str) or len(domain) > 120:
                raise PipelineError("query_selector_invalid")
            where.append("id IN (SELECT id FROM (" + self._union("domains") + ") WHERE domain=?)")
            args.append(domain)
        expression = " WHERE " + " AND ".join(where) if where else ""
        table = "(" + self._union() + ")"
        total = self._fetch("SELECT count(*) FROM " + table + expression, args)[0][0]
        rows = self._fetch("SELECT payload FROM " + table + expression + " ORDER BY id LIMIT ? OFFSET ?", (*args, limit, offset))
        records = [json.loads(x[0]) for x in rows]
        result = {"snapshotId": self.snapshot_id, "analysisSpecId": self.metadata["analysisSpecId"],
                  "sourceFingerprint": self.metadata["sourceFingerprint"], "scopeDigest": self.metadata["coverage"].get("scopeDigest"),
                  "coverage": self.metadata["coverage"], "records": records, "total": total, "offset": offset,
                  "returned": len(records), "truncated": offset + len(records) < total,
                  "queryDigest": adapters.identifier("query", kind, term, module, domain, sorted(record_ids) if record_ids else None),
                  "nextOffset": offset + len(records) if offset + len(records) < total else None}
        if relation_where or path is not None:
            result['queryDigest']=adapters.identifier('source-relation-query',result['queryDigest'],subject_id,object_id,predicate,path)
        privacy_guard.ensure_public_safe(result, context_roots=(self.workspace,))
        if len(_json(result)) > 2 * 1024 * 1024:
            raise PipelineError("query_response_budget_exceeded")
        return result

    def coverage(self, offset=0, limit=50, *, compact=False):
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 100:
            raise PipelineError("coverage_page_invalid")
        data = _load(self.directory / "coverage.json", 128 * 1024 * 1024, self.directory)
        rows = data["entries"] + data["frontiers"]
        if compact:
            groups = {}
            visible = []
            for row in rows:
                if row.get("reason") != "ignored_directory" or row.get("status") != "excluded":
                    visible.append(row)
                    continue
                prefix = []
                for part in row["path"].split("/"):
                    prefix.append(part)
                    if part.lower() in core.EXCLUDED_DIRECTORIES:
                        break
                name = "/".join(prefix)
                if name not in groups:
                    groups[name] = {"path": name, "status": "excluded", "reason": "ignored_directory", "fileCount": 0}
                    visible.append(groups[name])
                groups[name]["fileCount"] += 1
            rows = visible
        selected = rows[offset:offset+limit]
        next_offset = offset + len(selected) if offset + len(selected) < len(rows) else None
        return {"snapshotId": self.snapshot_id, "sourceFingerprint": self.metadata["sourceFingerprint"],
            "analysisSpecId": self.metadata["analysisSpecId"], "scopeDigest": data["scopeDigest"],
            "summary": data["summary"], "entries": selected, "total": len(rows), "offset": offset,
            **({"literalReview": self.metadata["coverage"]["literalReview"]}
               if self.metadata["coverage"].get("literalReview") is not None else {}),
            **({"documentationReview": self.metadata["coverage"]["documentationReview"]}
               if self.metadata["coverage"].get("documentationReview") is not None else {}),
            "returned": len(selected), "nextOffset": next_offset, "truncated": next_offset is not None,
            "queryDigest": adapters.identifier("source-coverage-compact" if compact else "source-coverage"), "completeness": "PARTIAL"}

    def get_record(self, record_id):
        if not isinstance(record_id, str) or not 1 <= len(record_id) <= 256:
            raise PipelineError("record_selector_invalid")
        rows = self._fetch("SELECT payload FROM (" + self._union() + ") WHERE id=? LIMIT 2", (record_id,))
        if len(rows) > 1:
            raise PipelineError("duplicate_record_identity")
        result = json.loads(rows[0][0]) if rows else None
        privacy_guard.ensure_public_safe(result, context_roots=(self.workspace,))
        return result

    def file_facts(self, relative):
        rows = self._fetch("SELECT facts FROM (" + self._union("files") + ") WHERE path=? LIMIT 2", (relative,))
        return json.loads(rows[0][0]) if len(rows) == 1 else None

    def modules(self, *, offset=0, limit=100):
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 200:
            raise PipelineError("query_budget_invalid")
        rows = self._fetch("SELECT module,count(*) FROM (" + self._union() + ") GROUP BY module ORDER BY module LIMIT ? OFFSET ?", (limit, offset))
        total = self._fetch("SELECT count(DISTINCT module) FROM (" + self._union() + ")")[0][0]
        modules = []
        for mid, count in rows:
            record = self.query(module=mid, limit=1)["records"][0]
            modules.append({"id": mid, "path": record.get("modulePath", "."), "recordCount": count})
        return {"snapshotId": self.snapshot_id, "modules": modules, "total": total,
                "nextOffset": offset + len(modules) if offset + len(modules) < total else None}

    def iter_records(self, *, kind=None, module=None, domain=None, page_size=100) -> Iterator[dict[str, Any]]:
        if type(page_size) is not int or not 1 <= page_size <= 200:
            raise PipelineError("query_budget_invalid")
        where, args = [], []
        for column, value in (("kind", kind), ("module", module)):
            if value is not None:
                if not isinstance(value, str) or len(value) > 256:
                    raise PipelineError("query_selector_invalid")
                where.append(column + "=?")
                args.append(value)
        if domain is not None:
            if not isinstance(domain, str) or len(domain) > 120:
                raise PipelineError("query_selector_invalid")
            where.append("id IN (SELECT id FROM (" + self._union("domains") + ") WHERE domain=?)")
            args.append(domain)
        last = ""
        while True:
            expression = " AND ".join([*where, "id>?"])
            rows = self._fetch("SELECT id,payload FROM (" + self._union() + ") WHERE " + expression + " ORDER BY id LIMIT ?", (*args, last, page_size))
            if not rows:
                return
            for rid, encoded in rows:
                record = json.loads(encoded)
                privacy_guard.ensure_public_safe(record, context_roots=(self.workspace,))
                yield record
                last = rid

    def read_policy_records(self, *, domain=None, max_rules=10000):
        import pipeline_policy
        if type(max_rules) is not int or not 1 <= max_rules <= 10000:
            raise PipelineError("policy_query_budget_invalid")
        self._stable()
        value = _load(self.directory / "policy.json", 64 * 1024 * 1024, self.workspace)
        if pipeline_policy.policy_ruleset_digest(value) != value.get("rulesetDigest"):
            raise PipelineError("policy_ruleset_integrity_failed")
        value["sourceLastVerifiedAt"] = self.metadata.get("sourceLastVerifiedAt", value.get("sourceLastVerifiedAt"))
        if len(value["rules"]) > max_rules:
            raise PipelineError("policy_complete_evaluation_budget_exceeded")
        if domain is not None:
            if not isinstance(domain, str) or not 1 <= len(domain) <= 120:
                raise PipelineError("query_selector_invalid")
            value["rules"] = [r for r in value["rules"] if domain in _domains(r)]
            evidence_ids = {eid for rule in value["rules"] for eid in rule.get("sourceAssertionIds", [])}
            value["evidence"] = [e for e in value["evidence"] if e["id"] in evidence_ids]
            # Do not infer a closed domain from filtered classifications.
            value["coverage"] = {**value["coverage"], "complete": False, "unknownDenominator": True,
                                 "analyzedRules": len(value["rules"]),
                                 "reasons": [*value["coverage"].get("reasons", []), "domain_filter_not_coverage_closure"]}
            value["rulesetDigest"] = pipeline_policy.policy_ruleset_digest(value)
        privacy_guard.ensure_public_safe(value, context_roots=(self.workspace,))
        self._stable()
        return value


def open_reader(workspace_path, snapshot_id=None, *, resource_policy=None):
    return SnapshotReader(workspace_path, snapshot_id, resource_policy=resource_policy)


def status(workspace_path, snapshot_id=None):
    workspace, config = _config(workspace_path)
    if not _state(workspace).get("currentSnapshot") and snapshot_id is None:
        return {"status": "not_ready", "workspaceId": config["workspaceId"], "snapshotId": None,
                "pendingRecoveryRuns": len(_receipts(workspace))}
    with open_reader(workspace, snapshot_id) as reader:
        result = dict(reader.metadata)
    result.update(status="ready", pendingRecoveryRuns=len(_receipts(workspace)))
    if result["pendingRecoveryRuns"]:
        result["status"] = "recovery_required"
    privacy_guard.ensure_public_safe(result, context_roots=(workspace,))
    return result


def query(workspace_path, snapshot_id=None, **selectors):
    with open_reader(workspace_path, snapshot_id) as reader:
        return reader.query(**selectors)


def modules(workspace_path, snapshot_id=None, **selectors):
    with open_reader(workspace_path, snapshot_id) as reader:
        return reader.modules(**selectors)


def get_record(workspace_path, snapshot_id=None, record_id=None):
    with open_reader(workspace_path, snapshot_id) as reader:
        return reader.get_record(record_id)


def read_policy_records(workspace_path, snapshot_id=None, **selectors):
    with open_reader(workspace_path, snapshot_id) as reader:
        return reader.read_policy_records(**selectors)


def iter_records(workspace_path, snapshot_id=None, **selectors):
    with open_reader(workspace_path, snapshot_id) as reader:
        yield from reader.iter_records(**selectors)
