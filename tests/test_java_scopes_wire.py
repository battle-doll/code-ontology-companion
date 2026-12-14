"""Scope identity and original encoding evidence, using synthetic source only."""
import hashlib
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/manage-code-ontology/scripts'))
import code_ontology_core as core
import pipeline_adapters as adapters
import pipeline_java
import pipeline_documentation
import policy_semantics
from source_lexical import decode_source,encode_source
from pipeline_java_scopes import build_scoped_indexes


class ScopedWireTests(unittest.TestCase):
    def test_same_fqn_different_modules_and_source_sets_are_distinct(self):
        text='package synthetic; public class Example { public int value(){return 1;} }'
        sources={p:text for p in ['one/src/main/java/Example.java','two/src/main/java/Example.java','one/src/test/java/Example.java']}
        with self.assertRaises(core.DuplicateDeclarationError):core.build_java_index(sources)
        scoped=build_scoped_indexes(sources)
        identities=[]
        for path in sources:
            index=scoped.for_file(path);identities.append(index.types['synthetic.Example']['id'])
            self.assertEqual(set(index.files),{path})
        self.assertEqual(len(set(identities)),3)
        self.assertEqual(scoped.coverage['crossModuleClasspath'],'UNKNOWN')

    def test_within_scope_duplicates_fallback_without_merging(self):
        text='package synthetic; class Example {}'
        scoped=build_scoped_indexes({'one/src/main/java/a/E.java':text,'one/src/main/java/b/E.java':text})
        self.assertEqual(scoped.coverage['fallbackFiles'],2)
        self.assertEqual(scoped.coverage['failedFiles'],0)
        bad=build_scoped_indexes({'one/src/main/java/E.java':text+' class Example {}'})
        self.assertEqual(bad.coverage['failedFiles'],1)

    def test_lazy_scope_has_same_pins_counts_and_fallback_as_eager(self):
        text='package synthetic; class Example { int value(){return 1;} }'
        sources={'one/src/main/java/a/E.java':text,'one/src/main/java/b/E.java':text,'two/src/test/java/E.java':text}
        eager=build_scoped_indexes(sources);lazy=build_scoped_indexes(sources,lazy=True)
        for path in sorted(sources):
            self.assertEqual(eager.for_file(path).fingerprint,lazy.for_file(path).fingerprint)
        self.assertEqual(eager.summary(),lazy.summary())
        bad=build_scoped_indexes({'one/E.java':text+' class Example {}'},lazy=True)
        with self.assertRaises(core.DuplicateDeclarationError):bad.for_file('one/E.java')
        self.assertEqual(bad.coverage['failedFiles'],1)

    def test_encoded_hash_annotations_comments_and_source_spans(self):
        text='// 합성 주석\r\npackage synthetic;\r\n@Deprecated public class Example { boolean f(int n){ return n > 0; } }\r\n'
        for encoding in ['utf-8','cp949','utf-16-le-bom','utf-16-be-bom']:
            with self.subTest(encoding=encoding):
                raw=encode_source(text,encoding);decoded,label=decode_source(raw,allow_legacy=True)
                digest=hashlib.sha256(raw).hexdigest();path='Example.java'
                index=core.build_java_index({path:decoded},source_encodings={path:label})
                facts=adapters.analyze_file(path,decoded,digest)
                facts=pipeline_java.enrich(facts,index)
                context=pipeline_java.semantic_type_context(facts,index)
                semantics=policy_semantics.extract_semantics(decoded,'Java',path,digest,source_encoding=label,java_type_context=context)
                self.assertTrue(semantics['coverage']['inventoryComplete'])
                docs=pipeline_documentation.extract_documentation(decoded,'Java',path,digest,source_encoding=label)
                self.assertTrue(docs['coverage']['lexicalComplete'])
                comment=docs['fragments'][0];span=comment['sourceRange']
                self.assertEqual(comment['commentSha256'],hashlib.sha256(raw[span['byteStart']:span['byteEnd']]).hexdigest())
                self.assertEqual(comment['span']['lineStart'],1)
                self.assertEqual(index.files[path]['sourceHash'],digest)

    def test_bounded_generic_overloads_do_not_collapse(self):
        source='''class First {} class Second {} class Example {
public <T extends First> void apply(T input) {}
public <T extends Second> void apply(T input) {}
}'''
        index=core.build_java_index({'Example.java':source})
        methods=[m for m in index.methods.values() if m['name']=='apply']
        self.assertEqual(len(methods),2)
        self.assertEqual({m['qualified_name'] for m in methods},{'Example#apply(First)','Example#apply(Second)'})
        self.assertTrue(all(m['parameter_references'][0]['resolution']=='type_variable' for m in methods))

    def test_nested_generic_bounds_preserve_distinct_erasure_and_return_type(self):
        source='''import java.util.Map; import java.util.Collection; class Example {
private <T extends Map<?,?>> void apply(T input, boolean flag) {}
private <T extends Collection<?>> void apply(T input, boolean flag) {}
}'''
        index=core.build_java_index({'Example.java':source})
        methods=[m for m in index.methods.values() if m['name']=='apply']
        self.assertEqual(len(methods),2)
        self.assertEqual({m['parameter_types'][0] for m in methods},{'java.util.Map','java.util.Collection'})
        self.assertTrue(all(m['return_reference']['rawType']=='void' for m in methods))
        self.assertTrue(all(m['parameter_references'][0]['resolution']=='type_variable' for m in methods))


if __name__=='__main__':unittest.main()
