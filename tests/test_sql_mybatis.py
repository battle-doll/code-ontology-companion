"""Synthetic SQL/XML only. Parsing and lexical candidates are not execution proof."""
import hashlib
import json
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills/manage-code-ontology/scripts'))
import pipeline_adapters as adapters
import pipeline_sql_xml as sqlxml

DTD = '<!DOCTYPE mapper PUBLIC "-//mybatis.org//DTD Mapper 3.0//EN" "https://mybatis.org/dtd/mybatis-3-mapper.dtd">'


def analyze(text, path='mapper.xml', **options):
    return adapters.analyze_file(path, text, hashlib.sha256(text.encode()).hexdigest(), **options)


class MyBatisTests(unittest.TestCase):
    def test_standard_doctype_without_any_external_io(self):
        for dtd in (DTD, DTD.replace('https:', 'http:'), DTD.replace('-//mybatis.org//DTD Mapper 3.0//EN', '-///mybatis.org//DTD Mapper 3.0//EN'), '<!DOCTYPE mapper SYSTEM "https://mybatis.org/dtd/mybatis-3-mapper.dtd">', ''):
            source = dtd + '\n<mapper namespace="demo.Mapper"><select id="find">SELECT * FROM items</select></mapper>'
            with patch('builtins.open', side_effect=AssertionError('file IO')), patch.object(socket, 'socket', side_effect=AssertionError('network IO')):
                facts = analyze(source)
            self.assertEqual(1, facts['coverage']['xml']['declarationsExtracted'])
            self.assertEqual(['items'], [r['targetName'] for r in facts['records'] if r['name'] == 'SQL_REFERENCES'])

    def test_dtd_entities_and_bombs_fail_closed(self):
        cases = [
            '<!DOCTYPE mapper SYSTEM "file:///tmp/synthetic.dtd"><mapper/>',
            '<!DOCTYPE mapper SYSTEM "https://example.invalid/evil"><mapper/>',
            DTD[:-1] + ' []><mapper/>',
            '<!DOCTYPE mapper [<!ENTITY xxe SYSTEM "file:///tmp/synthetic-secret">]><mapper>&xxe;</mapper>',
            '<!DOCTYPE mapper [<!ENTITY % pe SYSTEM "https://example.invalid/evil">%pe;]><mapper/>',
            '<!DOCTYPE mapper [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;&a;">]><mapper>&b;</mapper>',
            '<mapper>&undefined;</mapper>',
            DTD + '<notMapper/>',
        ]
        for source in cases:
            with self.subTest(source=source[:30]), patch('builtins.open', side_effect=AssertionError('file IO')), patch.object(socket, 'socket', side_effect=AssertionError('network IO')):
                with self.assertRaises(adapters.AdapterError):
                    analyze(source)

    def test_comments_cdata_and_predefined_entities_are_not_declarations(self):
        facts = analyze('<mapper namespace="demo.M"><!-- <!ENTITY fake "x"> --><select id="s"><![CDATA[SELECT \'<!DOCTYPE fake>\' FROM actual]]> WHERE x &lt; 2 &amp; 1=1</select></mapper>')
        self.assertEqual(['actual'], [r['targetName'] for r in facts['records'] if r['name'] == 'SQL_REFERENCES'])

    def test_namespace_ids_includes_resultmaps_and_all_operations(self):
        source = DTD + '''
<mapper namespace='demo.Mapper'>
 <resultMap id='base' type='demo.Value'/>
 <resultMap id='child' extends='base' type='demo.Value'/>
 <sql id='columns'>id</sql>
 <select id='find' resultMap='child'>SELECT <include refid='demo.Mapper.columns'/> FROM items</select>
 <insert id='add'>INSERT INTO items(id) VALUES(#{id})</insert>
 <update id='change'>UPDATE items SET id=#{id}</update>
 <delete id='remove'>DELETE FROM items</delete>
</mapper>'''
        facts = analyze(source)
        cov = facts['coverage']['xml']
        self.assertEqual((7, 7, 0), tuple(cov[k] for k in ('declarationsDetected', 'declarationsExtracted', 'declarationsOmitted')))
        self.assertEqual({'select', 'insert', 'update', 'delete', 'sql', 'resultMap'}, {r['operation'] for r in facts['records'] if 'statementId' in r})
        for r in facts['records']:
            if r['name'] in {'MYBATIS_INCLUDE', 'MYBATIS_RESULT_MAP'}:
                self.assertEqual('file_static', r['resolution'])
                self.assertIn('object', r)
        self.assertEqual(4, cov['staticSqlReferenceCandidates'])
        self.assertFalse(cov['semanticComplete'])

    def test_original_hash_and_lines_multiline_single_quotes_duplicates_cdata(self):
        source = '<?xml version="1.0"?>\n' + DTD + '''
<!-- id="same" -->
<mapper namespace="demo.M">
  <select
     id = 'same'>
     <![CDATA[SELECT *
       FROM first_table]]>
  </select>
  <select id="same">SELECT * FROM second_table</select>
</mapper>'''
        facts = analyze(source)
        rows = [r for r in facts['records'] if r.get('statementId') == 'same']
        self.assertEqual([5, 10], [r['span']['lineStart'] for r in rows])
        self.assertEqual([9, 10], [r['span']['lineEnd'] for r in rows])
        refs = [r for r in facts['records'] if r['name'] == 'SQL_REFERENCES']
        self.assertEqual([8, 10], [r['span']['lineStart'] for r in refs])
        self.assertEqual(len(facts['records']), len({r['id'] for r in facts['records']}))
        self.assertTrue(all(r['sourceDigest'] == hashlib.sha256(source.encode()).hexdigest() for r in facts['records']))

    def test_dynamic_branches_and_interpolation_never_become_static_sql(self):
        source = '''<mapper namespace="demo.M"><select id="find">
 SELECT * FROM ${table}
 <if test="flag">JOIN optional_items ON 1=1</if>
 <choose><when test="flag">JOIN one_table ON 1=1</when><otherwise>JOIN two_table ON 1=1</otherwise></choose>
 <foreach collection="ids" item="i">#{i}</foreach>
 <include refid="${fragment}"/>
 FROM prefix${suffix}
 FROM schema.${name}
 FROM <if test="x">not_a_proven_relation</if>
 </select></mapper>'''
        facts = analyze(source)
        refs = [r for r in facts['records'] if r['name'] == 'SQL_REFERENCES']
        self.assertEqual({'optional_items', 'one_table', 'two_table'}, {r['targetName'] for r in refs})
        self.assertTrue(all(r['conditional'] for r in refs))
        reasons = {r.get('reason') for r in facts['records']}
        for reason in ('dynamic_element_if', 'dynamic_element_choose', 'dynamic_element_foreach', 'dollar_substitution', 'include_expansion_not_performed'):
            self.assertIn(reason, reasons)
        encoded = json.dumps(facts)
        self.assertNotIn('flag', encoded)
        self.assertNotIn('${table}', encoded)

    def test_malformed_xml_and_budget_boundaries(self):
        for source in ('<mapper>', '<mapper><select></mapper>', '<mapper id="a" id="b"/>', ''):
            with self.assertRaisesRegex(adapters.AdapterError, 'xml_syntax_error'):
                analyze(source)
        analyze('<x>' * 100 + '</x>' * 100)
        with self.assertRaisesRegex(adapters.AdapterError, 'xml_budget_exceeded'):
            analyze('<x>' * 101 + '</x>' * 101)
        analyze('<root><x/><x/></root>', max_ast_nodes=3)
        with self.assertRaisesRegex(adapters.AdapterError, 'xml_budget_exceeded'):
            analyze('<root><x/><x/></root>', max_ast_nodes=2)

    def test_omissions_ambiguous_includes_and_missing_namespace_remain_visible(self):
        facts = analyze('<mapper><select/><select id="bad id"/><sql id="s"/><sql id="s"/><select id="ok"><include refid="s"/><include refid="other.s"/></select></mapper>')
        cov = facts['coverage']['xml']
        self.assertEqual(2, cov['declarationsOmitted'])
        self.assertFalse(cov['declarationInventoryComplete'])
        includes = [r for r in facts['records'] if r['name'] == 'MYBATIS_INCLUDE']
        self.assertEqual(['ambiguous', 'unresolved'], [r['resolution'] for r in includes])

    def test_namespace_to_java_requires_unique_exact_interface_source(self):
        facts = analyze('<mapper namespace="demo.Mapper"/>')
        java = analyze('package demo; public interface Mapper {}', 'Mapper.java')
        target = next(r for r in java['records'] if r.get('type') == 'Interface')
        def bind(rows):
            return next(sqlxml.mybatis_java_bindings(facts, lambda namespace: rows, adapters.identifier))
        self.assertEqual('file_static', bind([target])['resolution'])
        self.assertEqual(target['sourceDigest'], bind([target])['targetEvidence']['sourceDigest'])
        self.assertEqual('unresolved', bind([])['resolution'])
        self.assertEqual('ambiguous', bind([target, dict(target, id='other')])['resolution'])
        self.assertNotIn('object', bind([dict(target, type='Class')]))
        self.assertNotIn('object', bind([dict(target, qualifiedName='other.Mapper')]))

    def test_unicode_ids_are_literal_declarations_not_omissions(self):
        facts = analyze('<mapper namespace="synthetic.Mapper"><sql id="합성열"/><select id="합성조회"><include refid="합성열"/></select></mapper>')
        self.assertEqual(0, facts['coverage']['xml']['declarationsOmitted'])
        self.assertEqual('file_static', next(r['resolution'] for r in facts['records'] if r['name'] == 'MYBATIS_INCLUDE'))

    def test_pipeline_recomputes_namespace_bindings_after_java_removal(self):
        import pipeline_store as store
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repo, workspace = root / 'source', root / 'workspace'
            repo.mkdir()
            (repo / 'Mapper.java').write_text('package demo; public interface Mapper { int find(); }')
            (repo / 'Mapper.xml').write_text(DTD + '<mapper namespace="demo.Mapper"><select id="find">SELECT * FROM items</select></mapper>')
            store.initialize(repo, workspace)
            def bindings():
                return [r for r in store.iter_records(workspace) if r['name'] == 'MYBATIS_JAVA_NAMESPACE']
            self.assertEqual('file_static', bindings()[0]['resolution'])
            (repo / 'Mapper.java').unlink()
            store.sync(workspace)
            self.assertEqual('unresolved', bindings()[0]['resolution'])
            self.assertNotIn('object', bindings()[0])

    def test_helper_is_in_cache_identity(self):
        import pipeline_store as store
        config = {'sourceRoots': ['.'], 'budgets': {}}
        before = store._spec(config)
        read = store._read
        def changed(path, *args, **kwargs):
            data = read(path, *args, **kwargs)
            return data + b'\n# synthetic helper change\n' if path.name == 'pipeline_sql_xml.py' else data
        with patch.object(store, '_read', side_effect=changed):
            self.assertNotEqual(before, store._spec(config))


