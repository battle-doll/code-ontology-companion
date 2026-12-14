"""Source-only Java layout examples and independent expected results."""
from __future__ import annotations

import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/manage-code-ontology/scripts"))
import pipeline_policy as policy

EXAMPLE = (ROOT / "evals/java/Layout.java").read_text(encoding="utf-8")
IMPORTS = "import java.math.BigDecimal; import java.math.RoundingMode; "


def extract(source, **limits):
    digest = hashlib.sha256(source.encode()).hexdigest()
    return policy.extract_policy_rules(source, "Java", "Layout.java", digest, **limits)


def seal(source):
    snapshot = policy.seal_policy_snapshot([extract(source)], catalog_snapshot_id="layout",
        policy_snapshot_id="styles", created_at="2030-01-01T00:00:00Z")
    return json.loads(json.dumps(snapshot))


class JavaDecisionsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = seal(EXAMPLE)
        cls.ids = {r["name"]: r["id"] for r in cls.snapshot["rules"]}

    def explain(self, name, **context):
        return policy.explain_policy_result(self.snapshot, self.ids[name], context)

    def test_sealed_pipeline_query_after_source_moves(self):
        import pipeline_store
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source"
            source.mkdir()
            (source / "Layout.java").write_text(EXAMPLE, encoding="utf-8")
            workspace = Path(temp) / "workspace"
            snapshot_id = pipeline_store.initialize(source, workspace)["snapshotId"]
            source.rename(Path(temp) / "moved")
            with pipeline_store.open_reader(workspace, snapshot_id) as reader:
                snapshot = reader.read_policy_records()
                self.assertEqual(policy.query_policy_rules(snapshot)["total"], 10)
                contexts = [{"style": label} for label in ("COMPACT", "REGULAR", "WIDE")]
                result = policy.compare_policy_cases(snapshot, self.ids["Layout__layoutScale"], contexts)
                self.assertEqual([row["value"]["value"] for row in result["cases"]], ["0.75", "1.00", "1.25"])
                self.assertEqual(result["best"]["caseIndex"], 2)

    def test_classic_switch_arrow_switch_enum_comparison_and_string_equals(self):
        coverage = self.snapshot["coverage"]
        self.assertEqual([coverage[k] for k in ("detectedRules", "analyzedRules", "unsupportedRules")], [10, 10, 0])
        self.assertEqual(coverage["sourceFunctionProcessing"]["extractedFunctions"], 10)
        for index, label in enumerate(("COMPACT", "REGULAR", "WIDE")):
            for method, expected in [
                ("Scale", ["0.75", "1.00", "1.25"]),
                ("Height", ["12", "18", "24"]),
                ("Inset", ["3", "6", "9"]),
                ("Grid", ["8", "16", "32"]),
                ("Gap", ["4", "8", "12"]),
                ("Opacity", ["0.625", "0.625", "0.875"]),
            ]:
                with self.subTest(method=method, label=label):
                    key = "label" if method == "Gap" else "style"
                    result = self.explain("Layout__layout" + method, **{key: label})
                    self.assertEqual(result["value"], {"type": "double" if method == "Opacity" else "decimal",
                                                       "value": expected[index]})
                    self.assertEqual(result["runtimeStatus"], "runtime_unknown")
                    self.assertTrue(result["trace"])
                    self.assertEqual(result["evidence"][0]["sourceDigest"], hashlib.sha256(EXAMPLE.encode()).hexdigest())
        self.assertEqual(self.explain("Layout__layoutGap", label="compact")["value"]["value"], "12")

    def test_selected_lines_and_missing_context(self):
        result = self.explain("Layout__layoutScale", style="COMPACT")
        self.assertEqual(result["trace"][-1], {"op": "selected_literal", "lineStart": 22, "lineEnd": 22})
        self.assertEqual(result["evidence"][0]["lineStart"], 18)
        self.assertEqual(result["evidence"][0]["lineEnd"], 31)
        self.assertEqual(self.explain("Layout__layoutScale", style="REGULAR")["trace"][-1]["lineStart"], 16)
        result = self.explain("Layout__layoutWidth", compact=True)
        self.assertEqual((result["status"], result["missingInputs"], result["value"]), ("needs_context", ["width"], None))
        self.assertEqual(self.explain("Layout__layoutScale")["missingInputs"], ["style"])
        for value in (None, True, "OTHER", "Style.COMPACT", "compact", 1):
            with self.assertRaises(policy.PolicyError):
                self.explain("Layout__layoutScale", style=value)

    def test_constructor_getter_and_nested_ternary(self):
        for label, width, doubled in [("THIN", "0.50", "1.00"), ("THICK", "1.50", "3.00")]:
            self.assertEqual(self.explain("Stroke__width", variant=label)["value"]["value"], width)
            self.assertEqual(self.explain("Layout__layoutStroke", stroke=label)["value"]["value"], doubled)
        for compact, wide, value in [(True, True, "2"), (True, False, "2"), (False, False, "4"), (False, True, "6")]:
            self.assertEqual(self.explain("Layout__layoutPadding", compact=compact, wide=wide)["value"]["value"], value)

    def test_exact_arithmetic_rounding_and_bounded_intermediates(self):
        for width, compact, expected in [
            ("20", True, "15.13"), ("-1", False, "-0.88"), ("-0.126", False, "0.00"),
            ("123456789012345678901234567890.00", False, "123456789012345678901234567890.13")
        ]:
            actual = self.explain("Layout__layoutWidth", compact=compact, width=width)
            self.assertEqual(actual["value"], {"type": "decimal", "value": expected})
            self.assertIn("bounded_exact_bigdecimal", actual["assumptions"])
        result = self.explain("Layout__layoutWidth", compact=False, width="9" * 38 + ".99")
        self.assertEqual(result["status"], "unknown_evaluation")
        self.assertIsNone(result["value"])
        for width in [0.1, "1e20", "Infinity", True]:
            with self.assertRaises(policy.PolicyError):
                self.explain("Layout__layoutWidth", compact=False, width=width)

    def test_compare_supplied_cases_and_missing_inputs(self):
        for method, expected, index in [("Scale", "1.25", 2), ("Opacity", "0.875", 2)]:
            cases = [{"style": value} for value in ("REGULAR", "COMPACT", "WIDE")]
            result = policy.compare_policy_cases(self.snapshot, self.ids["Layout__layout" + method], cases)
            self.assertFalse(result["optimality"]["optimum"])
            self.assertEqual((result["best"]["value"]["value"], result["best"]["caseIndex"]), (expected, index))
            result = policy.compare_policy_cases(self.snapshot, self.ids["Layout__layout" + method], cases + [{}])
            self.assertEqual(result["status"], "needs_context")

    def test_annotated_class_nested_enum_and_assignment(self):
        source = IMPORTS + """
@Drawing
class Canvas {
    enum Size { SMALL, LARGE }
    BigDecimal layoutSize(Size size) {
        final BigDecimal result;
        if (size == Size.SMALL) { result = BigDecimal.ONE; }
        else { result = BigDecimal.TEN; }
        return result;
    }
}"""
        snapshot = seal(source)
        self.assertIn("java_annotation_semantics_unresolved", snapshot["coverage"]["reasons"])
        self.assertFalse(snapshot["coverage"]["complete"])
        for size, expected in (("SMALL", "1"), ("LARGE", "10")):
            result = policy.explain_policy_result(snapshot, snapshot["rules"][0]["id"], {"size": size})
            self.assertEqual(result["value"]["value"], expected)

    def test_string_constructor_reversed_enum_equality_and_enum_equals(self):
        source = IMPORTS + """
enum Mark {
    DOT("0.25"), LINE("1.75");
    private final BigDecimal size;
    Mark(String raw) { this.size = new BigDecimal(raw); }
    public BigDecimal size() { return size; }
}
class Canvas {
    double first(Mark mark) { return Mark.DOT == mark ? 1.0 : 2.0; }
    double second(Mark mark) { return Mark.DOT.equals(mark) ? 1.0 : 2.0; }
    double third(Mark mark) { return mark.equals(Mark.DOT) ? 1.0 : 2.0; }
}"""
        snapshot = seal(source)
        self.assertEqual(len(snapshot["rules"]), 4)
        for rule in snapshot["rules"]:
            for label, size, expected in [("DOT", "0.25", "1.0"), ("LINE", "1.75", "2.0")]:
                getter = rule["name"] == "Mark__size"
                context = {"variant" if getter else "mark": label}
                result = policy.explain_policy_result(snapshot, rule["id"], context)
                self.assertEqual(result["value"]["value"], size if getter else expected)

    def test_no_guessing_unresolved_calls_syntax_or_bindings(self):
        for body in [
            "return new BigDecimal(0.125);",
            "return new BigDecimal(\"1e300\");",
            "return BigDecimal.valueOf(0.5);",
            "return new BigDecimal(\"1\").divide(width);",
            "return width.multiply(external());",
            "if (fill) return BigDecimal.ONE;",
            "return width.setScale(2);",
            "return width.setScale(2, RoundingMode.UNNECESSARY);",
            "return width.setScale(020, RoundingMode.UP);",
            "return width.setScale(29, RoundingMode.DOWN);",
            "return width; paint();",
            "return style == Style.MISSING ? BigDecimal.ONE : BigDecimal.ZERO;",
            "return switch (style) {case LARGE -> BigDecimal.ONE;};",
            "switch(style){case SMALL: case LARGE: return width;}",
            "BigDecimal a; switch(style){case SMALL: a=width; default: a=BigDecimal.ONE;} return a;",
            "BigDecimal a; switch(style){case SMALL: a=width;break;case SMALL: a=width;break;default:a=width;} return a;",
        ]:
            source = IMPORTS + "enum Style{SMALL,LARGE} class Canvas {BigDecimal layout(BigDecimal width, boolean fill, Style style){" + body + "}}"
            with self.subTest(body=body):
                item = extract(source)
                self.assertEqual(item["rules"], [])
                self.assertFalse(item["coverage"]["complete"])
                self.assertEqual(item["coverage"]["unsupportedRules"], 1)

    def test_opaque_strings_imports_shadowing_and_ambiguous_methods(self):
        for source in [
            'class Canvas {double layout(String name){return name.equals("UNLISTED") ? 0.25 : 0.75;}}',
            'class Canvas {double layout(String name){return name == "UNLISTED" ? 0.25 : 0.75;}}',
            'class Canvas {double layout(){return 0.25 + 0.75;}}',
            'class Canvas {double layout(){return 0.25f;}}',
            'class Canvas {double layout(boolean flag){return 0.25;} double layout(){return 0.5;}}',
            'class Canvas {double layout(boolean flag){return 0.25;} String layout(){return "UNLISTED";}}',
            'class Canvas {double layout(Unknown kind){return kind == Unknown.A ? 0.25 : 0.75;}}',
            'class Canvas {BigDecimal layout(){return new BigDecimal("7");}}',
            'import java.math.*; class Canvas {BigDecimal layout(){return new BigDecimal("7");}}',
            'import other.BigDecimal; class Canvas {BigDecimal layout(){return new BigDecimal("7");}}',
            IMPORTS + 'class Canvas {class BigDecimal {} BigDecimal layout(){return new BigDecimal("7");}}',
            IMPORTS + 'class Canvas {static BigDecimal UNIT = BigDecimal.ONE; BigDecimal layout(){return UNIT;}}',
            IMPORTS + 'class Canvas {static final BigDecimal UNIT = read(); BigDecimal layout(){return UNIT;}}',
            IMPORTS + 'class Canvas {static final BigDecimal UNIT = BigDecimal.ONE; BigDecimal layout(BigDecimal UNIT){return UNIT;}}',
            IMPORTS + 'enum Style{A(BigDecimal.ONE); private final BigDecimal v; Style(BigDecimal x){this.v=BigDecimal.ZERO;} BigDecimal width(){return v;}}',
            r'class Canvas { // \uu000a double layout(){ return 1.0; } }',
        ]:
            with self.subTest(source=source):
                item = extract(source)
                self.assertEqual(item["rules"], [])
                self.assertNotIn("UNLISTED", json.dumps(item))

    def test_budgets_and_tampered_ir(self):
        self.assertEqual(len(extract(EXAMPLE, max_rules=1)["rules"]), 1)
        self.assertEqual(extract(EXAMPLE, max_ast_nodes=10)["rules"], [])
        for tamper in [
            lambda r: r["numericContext"].update(precision=28),
            lambda r: r["parameters"][0].update(finiteValues=["OTHER"]),
            lambda r: r["program"]["value"]["then"].update(lineStart=0),
            lambda r: r["program"]["value"]["then"]["value"].update(value="1e900"),
            lambda r: r["program"]["value"]["then"].update(op="function"),
            lambda r: r["program"]["value"]["condition"].update(operator="gt"),
        ]:
            snap = copy.deepcopy(self.snapshot)
            rule = next(r for r in snap["rules"] if r["name"] == "Layout__layoutScale")
            tamper(rule)
            snap["rulesetDigest"] = policy.policy_ruleset_digest(snap)
            with self.assertRaises(policy.PolicyError):
                policy.query_policy_rules(snap)


if __name__ == "__main__":
    unittest.main()
