from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPT_DIR = ROOT / "skills" / "manage-code-ontology" / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

import companion  # noqa: E402


FIXTURE = ROOT / "tests" / "fixtures" / "sample-app"
MCP_SERVER = ROOT / "mcp" / "server.py"


def graph_payload(path: Path) -> dict:
    page = path.read_text(encoding="utf-8")
    match = re.search(
        r'<script id="ontology-data" type="application/json">(.*?)</script>',
        page,
        flags=re.DOTALL,
    )
    if match is None:
        raise AssertionError("workbench payload script is missing")
    return json.loads(match.group(1))


def tree_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


class CompanionTests(unittest.TestCase):
    def test_coverage_inventory_uses_selected_pipeline_or_legacy_support(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            (repo / "worker.sh").write_text("#!/bin/sh\nrun() { echo ok; }\n", encoding="utf-8")
            (repo / "SecretProvider.java").write_text("class SecretProvider {}", encoding="utf-8")
            for mode, expected in (("pipeline", "eligible"), ("legacy", "unsupported")):
                output = io.StringIO()
                with mock.patch("sys.stdout", output):
                    self.assertEqual(companion.main(["coverage-inventory", "--repo", str(repo), "--mode", mode]), 0)
                value = json.loads(output.getvalue())
                rows = {row["path"]: row for row in value["entries"]}
                self.assertEqual(len(rows), 2)
                self.assertEqual(rows["worker.sh"]["status"], expected)
                self.assertEqual(rows["SecretProvider.java"]["status"], "eligible")

    def test_invalid_coverage_report_request_has_safe_error_and_no_output(self):
        with tempfile.TemporaryDirectory() as directory:
            request = Path(directory) / "request.json"
            output = Path(directory) / "output"
            request.write_text('{"binding": {}, "metrics": []}', encoding="utf-8")
            error = io.StringIO()
            with mock.patch("sys.stderr", error):
                self.assertEqual(companion.main(["coverage-validate", "--input", str(request), "--output", str(output)]), 2)
            self.assertNotIn("Traceback", error.getvalue())
            self.assertFalse(output.exists())

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.base = Path(self.temporary.name)
        self.repo = self.base / "repo"
        shutil.copytree(FIXTURE, self.repo)
        self.workspace = self.base / "workspace"
        self.data_home = self.base / "data"
        self.environment = mock.patch.dict(
            os.environ,
            {"CODE_ONTOLOGY_HOME": str(self.data_home)},
            clear=False,
        )
        self.environment.start()

    def tearDown(self) -> None:
        self.environment.stop()
        self.temporary.cleanup()

    def initialize(self) -> dict:
        return companion.initialize(
            str(self.repo),
            str(self.workspace),
            authorized=True,
            label="fixture",
        )

    def test_doctor_and_preflight_are_read_only(self) -> None:
        before = tree_digest(self.repo)
        doctor = companion.doctor(str(self.repo))
        preflight = companion.preflight(str(self.repo))
        after = tree_digest(self.repo)

        self.assertEqual(before, after)
        self.assertTrue(doctor["python"]["compatible"])
        self.assertEqual(doctor["requiredDependencies"], [])
        self.assertFalse(doctor["defaults"]["localLlmRequired"])
        self.assertEqual(preflight["status"], "ready")
        self.assertFalse(self.workspace.exists())

    def test_doctor_detects_known_macos_ollama_app_without_path_or_execution(self) -> None:
        app = self.base / "Ollama.app"
        app.mkdir()
        with (
            mock.patch.object(companion.sys, "platform", "darwin"),
            mock.patch.object(companion, "OLLAMA_MACOS_APP", app),
            mock.patch.object(companion.shutil, "which", return_value=None),
        ):
            result = companion.doctor()

        self.assertTrue(result["optionalRuntimesDetected"]["ollama"])

    def test_initialize_requires_authorization_and_external_new_workspace(self) -> None:
        with self.assertRaises(companion.CompanionError):
            companion.initialize(str(self.repo), str(self.workspace), authorized=False)
        with self.assertRaises(companion.CompanionError):
            companion.initialize(
                str(self.repo),
                str(self.repo / "workspace"),
                authorized=True,
            )
        self.workspace.mkdir()
        with self.assertRaises(companion.CompanionError):
            companion.initialize(str(self.repo), str(self.workspace), authorized=True)

    def test_initialize_promotes_immutable_snapshot_without_changing_repo(self) -> None:
        before = tree_digest(self.repo)
        result = self.initialize()
        after = tree_digest(self.repo)

        self.assertEqual(before, after)
        self.assertEqual(result["status"], "promoted")
        snapshot = self.workspace / "snapshots" / result["snapshotId"]
        for name in (
            "ontology.json",
            "ontology.ttl",
            "report.md",
            "graph.html",
            "source-manifest.json",
            "snapshot.json",
        ):
            self.assertTrue((snapshot / name).is_file(), name)
        self.assertTrue((self.workspace / "lineage.jsonl").is_file())
        self.assertTrue((self.workspace / "lineage.ttl").is_file())
        self.assertNotIn(str(self.repo.resolve()), (snapshot / "ontology.json").read_text())
        payload = graph_payload(snapshot / "graph.html")
        snapshot_metadata = json.loads((snapshot / "snapshot.json").read_text())
        self.assertEqual(payload["meta"]["snapshotId"], result["snapshotId"])
        self.assertEqual(payload["meta"]["snapshotId"], snapshot_metadata["snapshotId"])
        self.assertEqual(payload["meta"]["evidenceType"], "observed")
        self.assertNotIn("workspaceId", json.dumps(payload))
        self.assertNotIn("sourceFingerprint", json.dumps(payload))
        registry = json.loads((self.data_home / "registry.json").read_text())
        self.assertEqual(registry["workspaces"][0]["id"], result["workspaceId"])

    def test_unchanged_sync_is_idempotent(self) -> None:
        first = self.initialize()
        second = companion.sync(str(self.workspace))
        history = companion.history(str(self.workspace))

        self.assertEqual(second["status"], "no_change")
        self.assertEqual(second["snapshotId"], first["snapshotId"])
        self.assertEqual(len(history["snapshots"]), 1)

    def test_analyzer_version_change_refreshes_unchanged_source(self) -> None:
        first = self.initialize()
        with mock.patch.object(companion.core, "PLUGIN_VERSION", "next-analyzer"):
            stale = companion.status(str(self.workspace), check_freshness=False)
            self.assertEqual("stale", stale["freshness"])
            self.assertEqual("refresh_required", stale["pipelineStatus"])
            second = companion.sync(str(self.workspace), trigger="version-change")
        self.assertEqual("promoted", second["status"])
        self.assertNotEqual(first["snapshotId"], second["snapshotId"])
        comparison = companion.diff(str(self.workspace))
        self.assertEqual("analyzer_reinterpretation", comparison["changeBasis"])
        self.assertEqual("documented", comparison["quality"]["status"])

    def test_changed_sync_creates_snapshot_and_structural_diff(self) -> None:
        first = self.initialize()
        new_source = self.repo / "src" / "main" / "java" / "com" / "example" / "demo" / "NewService.java"
        new_source.write_text(
            "package com.example.demo;\n"
            "import org.springframework.stereotype.Service;\n"
            "@Service public class NewService { public void run() {} }\n",
            encoding="utf-8",
        )
        second = companion.sync(str(self.workspace), trigger="test")
        comparison = companion.diff(str(self.workspace))

        self.assertEqual(second["status"], "promoted")
        self.assertNotEqual(first["snapshotId"], second["snapshotId"])
        self.assertEqual(comparison["beforeSnapshotId"], first["snapshotId"])
        self.assertEqual(comparison["afterSnapshotId"], second["snapshotId"])
        self.assertEqual("source_change", comparison["changeBasis"])
        self.assertEqual("1.0", comparison["quality"]["contractVersion"])
        self.assertGreater(comparison["counts"]["nodesAdded"], 0)
        self.assertTrue(any(item["name"] == "NewService" for item in comparison["nodesAdded"]))
        graph = graph_payload(
            self.workspace / "snapshots" / second["snapshotId"] / "graph.html"
        )
        self.assertEqual(graph["changes"]["basis"], "source_change")
        self.assertTrue(
            any(item["name"] == "NewService" for item in graph["changes"]["nodesAdded"])
        )

    def test_status_and_impact_expose_compact_quality_and_traversed_evidence(self) -> None:
        self.initialize()

        current = companion.status(str(self.workspace))
        impact = companion.impact(str(self.workspace), "DocumentService", depth=2)

        self.assertEqual("documented", current["quality"]["status"])
        self.assertEqual("1.0", current["quality"]["contractVersion"])
        self.assertEqual(current["quality"]["totalEdges"], current["quality"]["documentedEdges"])
        self.assertEqual(0, current["quality"]["missingEvidence"])
        self.assertEqual(100.0, current["quality"]["coveragePercent"])
        self.assertEqual(
            {"Java", "Python"}, set(current["quality"]["adapters"])
        )
        self.assertEqual(
            "partial", current["quality"]["adapters"]["Java"]["status"]
        )
        self.assertTrue(current["quality"]["adapters"]["Java"]["detected"])
        self.assertEqual(
            "partial",
            current["quality"]["adapters"]["Java"]["capabilities"]["imports"],
        )
        self.assertIn(
            "dynamic_dispatch",
            current["quality"]["adapters"]["Java"]["unsupportedRuntime"],
        )
        self.assertEqual("ok", impact["status"])
        self.assertTrue(impact["impact"])
        self.assertTrue(all(isinstance(item["evidence"], list) for item in impact["impact"]))
        self.assertTrue(any(item["evidence"] for item in impact["impact"]))
        evidence = next(item["evidence"][0] for item in impact["impact"] if item["evidence"])
        self.assertLessEqual(set(evidence), {
            "evidence_id",
            "rule_id",
            "basis",
            "runtime_status",
            "path",
            "line_start",
            "line_end",
            "limitations",
        })

    def test_legacy_snapshot_quality_is_explicitly_unknown(self) -> None:
        initialized = self.initialize()
        # Legacy fixtures predate authenticated artifact manifests and run receipts.
        for receipt in (self.workspace / ".transactions").iterdir():
            receipt.unlink()
        (self.workspace / "snapshots" / initialized["snapshotId"] / "artifact-manifest.json").unlink()
        ontology_path = (
            self.workspace
            / "snapshots"
            / initialized["snapshotId"]
            / "ontology.json"
        )
        document = json.loads(ontology_path.read_text(encoding="utf-8"))
        document.pop("quality", None)
        for edge in document.get("edges", []):
            edge.pop("evidence", None)
        ontology_path.write_text(
            json.dumps(document, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        current = companion.status(str(self.workspace), check_freshness=False)
        impact = companion.impact(str(self.workspace), "DocumentService", depth=1)

        self.assertEqual("legacy_unknown", current["quality"]["status"])
        self.assertEqual("legacy_unknown", current["quality"]["contractVersion"])
        self.assertEqual(current["quality"]["totalEdges"], current["quality"]["missingEvidence"])
        self.assertEqual({}, current["quality"]["adapters"])
        self.assertTrue(all(item["evidence"] == [] for item in impact["impact"]))

    def test_failed_refresh_keeps_last_known_good_snapshot(self) -> None:
        first = self.initialize()
        with mock.patch.object(companion.core, "write_index", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                companion._create_snapshot(
                    self.workspace.resolve(),
                    json.loads((self.workspace / "companion.json").read_text()),
                    trigger="test-failure",
                    planned_manifest={"fingerprint": "different", "files": [], "skipped": {}},
                )
        state = json.loads((self.workspace / "state.json").read_text())
        self.assertEqual(state["currentSnapshot"], first["snapshotId"])

    def test_failed_workbench_render_keeps_last_known_good_snapshot(self) -> None:
        first = self.initialize()
        (self.repo / "new.py").write_text("def new_symbol():\n    return 1\n", encoding="utf-8")
        with mock.patch.object(
            companion.core,
            "write_visualization",
            side_effect=companion.core.OntologyError("workbench failed"),
        ):
            with self.assertRaisesRegex(companion.core.OntologyError, "workbench failed"):
                companion.sync(str(self.workspace), trigger="workbench-failure")

        state = json.loads((self.workspace / "state.json").read_text())
        self.assertEqual(state["currentSnapshot"], first["snapshotId"])
        self.assertEqual(len(companion.history(str(self.workspace))["snapshots"]), 1)
        self.assertTrue((self.workspace / "snapshots" / first["snapshotId"]).is_dir())

    @unittest.skipUnless(hasattr(os, "symlink"), "Symlink test requires platform support")
    def test_managed_snapshot_directory_link_fails_closed(self) -> None:
        self.initialize()
        snapshots = self.workspace / "snapshots"
        outside = self.base / "outside-snapshots"
        snapshots.rename(outside)
        snapshots.symlink_to(outside, target_is_directory=True)
        before = tree_digest(outside)

        operations = (
            lambda: companion.status(str(self.workspace), check_freshness=False),
            lambda: companion.history(str(self.workspace)),
            lambda: companion.query(str(self.workspace), "Demo"),
            lambda: companion.sync(str(self.workspace)),
        )
        for operation in operations:
            with self.subTest(operation=operation):
                with self.assertRaisesRegex(companion.CompanionError, "reparse point"):
                    operation()

        self.assertEqual(before, tree_digest(outside))

    @unittest.skipUnless(hasattr(os, "symlink"), "Symlink test requires platform support")
    def test_managed_staging_directory_link_fails_closed(self) -> None:
        self.initialize()
        outside = self.base / "outside-staging"
        outside.mkdir()
        (self.workspace / ".staging").symlink_to(outside, target_is_directory=True)
        (self.repo / "changed.py").write_text("def changed():\n    return True\n", encoding="utf-8")

        with self.assertRaisesRegex(companion.CompanionError, "reparse point"):
            companion.sync(str(self.workspace))

        self.assertEqual(list(outside.iterdir()), [])

    @unittest.skipUnless(hasattr(os, "symlink"), "Symlink test requires platform support")
    def test_manifest_rejects_source_replaced_by_symlink_after_discovery(self) -> None:
        source = next(self.repo.rglob("*.java"))
        outside = self.base / "outside.java"
        outside.write_text("class Outside {}\n", encoding="utf-8")
        original_discover = companion.core.inventory_sources

        def replace_after_discovery(repo: Path, roots=None):
            inventory = original_discover(repo, roots)
            source.unlink()
            source.symlink_to(outside)
            return inventory

        with mock.patch.object(
            companion.core,
            "inventory_sources",
            side_effect=replace_after_discovery,
        ):
            with self.assertRaises(companion.CompanionError):
                companion._manifest(self.repo.resolve())

    def test_manifest_rejects_source_grown_after_discovery(self) -> None:
        source = next(self.repo.rglob("*.java"))
        original_discover = companion.core.inventory_sources

        def grow_after_discovery(repo: Path, roots=None):
            inventory = original_discover(repo, roots)
            source.write_bytes(b"x" * (companion.core.MAX_SOURCE_BYTES + 1))
            return inventory

        with mock.patch.object(
            companion.core,
            "inventory_sources",
            side_effect=grow_after_discovery,
        ):
            with self.assertRaises(companion.CompanionError):
                companion._manifest(self.repo.resolve())

    def test_manifest_retains_invalid_utf8_hash_as_blocked_without_promoting(self) -> None:
        initialized = self.initialize()
        previous_state = (self.workspace / "state.json").read_bytes()
        source = next(self.repo.rglob("*.java"))
        content = b"class RawBytes { /* \xff */ }\n"
        source.write_bytes(content)

        with self.assertRaises(companion.core.ScopeIncompleteError) as caught:
            companion._manifest(self.repo.resolve())
        relative = source.relative_to(self.repo).as_posix()
        inventory = caught.exception.inventory
        item = next(entry for entry in inventory["entries"] if entry["path"] == relative)

        self.assertEqual(item["bytes"], len(content))
        self.assertEqual(item["sourceDigest"], hashlib.sha256(content).hexdigest())
        self.assertEqual(item["reason"], "unsupported_source_encoding")
        self.assertEqual(inventory["summary"]["state"], "BLOCKED")
        with self.assertRaises(companion.core.ScopeIncompleteError):
            companion.sync(str(self.workspace))
        self.assertEqual((self.workspace / "state.json").read_bytes(), previous_state)
        self.assertEqual(json.loads(previous_state)["currentSnapshot"], initialized["snapshotId"])

    def test_git_revision_rejects_absolute_parent_and_linked_refs(self) -> None:
        git_dir = self.repo / ".git"
        git_dir.mkdir()
        outside = self.base / "outside-ref"
        outside.write_text("a" * 40, encoding="utf-8")
        head = git_dir / "HEAD"

        head.write_text(f"ref: {outside}\n", encoding="utf-8")
        self.assertIsNone(companion._git_revision(self.repo))

        head.write_text("ref: refs/heads/../../outside-ref\n", encoding="utf-8")
        self.assertIsNone(companion._git_revision(self.repo))

        refs = git_dir / "refs"
        if hasattr(os, "symlink"):
            refs.symlink_to(self.base, target_is_directory=True)
            head.write_text("ref: refs/heads/main\n", encoding="utf-8")
            self.assertIsNone(companion._git_revision(self.repo))
            refs.unlink()

        branch = refs / "heads" / "main"
        branch.parent.mkdir(parents=True)
        branch.write_text("b" * 40 + "\n", encoding="utf-8")
        self.assertEqual("b" * 40, companion._git_revision(self.repo))

    @unittest.skipUnless(hasattr(os, "symlink"), "Symlink test requires platform support")
    def test_lineage_append_rejects_symlink_without_touching_target(self) -> None:
        self.initialize()
        target = self.base / "outside-lineage.jsonl"
        original = b"outside\n"
        target.write_bytes(original)
        journal = self.workspace / "lineage.jsonl"
        journal.unlink()
        journal.symlink_to(target)

        with self.assertRaises(companion.CompanionError):
            companion.record(
                str(self.workspace),
                "decision",
                "Do not write through the symlink.",
                "declared",
                "SecurityBoundary",
            )

        self.assertEqual(target.read_bytes(), original)

    @unittest.skipUnless(hasattr(os, "symlink"), "Symlink test requires platform support")
    def test_lineage_append_rejects_swap_between_check_and_open(self) -> None:
        self.initialize()
        target = self.base / "outside-race.jsonl"
        original = b"outside\n"
        target.write_bytes(original)
        journal = self.workspace / "lineage.jsonl"
        journal_resolved = self.workspace.resolve() / "lineage.jsonl"
        real_open = os.open
        swapped = False

        def swap_then_open(path, flags, mode=0o777):
            nonlocal swapped
            if Path(path) == journal_resolved and not swapped and not flags & os.O_CREAT:
                swapped = True
                journal.unlink()
                journal.symlink_to(target)
            return real_open(path, flags, mode)

        with mock.patch.object(companion.os, "open", side_effect=swap_then_open):
            with self.assertRaises(companion.CompanionError):
                companion.record(
                    str(self.workspace),
                    "decision",
                    "Reject the swapped journal.",
                    "declared",
                    "SecurityBoundary",
                )

        self.assertTrue(swapped)
        self.assertEqual(target.read_bytes(), original)

    def test_record_preserves_evidence_class_and_exports_prov(self) -> None:
        self.initialize()
        recorded = companion.record(
            str(self.workspace),
            "decision",
            "Change declared retry-attempt limit from 2 to 3.",
            "declared",
            "DocumentPolicy",
        )
        events = companion.lineage(str(self.workspace), evidence_type="declared")
        turtle = (self.workspace / "lineage.ttl").read_text(encoding="utf-8")

        self.assertEqual(recorded["status"], "recorded")
        self.assertEqual(len(events["events"]), 1)
        self.assertEqual(events["events"][0]["evidenceType"], "declared")
        self.assertIn("@prefix prov:", turtle)
        self.assertIn('"declared"', turtle)
        self.assertIn('"DocumentPolicy"', turtle)

    def test_mcp_lists_read_only_tools_and_hides_private_paths(self) -> None:
        initialized = self.initialize()
        requests = [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"},
                },
            },
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "ontology_status",
                    "arguments": {"workspace_id": initialized["workspaceId"]},
                },
            },
        ]
        payload = "".join(json.dumps(item) + "\n" for item in requests)
        process = subprocess.run(
            [sys.executable, str(MCP_SERVER)],
            input=payload,
            text=True,
            capture_output=True,
            check=False,
            env={**os.environ, "CODE_ONTOLOGY_HOME": str(self.data_home)},
        )
        self.assertEqual(process.returncode, 0, process.stderr)
        responses = [json.loads(line) for line in process.stdout.splitlines()]
        tools = responses[1]["result"]["tools"]
        self.assertGreaterEqual(len(tools), 6)
        self.assertTrue(all(tool["annotations"]["readOnlyHint"] for tool in tools))
        self.assertTrue(all(not tool["annotations"]["openWorldHint"] for tool in tools))
        serialized_status = json.dumps(responses[2], ensure_ascii=False)
        self.assertNotIn(str(self.repo.resolve()), serialized_status)
        self.assertNotIn("sourceFingerprint", serialized_status)
        self.assertNotIn("portableRdf", serialized_status)

    def test_mcp_rejects_unregistered_workspace_without_path_input(self) -> None:
        request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "ontology_status",
                "arguments": {"workspace_id": "not-registered"},
            },
        }
        process = subprocess.run(
            [sys.executable, str(MCP_SERVER)],
            input=json.dumps(request) + "\n",
            text=True,
            capture_output=True,
            check=False,
            env={**os.environ, "CODE_ONTOLOGY_HOME": str(self.data_home)},
        )
        response = json.loads(process.stdout)
        self.assertTrue(response["result"]["isError"])
        self.assertIn("Unknown workspace id", response["result"]["structuredContent"]["message"])

    @unittest.skipUnless(hasattr(os, "symlink"), "Symlink test requires platform support")
    def test_workspace_symlink_is_rejected(self) -> None:
        self.initialize()
        linked = self.base / "linked-workspace"
        linked.symlink_to(self.workspace, target_is_directory=True)
        with self.assertRaises(companion.CompanionError):
            companion.status(str(linked))


if __name__ == "__main__":
    unittest.main()
