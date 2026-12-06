"""Synthetic artifact classifications retain discovery and privacy boundaries."""
from pathlib import Path
import json
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/manage-code-ontology/scripts'))
import inventory_policy as policy
import source_inventory
import pipeline_store


class InventoryPolicyTests(unittest.TestCase):
    def test_excluded_large_artifact_is_counted_without_content_read(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t).resolve()
            (root / 'vendor.js').write_text('x' * 100)
            (root / 'app.js').write_text('function Example() {}')
            selected = {'format': policy.FORMAT, 'entries': [{'path': 'vendor.js',
                'category': 'third_party_distribution', 'bytes': 100}]}
            reads = []
            def read(path):
                reads.append(path.name)
                return path.read_bytes()
            result = source_inventory.inventory(root, ['.'], {'.js': 'JavaScript'},
                max_source_bytes=50, file_policy=policy.classifier(selected), read_file=read)
            self.assertEqual(result['summary']['denominator'], 2)
            self.assertEqual(reads, ['app.js'])
            self.assertEqual(result['entries'][1]['reason'], 'reviewed_third_party_distribution')

    def test_link_and_protected_file_cannot_be_admitted(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t).resolve()
            (root / 'credentials.json').write_text('{}')
            selected = {'format': policy.FORMAT, 'entries': [{'path': 'credentials.json',
                'category': 'generated_ide_catalog', 'bytes': 2}]}
            result = source_inventory.inventory(root, ['.'], {'.json': 'Config'},
                file_policy=policy.classifier(selected), read_file=lambda p: self.fail('protected read'))
            self.assertEqual(result['entries'][0]['reason'], 'protected_nonstructural_file')

    def test_invalid_classifications_paths_duplicates_and_sizes_fail(self):
        base = {'path': 'a.js', 'category': 'third_party_distribution', 'bytes': 1}
        for patch in [{'path': '../a'}, {'category': 'hide_application'}, {'bytes': -1}, {'bytes': True}]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                policy.validate({'format': policy.FORMAT, 'entries': [{**base, **patch}]})
        with self.assertRaises(ValueError):
            policy.validate({'format': policy.FORMAT, 'entries': [base, base]})
        with self.assertRaisesRegex(ValueError, 'metadata_changed'):
            policy.classifier({'format': policy.FORMAT, 'entries': [base]})('a.js', 2)

    def test_policy_changes_analysis_spec_and_cannot_be_loaded_from_source(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t).resolve()
            repo = root / 'source'; repo.mkdir()
            source_policy = repo / 'policy.json'
            value = {'format': policy.FORMAT, 'entries': []}
            source_policy.write_text(json.dumps(value))
            with self.assertRaisesRegex(pipeline_store.PipelineError, 'outside_source'):
                pipeline_store.load_inventory_policy(source_policy, repo)
            config = {'sourceRoots': ['.'], 'budgets': pipeline_store.DEFAULT_BUDGETS}
            self.assertNotEqual(pipeline_store._spec(config),
                pipeline_store._spec({**config, 'inventoryPolicy': value}))


if __name__ == '__main__':
    unittest.main()
