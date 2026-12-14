import hashlib
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/manage-code-ontology/scripts'))
import pipeline_adapters as a
import pipeline_java

def facts(source):return a.analyze_file('Controller.java',source,hashlib.sha256(source.encode()).hexdigest())

class JavaRouteTests(unittest.TestCase):
    def test_import_bound_prefix_and_http_method_preserve_source(self):
        source='import org.springframework.web.bind.annotation.*;\n@RequestMapping("/documents")\npublic class Controller {\n@PostMapping("/create")\npublic String create() {return "documents/complete";}\n}'
        result=facts(source);row=next(r for r in result['records'] if r.get('operation')=='http_endpoint')
        self.assertEqual(row['routePath'],'/documents/create');self.assertEqual(row['httpMethods'],['POST']);self.assertEqual(row['span']['lineStart'],4)
        self.assertEqual(source[row['sourceRange']['charStart']:row['sourceRange']['charEnd']],'@PostMapping("/create")')
        self.assertEqual(row['handlerName'],'create')

    def test_comments_strings_dynamic_and_concatenation_never_bind(self):
        source='import org.springframework.web.bind.annotation.*; class Controller { /* @GetMapping("/fake") */ String text="@GetMapping(\\"/forged\\")"; @PostMapping("/prefix" + suffix) public void create() {} }'
        result=facts(source);self.assertFalse([r for r in result['records'] if r.get('operation')=='http_endpoint'])
        self.assertTrue(any(r['name']=='HTTP_MAPPING_UNRESOLVED' for r in result['records']))

    def test_custom_annotation_does_not_become_spring_mapping(self):
        result=facts('class Controller { @GetMapping("/path") public void f(){} }')
        self.assertFalse([r for r in result['records'] if r.get('operation')=='http_endpoint'])

    def test_mapper_literal_call_keeps_receiver_unknown(self):
        source='class Store { public Object find(){ return session.selectOne("demo.Document.find", params); } public void f(){ session.selectList("demo."+suffix); } }'
        rows=[r for r in facts(source)['records'] if r['name']=='MYBATIS_STATEMENT_CALL']
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['targetName'],'demo.Document.find');self.assertEqual(rows[0]['resolution'],'declared_candidate')

    def test_literal_response_and_noncontroller_returns_are_not_views(self):
        for source in ['class Helper { public String value(){return "documents/page";} }',
            'import org.springframework.web.bind.annotation.*; @RestController class C { @GetMapping("/x") public String x(){return "documents/page";} }']:
            self.assertFalse([r for r in facts(source)['records'] if r['name']=='JAVA_VIEW_CANDIDATE'])

    def test_native_java_projection_keeps_declared_mapper_calls(self):
        source='class Store { public Object find(){ return session.selectOne("demo.Document.find"); } }'
        result=pipeline_java.enrich(facts(source),a.core.build_java_index({'Controller.java':source}))
        self.assertTrue(any(r['name']=='MYBATIS_STATEMENT_CALL' for r in result['records']))

if __name__=='__main__':unittest.main()
