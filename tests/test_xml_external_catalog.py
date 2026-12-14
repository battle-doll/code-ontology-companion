import hashlib
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/manage-code-ontology/scripts'))
import pipeline_adapters as a
import pipeline_sql_xml as xml
import pipeline_store as store


IBATIS = ('<!DOCTYPE sqlMap PUBLIC "-//ibatis.apache.org//DTD SQL Map 2.0//EN"\n'
          ' "http://ibatis.apache.org/dtd/sql-map-2.dtd">')
SPRING = ('<!DOCTYPE beans PUBLIC "-//SPRING//DTD BEAN 2.0//EN"'
          ' "http://www.springframework.org/dtd/spring-beans-2.0.dtd">')
CHECKSTYLE = ('<!DOCTYPE suppressions PUBLIC "-//Checkstyle//DTD SuppressionFilter Configuration 1.2//EN"'
              ' "https://checkstyle.org/dtds/suppressions_1_2.dtd">')
UNKNOWN = '<!DOCTYPE document SYSTEM "https://example.invalid/unsupported.dtd">'


def analyze(source):return a.analyze_file('example.xml', source, hashlib.sha256(source.encode()).hexdigest())


class XmlExternalCatalogTests(unittest.TestCase):
    def test_catalog_references_are_inert_and_keep_original_lines(self):
        for root, url in [('configuration', 'HTTP://MYBATIS.ORG/dtd/mybatis-3-config.dtd'),
                          ('tiles-definitions', 'http://tiles.apache.org/dtds/tiles-config_3_0.dtd'),
                          ('module', 'https://checkstyle.org/dtds/configuration_1_3.dtd')]:
            source = '<!DOCTYPE '+root+' SYSTEM "'+url+'">\n<'+root+'/>'
            with patch('urllib.request.urlopen', side_effect=AssertionError('external IO')):
                facts = analyze(source)
            self.assertTrue(facts['coverage']['xml']['parseSucceeded'])
            self.assertEqual(facts['sourceDigest'], hashlib.sha256(source.encode()).hexdigest())

    def test_catalog_never_admits_external_entities_or_other_destinations(self):
        for source in [
            '<!DOCTYPE configuration SYSTEM "file:///etc/passwd"><configuration/>',
            '<!DOCTYPE configuration SYSTEM "http://example.invalid/dtd/mybatis-3-config.dtd"><configuration/>',
            '<!DOCTYPE configuration SYSTEM "http://mybatis.org/dtd/mybatis-3-config.dtd?x=1"><configuration/>',
            '<!DOCTYPE configuration SYSTEM "http://mybatis.org/dtd/mybatis-3-config.dtd"><mapper/>',
            '<!DOCTYPE configuration SYSTEM "http://mybatis.org/dtd/mybatis-3-config.dtd" [<!ENTITY x SYSTEM "file:///etc/passwd">]><configuration>&x;</configuration>',
        ]:
            with self.subTest(source=source), self.assertRaises(a.AdapterError):analyze(source)

    def test_public_grammars_preserve_declarations_without_external_io(self):
        sources = [
            IBATIS + '\n<sqlMap>\n<select id="readDocument">SELECT title FROM documents</select></sqlMap>',
            SPRING + '\n<beans><bean id="document" class="demo.Document"/></beans>',
            CHECKSTYLE + '\n<suppressions><suppress files="ignored" checks="all"/></suppressions>',
        ]
        with patch('builtins.open', side_effect=AssertionError('file IO')), \
                patch.object(socket, 'socket', side_effect=AssertionError('network IO')):
            sql, beans, checks = [analyze(source) for source in sources]
        for result in (sql, beans, checks):
            coverage = result['coverage']['xml']
            self.assertTrue(coverage['doctypePublicIdStandard'])
            self.assertFalse(coverage['semanticComplete'])
            self.assertTrue(coverage['doctype'].endswith('_external_not_loaded'))
        self.assertEqual(sql['records'][1]['span']['lineStart'], 4)
        self.assertEqual(sql['records'][1]['framework'], 'IBatisDeclaration')
        self.assertEqual(sql['coverage']['xml']['declarationsExtracted'], 1)
        self.assertNotIn('SELECT title', str(sql))
        self.assertEqual(beans['records'][1]['framework'], 'SpringBean')
        self.assertTrue(checks['coverage']['xml']['configuration']['structureOnly'])
        self.assertNotIn('ignored', str(checks))

    def test_ibatis_scope_stops_at_direct_statement_ids(self):
        result = analyze(IBATIS + '<sqlMap><select><select id="nested"/></select>'
                         '<resultMap id="document"/><update id="${dynamic}"/></sqlMap>')
        coverage = result['coverage']['xml']
        self.assertEqual(coverage['declarationsDetected'], 3)
        self.assertEqual(coverage['declarationsExtracted'], 1)
        self.assertEqual(coverage['omissionReasons'], {'missing_or_unsupported_id': 2})
        self.assertFalse(coverage['configuration']['statementBodiesAnalyzed'])
        self.assertNotIn('nested', str(result))
        self.assertNotIn('${dynamic}', str(result))

    def test_exclusion_requires_valid_document_and_safe_label(self):
        for source in (UNKNOWN + '<document/>',
                       SPRING.replace('BEAN 2.0', 'OTHER') + '<beans/>',
                       IBATIS.replace('http://ibatis.apache.org', 'https://example.invalid') + '<sqlMap/>'):
            with self.subTest(source=source), self.assertRaises(a.ExcludedXmlDeclaration):
                analyze(source)
            with self.assertRaisesRegex(xml.SqlXmlError, 'external_xml_declaration_forbidden'):
                xml.parse_xml(source)
        for source in [UNKNOWN + '<other/>', UNKNOWN + '<document>', UNKNOWN + '<document>&value;</document>',
                       UNKNOWN + '<document id="&value;"/>', SPRING + '<beans id="&value;"/>',
                       UNKNOWN[:-1] + ' [<!ENTITY value "text">]><document/>',
                       UNKNOWN.replace('https:', 'file:') + '<document/>',
                       UNKNOWN.replace('example.', 'example..') + '<document/>',
                       UNKNOWN.replace('invalid/', 'invalid:443/') + '<document/>',
                       SPRING.replace('.dtd"', '.dtd?"') + '<beans/>',
                       SPRING.replace('www.', '@www.') + '<beans/>']:
            with self.subTest(source=source), self.assertRaises(a.AdapterError) as error:
                analyze(source)
            self.assertNotIsInstance(error.exception, a.ExcludedXmlDeclaration)
        with self.assertRaisesRegex(xml.SqlXmlError, 'xml_budget_exceeded'):
            xml.parse_xml(UNKNOWN + '<document><section/></document>', max_nodes=1)
        checked = analyze('<!-- 문서 -->' + SPRING + '<beans id="&amp;"><![CDATA[&value;]]></beans>')
        self.assertTrue(checked['coverage']['xml']['parseSucceeded'])

    def test_ui_xml_unknown_reference_still_checks_the_body(self):
        xml_header = UNKNOWN.replace('DOCTYPE document', 'DOCTYPE taglib')
        for body, expected in [('<taglib/>', a.ExcludedXmlDeclaration),
                               ('<taglib id="&unknown;"/>', a.AdapterError)]:
            source = xml_header + body
            with self.assertRaises(expected) as error:
                a.analyze_file('documents.tld', source, hashlib.sha256(source.encode()).hexdigest())
            self.assertIs(type(error.exception), expected)

    def test_default_pipeline_keeps_other_files_and_rechecks_exclusion(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            repo, workspace = root / 'documents', root / 'index'
            repo.mkdir()
            sources = {'a.xml': UNKNOWN + '<document><bean id="ignored"/></document>',
                       'b.xml': IBATIS + '<sqlMap><select id="readDocument"/></sqlMap>',
                       'c.xml': SPRING + '<beans><bean id="document"/></beans>',
                       'd.xml': CHECKSTYLE + '<suppressions/>',
                       'e.py': 'class Document: pass'}
            for name, source in sources.items():
                (repo / name).write_text(source, encoding='utf-8')
            result = store.initialize(repo, workspace)
            coverage = result['coverage']
            self.assertEqual(coverage['sourceProcessing']['denominator'], 5)
            self.assertEqual(coverage['analyzedFiles'], 4)
            self.assertEqual(coverage['failedFiles'], 0)
            self.assertEqual(coverage['excludedFiles'], 1)
            self.assertEqual(coverage['sourceProcessing']['state'], 'PARTIAL')
            self.assertEqual(coverage['completeness'], 'PARTIAL')
            with store.open_reader(workspace, result['snapshotId']) as reader:
                entry = next(row for row in reader.coverage()['entries'] if row['path'] == 'a.xml')
                self.assertEqual(entry['reason'], 'xml_external_doctype_excluded')
                self.assertEqual(entry['status'], 'excluded')
                self.assertFalse(reader.read_policy_records()['coverage']['complete'])
            rows = list(store.iter_records(workspace))
            self.assertTrue(any(row['name'] == 'Document' for row in rows))
            skipped = next(row for row in rows if row['name'] == 'SourceAnalysisExclusion')
            self.assertEqual((skipped['path'], skipped['reason']), ('a.xml', 'xml_external_doctype_excluded'))
            self.assertEqual(skipped['status'], 'analysis_excluded')
            self.assertNotIn('unsupported.dtd', str(rows))
            self.assertFalse(any(row['name'] == 'ignored' for row in rows))
            self.assertEqual(store.sync(workspace)['status'], 'no_change')
            (repo / 'a.xml').write_text(UNKNOWN + '<document>&value;</document>', encoding='utf-8')
            with self.assertRaises(ValueError) as error:
                store.sync(workspace)
            self.assertEqual(error.exception.source_failure, ('a.xml', 'xml_entity_forbidden'))
            self.assertEqual(store.status(workspace)['snapshotId'], result['snapshotId'])
            (repo / 'a.xml').write_text('<document/>', encoding='utf-8')
            fixed = store.sync(workspace)['coverage']
            self.assertEqual(fixed['sourceProcessing']['state'], 'COMPLETE')
            self.assertEqual(fixed['excludedFiles'], 0)
            self.assertEqual(fixed['analyzedFiles'], 5)


if __name__ == '__main__':unittest.main()