class SqlTests(unittest.TestCase):
    def test_quoted_schema_dml_cte_comma_join_and_non_table_from(self):
        facts = analyze('''CREATE TABLE "app"."Items" (id int);
CREATE OR REPLACE VIEW app.summary AS SELECT * FROM "app"."Items";
WITH active AS (SELECT * FROM app.base) SELECT * FROM active a, app.other b JOIN [app].[last] c ON 1=1;
INSERT INTO `app`.`Items` (id) VALUES (1);
MERGE INTO app.dest USING app.source ON 1=1;
UPDATE app.dest SET id=2;
DELETE FROM app.dest;
SELECT EXTRACT(YEAR FROM created_at), 'FROM fake', $$ FROM fake2 $$, q'[ FROM fake3 ]' FROM app.real;
SELECT id INTO local_variable FROM app.input;
SELECT * FROM table_function(1);
SELECT * FROM ${dynamic};
''', 'demo.sql')
        refs = [r for r in facts['records'] if r['name'] == 'SQL_REFERENCES']
        names = {r['targetName'] for r in refs}
        self.assertTrue({'app.Items', 'app.base', 'app.other', 'app.last', 'app.dest', 'app.real', 'app.input', 'active'} <= names)
        self.assertFalse({'created_at', 'fake', 'fake2', 'fake3', 'local_variable', 'table_function'} & names)
        self.assertEqual('cte_or_relation_candidate', next(r['relationKind'] for r in refs if r['targetName'] == 'active'))
        self.assertEqual(2, facts['coverage']['sql']['declarations'])
        self.assertTrue(all(r['resolution'] == 'static_candidate' and r['status'] == 'runtime_unknown' for r in refs))

    def test_cte_visibility_respects_query_blocks_statements_and_qualification(self):
        source = """WITH recent AS (SELECT * FROM recent)
SELECT * FROM recent JOIN archive.recent r ON 1=1;
SELECT * FROM recent;
SELECT * FROM (
    WITH recent AS (SELECT * FROM inner_base) SELECT * FROM recent
) sub JOIN recent r ON 1=1;
WITH RECURSIVE recent AS (
    SELECT * FROM seed UNION ALL SELECT * FROM recent
), followup AS (SELECT * FROM recent)
SELECT * FROM followup;
WITH first_cte AS (SELECT * FROM later_cte),
later_cte AS (SELECT * FROM seed) SELECT * FROM later_cte;
"""
        facts = analyze(source, 'scope.sql')
        references = [row for row in facts['records'] if row.get('predicate') == 'SQL_REFERENCES']
        observed = [(row['targetName'], row['relationKind']) for row in references]
        physical, local = 'relation_candidate', 'cte_or_relation_candidate'
        self.assertEqual([
            ('recent', physical), ('recent', local), ('archive.recent', physical),
            ('recent', physical), ('inner_base', physical), ('recent', local),
            ('recent', physical), ('seed', physical), ('recent', local),
            ('recent', local), ('followup', local), ('later_cte', physical),
            ('seed', physical), ('later_cte', local),
        ], observed)

    def test_cte_alias_blocks_column_binding_to_another_relation(self):
        facts = analyze(
            "WITH recent AS (SELECT id FROM seed) "
            "SELECT recent.id FROM recent JOIN archive.recent ON 1=1",
            'alias.sql',
        )
        column = next(row for row in facts['records'] if row.get('predicate') == 'SQL_COLUMN_REFERENCE'
                      and row.get('qualifier') == 'recent')
        self.assertIsNone(column['targetName'])
        self.assertEqual('ambiguous', column['resolution'])

    def test_comments_and_literals_are_never_sql_references(self):
        facts = analyze("-- FROM ghost\n/* FROM hidden */ SELECT 'JOIN secret' FROM actual;", 'x.sql')
        self.assertEqual(['actual'], [r['targetName'] for r in facts['records'] if r['name'] == 'SQL_REFERENCES'])
        for source in ("SELECT 'unclosed", '/* unclosed'):
            with self.assertRaises(adapters.AdapterError):
                analyze(source, 'x.sql')


