"""Integration checks for immutable, authorized document-editor graph snapshots."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/manage-code-ontology/scripts"))
import pipeline_acl as acl
import pipeline_graph as graph
import pipeline_store as store


class PipelineGraphTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {acl.PRINCIPAL_ENV: "local-owner"})
        env.start()
        self.addCleanup(env.stop)
        root = Path(temp.name).resolve()
        self.ws, self.repo = root / "workspace", root / "source"
        self.repo.mkdir()
        self.style = self.repo / "Style.java"
        self.style.write_text("""class Style {
    static boolean useBold(boolean bold) {
        return !bold;
    }
}
""", encoding="utf-8")
        (self.repo / "Editor.java").write_text("""class Editor {
    boolean render(boolean bold) { return format(bold); }
    boolean format(boolean bold) { return Style.useBold(bold); }
    boolean preview(boolean bold) { return Missing.useBold(bold); }
}
""", encoding="utf-8")
        (self.repo / "lines.py").write_text(
            "def wrap(wide: bool) -> bool:\n    return not wide\n\n"
            "def show(wide: bool) -> bool:\n    return wrap(wide)\n\n"
            "def other(wide: bool) -> bool:\n    return missing.wrap(wide)\n", encoding="utf-8")
        # Model ref files directly. No repository command or change to a real checkout.
        self.head = self.repo / ".git" / "HEAD"
        self.ref = self.head.parent / "refs" / "heads" / "draft" / "layout"
        self.ref.parent.mkdir(parents=True)
        self.head.write_text("ref: refs/heads/draft/layout\n", encoding="ascii")
        self.ref.write_text("a" * 40 + "\n", encoding="ascii")
        self.pin = store.initialize(self.repo, self.ws, prepare_workspace=acl.initialize_access)["snapshotId"]
        self.ids = {(r["kind"], r["name"]): r["id"] for r in store.iter_records(self.ws, self.pin)
                    if r.get("type") in {"Function", "Method"} or r["kind"] == "policy_rule"}
        self.policy = self.ids["policy_rule", "Style__useBold"]
        self.method = self.ids["symbol", "useBold"]

    def fingerprint(self):
        return {p.relative_to(self.ws): hashlib.sha256(p.read_bytes()).digest()
                for p in self.ws.rglob("*") if p.is_file()}

    def test_pinned_source_free_graph_and_policy_reverse_impact(self):
        self.repo.rename(self.repo.with_name("offline"))
        before = self.fingerprint()
        data = graph.impact(self.ws, self.pin, self.policy)
        self.assertEqual(data["anchorId"], self.method)
        self.assertEqual(data["runtimeStatus"], "runtime_unknown")
        self.assertEqual(data["completeness"], "PARTIAL")
        root, direct, indirect = data["impactedSymbols"]
        self.assertEqual(root["span"], {"lineStart": 2, "lineEnd": 4})
        self.assertEqual([r["name"] for r in (root, direct, indirect)], ["useBold", "format", "render"])
        self.assertEqual([direct["depth"], indirect["depth"]], [1, 2])
        self.assertEqual(indirect["viaId"], direct["id"])
        self.assertEqual(data["impactedPolicies"][0]["id"], self.policy)
        self.assertNotIn(str(self.ws.parent), json.dumps(data))
        self.assertNotIn("program", json.dumps(data))
        incoming = graph.neighbors(self.ws, self.pin, direct["id"], direction="in")
        outgoing = graph.neighbors(self.ws, self.pin, direct["id"], direction="out")
        self.assertEqual(incoming["neighbors"][0]["record"], {k: v for k, v in indirect.items()
                         if k in {"id", "kind", "name", "language", "type", "path", "span"}})
        self.assertEqual(outgoing["neighbors"][0]["assertionId"], direct["assertionId"])
        self.assertEqual(outgoing["neighbors"][0]["predicate"], "CALLS")
        self.assertEqual(graph.neighbors(self.ws, self.pin, self.policy)["anchorId"], self.method)
        self.assertFalse(graph.neighbors(self.ws, self.pin, self.ids["symbol", "preview"])["neighbors"])
        self.assertEqual(self.fingerprint(), before)

    def test_same_file_lexical_binding_without_name_only_edges(self):
        result = graph.impact(self.ws, self.pin, self.ids["policy_rule", "wrap"])
        self.assertEqual([r["name"] for r in result["impactedSymbols"]], ["wrap", "show"])
        self.assertEqual(result["impactedSymbols"][1]["basis"], "same_file_lexical")
        self.assertEqual(result["impactedSymbols"][1]["span"], {"lineStart": 4, "lineEnd": 5})

    def test_numeric_policy_binding_and_cycle_deduplication(self):
        (self.repo / "Font.java").write_text("""class Font {
    static double scale(boolean large) {
        return large ? 1.5 : 1.0;
    }
    static double view(boolean large) { return scale(large) + redraw(large); }
    static double redraw(boolean large) { return view(large); }
}
""", encoding="utf-8")
        second = store.sync(self.ws)["snapshotId"]
        rule = store.query(self.ws, second, kind="policy_rule", term="Font__scale")["records"][0]
        result = graph.impact(self.ws, second, rule["id"], depth=5)
        self.assertEqual([(row["name"], row["depth"]) for row in result["impactedSymbols"]],
                         [("scale", 0), ("view", 1), ("redraw", 2)])
        self.assertFalse(result["truncated"])

    def test_unavailable_head_does_not_block_history_or_invent_a_commit(self):
        self.head.write_text("ref: refs/heads/../draft\n", encoding="ascii")
        second = store.sync(self.ws, force=True)["snapshotId"]
        result = graph.history(self.ws, second)
        self.assertNotIn("git", result["snapshots"][0])
        self.assertNotIn("../draft", json.dumps(result))
        self.assertEqual(result["snapshots"][1]["git"]["commit"], "a" * 40)

    def test_history_paging_git_metadata_and_no_source_dependency(self):
        self.head.write_text("b" * 64 + "\n", encoding="ascii")
        second = store.sync(self.ws)["snapshotId"]
        self.assertNotEqual(second, self.pin)
        self.repo.rename(self.repo.with_name("offline"))
        before = self.fingerprint()
        page = graph.history(self.ws, second, limit=1)
        self.assertEqual(page["nextOffset"], 1)
        self.assertEqual(page["snapshots"][0]["git"]["commit"], "b" * 64)
        self.assertNotIn("branch", page["snapshots"][0]["git"])
        prior = graph.history(self.ws, second, offset=1)["snapshots"]
        self.assertEqual(prior, graph.history(self.ws, self.pin)["snapshots"])
        self.assertEqual(prior[0]["git"], {"commit": "a" * 40, "branch": "draft/layout", "headOnly": True})
        self.assertEqual(graph.changes(self.ws, second, self.pin)["changedFileCount"], 0)
        self.assertEqual(self.fingerprint(), before)

    def test_modified_deleted_and_added_files_compare_both_sides(self):
        self.style.write_text(self.style.read_text(encoding="utf-8").replace("!bold", "bold"), encoding="utf-8")
        second = store.sync(self.ws)["snapshotId"]
        edited = graph.changes(self.ws, second, self.pin)
        self.assertEqual(edited["changedFiles"], [{"path": "Style.java", "change": "modified"}])
        self.assertEqual(edited["before"]["git"], edited["after"]["git"])
        self.assertIn("uncommitted", edited["comparisonBasis"])
        for side in ("before", "after"):
            self.assertIn("render", [r["name"] for r in edited[side]["impactedSymbols"]])
            self.assertEqual(edited[side]["impactedPolicies"][0]["id"], self.policy)
        self.style.unlink()
        self.ref.write_text("c" * 40, encoding="ascii")
        (self.repo / "text.py").write_text("def indent(tab: bool) -> bool:\n    return not tab\n", encoding="utf-8")
        third = store.sync(self.ws)["snapshotId"]
        data = graph.changes(self.ws, third, second)
        self.assertEqual(data["changedFiles"], [{"path": "Style.java", "change": "deleted"},
                                                {"path": "text.py", "change": "added"}])
        self.assertEqual(data["after"]["git"]["commit"], "c" * 40)
        self.assertEqual(data["after"]["impactedPolicies"][0]["name"], "indent")
        self.assertIn("format", [r["name"] for r in data["before"]["impactedSymbols"]])
        page = graph.changes(self.ws, third, second, limit=1)
        self.assertTrue(page["truncated"])
        self.assertEqual(page["changedFileCount"], 2)
        self.assertEqual(page["after"]["impactedPolicies"], [])
        tail = graph.changes(self.ws, third, second, offset=page["nextOffset"])
        self.assertEqual(tail["changedFiles"], data["changedFiles"][1:])
        self.assertEqual(tail["before"]["impactedSymbols"], [])

    def test_snapshot_and_capability_authorization_before_graph_reads(self):
        self.style.unlink()
        second = store.sync(self.ws)["snapshotId"]
        all_reads = ["read_structure", "read_evidence", "read_policy"]
        acl.update_access(self.ws, "view", all_reads, [second])
        with patch.dict(os.environ, {acl.PRINCIPAL_ENV: "view"}):
            with patch.object(store, "open_reader", side_effect=AssertionError("before grant")):
                with self.assertRaises(acl.AccessDenied):
                    graph.changes(self.ws, second, self.pin)
                with self.assertRaises(acl.AccessDenied):
                    graph.impact(self.ws, self.pin, self.policy)
            with self.assertRaises(acl.AccessDenied):
                graph.history(self.ws, second)
        for missing in all_reads:
            acl.update_access(self.ws, "view", [a for a in all_reads if a != missing], ["*"])
            with patch.dict(os.environ, {acl.PRINCIPAL_ENV: "view"}), self.assertRaises(acl.AccessDenied):
                graph.neighbors(self.ws, self.pin, self.method)

    def test_integrity_failure_in_previous_snapshot_and_invalid_ledger(self):
        self.style.unlink()
        second = store.sync(self.ws)["snapshotId"]
        artifact = self.ws / "snapshots" / self.pin / "source-manifest.json"
        artifact.write_bytes(artifact.read_bytes() + b" ")
        with self.assertRaisesRegex(store.PipelineError, "artifact_integrity_failed"):
            graph.changes(self.ws, second, self.pin)
        with self.assertRaisesRegex(store.PipelineError, "artifact_integrity_failed"):
            graph.history(self.ws, second, offset=1)
        ledger = self.ws / "ledger.json"
        data = json.loads(ledger.read_bytes())
        data["events"].reverse()
        ledger.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(store.PipelineError, "graph_history_invalid"):
            graph.history(self.ws, second)

    def test_limits_and_pins(self):
        with self.assertRaisesRegex(store.PipelineError, "graph_record_not_found"):
            graph.impact(self.ws, self.pin, "missing")
        self.assertEqual(len(graph.impact(self.ws, self.pin, self.method, depth=1)["impactedSymbols"]), 2)
        self.assertTrue(graph.impact(self.ws, self.pin, self.method, limit=1)["truncated"])
        for invalid in (None, "latest", "current", "../source", True):
            with self.assertRaises(store.PipelineError):
                graph.history(self.ws, invalid)
        for args in ({"limit": False}, {"limit": 101}, {"depth": 6}, {"depth": 0}):
            with self.assertRaises(store.PipelineError):
                graph.impact(self.ws, self.pin, self.method, **args)
        with self.assertRaises(store.PipelineError):
            graph.neighbors(self.ws, self.pin, self.method, direction="invalid")
        with self.assertRaises(store.PipelineError):
            graph.changes(self.ws, self.pin, self.pin, offset=-1)
        with patch.object(graph, "_MAX_WORK", 1), self.assertRaisesRegex(store.PipelineError, "graph_read_budget"):
            graph.impact(self.ws, self.pin, self.method)
        with patch.object(graph, "_MAX_RESPONSE", 1), self.assertRaisesRegex(store.PipelineError, "graph_response_budget"):
            graph.history(self.ws, self.pin)


if __name__ == "__main__":
    unittest.main()
