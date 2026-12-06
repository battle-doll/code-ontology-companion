"""Synthetic lexical regressions: source is never executed."""
import hashlib
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/manage-code-ontology/scripts'))
from source_lexical import decode_source, javascript_mask, LexicalError
import pipeline_adapters as adapters


class SourceLexicalTests(unittest.TestCase):
    def test_regex_quotes_and_comment_markers_do_not_break_declarations(self):
        source = "const a = /['\"]+/g; const b=/https?:\\/\\/[^/]+/;\nfunction Visible() {}"
        facts = adapters.analyze_file('a.js', source, hashlib.sha256(source.encode()).hexdigest())
        visible = next(r for r in facts['records'] if r['name'] == 'Visible')
        self.assertEqual(visible['span']['lineStart'], 2)
        self.assertFalse(facts['coverage']['semanticComplete'])

    def test_regex_and_templates_cannot_forge_symbols(self):
        source = 'const r=/class Ghost {} \\"/; const t=`function Fake() {} ${`class Inner {}`} `;\nclass Real {}'
        masked = javascript_mask(source)
        self.assertEqual(len(masked), len(source))
        self.assertEqual(masked.count('\n'), source.count('\n'))
        self.assertNotIn('Ghost', masked)
        self.assertNotIn('Fake', masked)
        self.assertNotIn('Inner', masked)
        self.assertIn('Real', masked)

    def test_control_regex_and_division(self):
        source = 'if (ok) /[\"\']/g.test(text); const n = 10 / 2; function Real() {}'
        self.assertIn('10 / 2', javascript_mask(source))
        self.assertIn('Real', javascript_mask(source))

    def test_invalid_input_and_budgets(self):
        for source in ['const x="broken', 'const x=/[broken', '/* broken', '`x${a']:
            with self.assertRaises(LexicalError):
                javascript_mask(source)
        with self.assertRaisesRegex(LexicalError, 'budget'):
            javascript_mask('x + ' * 100, max_tokens=5)
        with self.assertRaisesRegex(LexicalError, 'depth'):
            javascript_mask('(' * 130)

    def test_wire_hash_and_newlines_survive_legacy_decode(self):
        original = '// 합성 자료\r\nclass Example {}\r\n'.encode('cp949')
        text, encoding = decode_source(original, allow_legacy=True)
        self.assertEqual(encoding, 'cp949')
        self.assertEqual(text.encode('cp949'), original)
        self.assertEqual(text.count('\r\n'), 2)
        self.assertEqual(hashlib.sha256(original).hexdigest(), hashlib.sha256(text.encode('cp949')).hexdigest())
        with self.assertRaisesRegex(LexicalError, 'encoding'):
            decode_source(original)

    def test_bom_endianness_and_binary_rejection(self):
        for marker, codec in [(b'\xff\xfe', 'utf-16-le'), (b'\xfe\xff', 'utf-16-be')]:
            text, encoding = decode_source(marker + 'function Example() {}\n'.encode(codec))
            self.assertEqual(text, 'function Example() {}\n')
            self.assertIn('bom', encoding)
        with self.assertRaisesRegex(LexicalError, 'binary'):
            decode_source(b'class X {\x00}')


if __name__ == '__main__':
    unittest.main()