class ResultPropertyTests(unittest.TestCase):
    def test_nested_properties_and_prefixes_remain_documented_mapping_candidates(self):
        source='''<mapper namespace="demo.Mapper">
<resultMap id="document" type="demo.Document">
<id column="DOCUMENT_ID" property="id"/>
<association property="author" columnPrefix="C_"><result column="ID" property="id"/></association>
<collection property="items" ofType="demo.Item"><result column="ITEM_ID" property="id"/></collection>
<discriminator column="KIND"><case value="synthetic-private-case"><result column="ALT" property="alternate"/></case></discriminator>
</resultMap><select id="find" parameterType="demo.Filter" resultMap="document">SELECT o.DOCUMENT_ID FROM DOCUMENTS o</select>
</mapper>'''
        result=analyze(source);rows=result['records']
        mappings=[r for r in rows if r.get('predicate')=='MYBATIS_RESULT_PROPERTY_CANDIDATE']
        nested=next(r for r in mappings if r.get('propertyPath')==['author','id'])
        self.assertEqual(nested['columnPrefixes'],['C_']);self.assertEqual(nested['columnName'],'ID')
        self.assertEqual(nested['span']['lineStart'],4);self.assertFalse(nested['physicalSchemaVerified'])
        self.assertTrue(any(r.get('propertyPath')==['items','id'] for r in mappings))
        self.assertTrue(next(r for r in mappings if r.get('propertyPath')==['alternate'])['conditional'])
        self.assertNotIn('synthetic-private-case',str(result))
        declaration=next(r for r in rows if r.get('operation')=='resultMap')
        self.assertEqual(declaration['declaredResultType'],'demo.Document')

    def test_dynamic_mapping_attributes_remain_unresolved_without_values(self):
        result=analyze('<mapper namespace="demo.Mapper"><resultMap id="x" type="${type}"><result column="${column}" property="items[0]"/></resultMap></mapper>')
        row=next(r for r in result['records'] if r.get('predicate')=='MYBATIS_RESULT_PROPERTY_CANDIDATE')
        self.assertEqual(row['resolution'],'unresolved');self.assertIsNone(row['columnName']);self.assertIsNone(row['propertyPath'])
        self.assertNotIn('${column}',str(result))


if __name__ == '__main__':
    unittest.main()
