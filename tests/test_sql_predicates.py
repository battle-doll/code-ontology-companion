import hashlib
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/manage-code-ontology/scripts'))
import pipeline_adapters as a
from pipeline_sql_xml import sql_tokens, source_lines
from pipeline_sql_predicates import predicate_candidates

class SqlPredicateTests(unittest.TestCase):
    def test_predicates_keep_order_parentheses_and_opaque_values(self):
        source="SELECT a.id FROM demo a WHERE (a.flag='synthetic-private-value' OR a.qty>0) AND a.id IS NOT NULL"
        result=a.analyze_file('demo.sql',source,hashlib.sha256(source.encode()).hexdigest())
        row=next(r for r in result['records'] if r.get('operation')=='sql_guard_fragment')
        self.assertEqual(row['clause'],'WHERE');self.assertEqual(row['interpretation'],'SYNTAX_ONLY')
        self.assertFalse(row['schemaTruthVerified']);self.assertFalse(row['executionObserved'])
        self.assertNotIn('synthetic-private-value',str(result))
        self.assertIn({'kind':'identifier_or_keyword','name':'OR'},row['expressionTokens'])
        self.assertTrue(any(x['kind']=='opaque_literal' for x in row['expressionTokens']))

    def test_predicate_omission_is_counted_not_claimed_complete(self):
        source='SELECT x FROM demo WHERE '+ 'a=1 AND '*10+'b=2';rows=[]
        def add(kind,name,line,**fields):
            row={'id':str(len(rows)),'span':{'lineStart':line},**fields};rows.append(row);return row
        coverage=predicate_candidates(sql_tokens(source,source_lines(source)),add,'owner',max_tokens=4)
        self.assertGreater(coverage['omittedPredicateTokens'],0)
        self.assertFalse(coverage['predicateSemanticsComplete'])
        self.assertEqual(rows[0]['resolution'],'unresolved')

    def test_numeric_literal_digits_cannot_reconstruct_a_withheld_value(self):
        source='SELECT id FROM demo WHERE external_id=1234567890123'
        result=a.analyze_file('demo.sql',source,hashlib.sha256(source.encode()).hexdigest())
        row=next(r for r in result['records'] if r.get('operation')=='sql_guard_fragment')
        numeric=[t for t in row['expressionTokens'] if t['kind']=='opaque_numeric_literal']
        self.assertTrue(numeric);self.assertTrue(all(t['value']=='UNKNOWN' for t in numeric))
        self.assertEqual(row['literalValues'],'NOT_COLLECTED')

if __name__=='__main__':unittest.main()
