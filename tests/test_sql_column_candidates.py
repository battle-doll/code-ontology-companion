import hashlib
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/manage-code-ontology/scripts'))
import pipeline_adapters as a


def analyze(source):
    return a.analyze_file('example.sql', source, hashlib.sha256(source.encode()).hexdigest())


class SqlColumnCandidateTests(unittest.TestCase):
    def test_join_is_not_foreign_key_or_cardinality(self):
        result = analyze('SELECT a.total FROM documents a JOIN pages b ON a.id = b.document_id')
        rows = result['records']
        join = next(r for r in rows if r['name'] == 'SQL_JOIN_CANDIDATE')
        self.assertEqual(join['leftTable'], 'documents')
        self.assertEqual(join['rightColumn'], 'document_id')
        self.assertEqual(join['physicalForeignKey'], 'UNKNOWN')
        self.assertEqual(join['cardinality'], 'UNKNOWN')
        self.assertFalse(result['coverage']['sql']['physicalSchemaVerified'])
        ids = {r['id'] for r in rows}
        self.assertTrue(set(join['columnEvidenceIds']) <= ids)

    def test_comment_literal_and_dynamic_table_do_not_bind(self):
        source = "-- SELECT f.x FROM forged f\nSELECT 'a.id=b.id', a.id FROM ${table} a"
        result = analyze(source)
        self.assertFalse([r for r in result['records'] if r['name'] == 'SQL_JOIN_CANDIDATE'])
        columns = [r for r in result['records'] if r['name'] == 'SQL_COLUMN_REFERENCE']
        self.assertTrue(columns)
        self.assertTrue(all(r['resolution'] == 'unresolved' for r in columns))

    def test_statement_and_subquery_aliases_never_leak(self):
        result = analyze('SELECT a.id FROM documents a; SELECT a.id; SELECT x.id FROM (SELECT x.id FROM detail x) q')
        columns = [r for r in result['records'] if r['name'] == 'SQL_COLUMN_REFERENCE']
        self.assertEqual(columns[0]['tableName'], 'documents')
        self.assertIsNone(columns[1]['tableName'])
        self.assertIsNone(columns[2]['tableName'])
        self.assertEqual(columns[3]['tableName'],'detail')

    def test_ambiguous_alias_is_not_chosen(self):
        result = analyze('SELECT a.id FROM documents a JOIN detail a ON a.id=a.id')
        columns = [r for r in result['records'] if r['name'] == 'SQL_COLUMN_REFERENCE']
        self.assertTrue(all(r['resolution'] == 'ambiguous' for r in columns))
        self.assertFalse([r for r in result['records'] if r['name'] == 'SQL_JOIN_CANDIDATE'])

    def test_function_parentheses_keep_query_scope_but_subqueries_do_not_leak(self):
        result=analyze('SELECT SUM(a.page_count), (SELECT SUM(a.page_count) FROM detail a) FROM documents a')
        columns=[r for r in result['records'] if r['name']=='SQL_COLUMN_REFERENCE']
        self.assertEqual([r['tableName'] for r in columns],['documents','detail'])

    def test_literal_insert_and_update_columns_are_candidates_without_values(self):
        result=analyze("INSERT INTO documents(id,total) VALUES(#{id}, 'private'); UPDATE documents SET total=COALESCE(#{n},0), status=#{state} WHERE id=#{id}")
        rows=[r for r in result['records'] if r.get('basis')=='literal_write_column_syntax']
        self.assertEqual([(r['columnName'],r['syntaxRole']) for r in rows],[('id','insert_column_list'),('total','insert_column_list'),('total','update_assignment_target'),('status','update_assignment_target')])
        self.assertTrue(all(r['tableName']=='documents' and not r['physicalSchemaVerified'] for r in rows))
        self.assertNotIn('private',str(result))

    def test_dynamic_columns_and_update_assignment_are_not_invented_joins(self):
        result=analyze('INSERT INTO documents(${column}) VALUES(#{value}); UPDATE documents a SET a.total=b.total FROM detail b')
        self.assertFalse([r for r in result['records'] if r['name']=='SQL_JOIN_CANDIDATE'])
        self.assertFalse([r for r in result['records'] if r.get('basis')=='literal_write_column_syntax'])
        result=analyze('UPDATE documents a SET a.total=CASE WHEN a.id=1 THEN b.total ELSE 0 END, a.other=b.other FROM detail b')
        self.assertFalse([r for r in result['records'] if r['name']=='SQL_JOIN_CANDIDATE'])


if __name__ == '__main__':unittest.main()
