"""Closed partial failure receipts and cross-file candidate provenance."""
import json
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/manage-code-ontology/scripts'))
from windows_fixture import protect_private_path
import pipeline_store as store
import pipeline_policy
import privacy_guard


class EnterpriseModeTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        root=Path(t.name).resolve();self.repo=root/'source';self.repo.mkdir();self.workspace=root/'knowledge'
        profile=root/'profile.json';profile.write_text(json.dumps(privacy_guard.build_profile(['Synthetic Private Person'],['example@privacy-fixture.test'])))
        protect_private_path(profile)
        env=patch.dict(os.environ,{privacy_guard.PROFILE_ENV:str(profile)});env.start();self.addCleanup(env.stop)
    def write(self,path,text):
        target=self.repo/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(text)

    def test_failed_file_keeps_failure_denominator_and_other_evidence(self):
        self.write('good.py','def eligible(n: int) -> bool:\n    return n > 0\n')
        self.write('bad.xml','<mapper><select></mapper>')
        self.write('binary.java','class Ghost {\x00}')
        result=store.initialize(self.repo,self.workspace,failure_mode='retain')
        self.assertEqual(result['coverage']['analyzedFiles'],1)
        self.assertEqual(result['coverage']['failedFiles'],1)
        self.assertEqual(result['coverage']['sourceProcessing']['denominator'],3)
        rows=list(store.iter_records(self.workspace));failure=next(r for r in rows if r['name']=='SourceAnalysisFailure')
        self.assertEqual(failure['status'],'analysis_failed')
        self.assertFalse(any(r['path']=='bad.xml' and r['kind']=='semantic_fragment' for r in rows))
        refreshed=store.sync(self.workspace)
        self.assertEqual(refreshed['coverage']['analyzedFiles'],1)
        self.assertEqual(refreshed['coverage']['failedFiles'],1)

    def test_strict_mode_still_blocks_bad_source(self):
        self.write('bad.xml','<mapper>')
        with self.assertRaises(ValueError):store.initialize(self.repo,self.workspace)
        self.assertIsNone(json.loads((self.workspace/'state.json').read_text())['currentSnapshot'])

    def test_large_ui_keeps_policy_unsupported_metadata_and_original_evidence(self):
        source='<FDL><Form id="SyntheticForm"><!--'+('x'*(2*1024*1024+32))+'--><Dataset id="Items"/></Form></FDL>'
        self.write('screen.xfdl',source)
        result=store.initialize(self.repo,self.workspace,max_source_bytes=8*1024*1024)
        self.assertEqual(result['coverage']['analyzedFiles'],1)
        self.assertEqual(result['coverage']['failedFiles'],0)
        with store.open_reader(self.workspace,result['snapshotId']) as reader:
            facts=reader.file_facts('screen.xfdl')
        self.assertEqual(facts['sourceDigest'],hashlib.sha256(source.encode()).hexdigest())
        self.assertEqual(facts['policy']['rules'],[])
        self.assertIn('unsupported_policy_language',facts['policy']['coverage']['reasons'])
        self.assertTrue(any(r.get('type')=='UiDataset' for r in facts['records']))

    def test_non_newline_controls_do_not_expand_semantic_coverage_source_lines(self):
        source='class Example {\r\n/* synthetic\vcomment\fcontinued */\r\npublic boolean enabled(boolean value){ return value; }\r\n}\r\n'
        (self.repo/'Example.java').write_bytes(source.encode())
        result=store.initialize(self.repo,self.workspace,java_scope='lexical-module')
        rows=list(store.iter_records(self.workspace,snapshot_id=result['snapshotId']))
        coverage=next(r for r in rows if r.get('name')=='SemanticCoverage')
        self.assertEqual(coverage['span'],{'lineStart':1,'lineEnd':4})
        raw=(self.repo/'Example.java').read_bytes()
        self.assertEqual(raw,source.encode())
        self.assertTrue(all(r['sourceDigest']==hashlib.sha256(raw).hexdigest()for r in rows))
        self.assertTrue(all(r.get('span',{}).get('lineEnd',1)<=5 for r in rows))

    def test_native_cp949_policy_keeps_original_wire_digest(self):
        source='// 합성 주석\nclass Example { public boolean editingAllowed(boolean enabled) { return enabled; } }\n'
        raw=source.encode('cp949');(self.repo/'Example.java').write_bytes(raw)
        result=store.initialize(self.repo,self.workspace,java_scope='lexical-module')
        rows=list(store.iter_records(self.workspace,snapshot_id=result['snapshotId']))
        digest=hashlib.sha256(raw).hexdigest()
        self.assertTrue(rows)
        self.assertTrue(all(row['sourceDigest']==digest for row in rows))
        self.assertTrue(any(row['kind']=='policy_rule' for row in rows))

    def test_policy_failure_records_closed_source_reason_without_publishing(self):
        self.write('safe.py','def editing_allowed(enabled: bool) -> bool:\n    return enabled\n')
        with patch('pipeline_policy.extract_policy_rules',side_effect=pipeline_policy.PolicyError('source_quota')):
            with self.assertRaises(pipeline_policy.PolicyError):store.initialize(self.repo,self.workspace)
        attempt=json.loads((self.workspace/'last-coverage-attempt.json').read_text())
        failed=next(row for row in attempt['entries']if row['path']=='safe.py')
        self.assertEqual(failed['reason'],'policy_source_quota')
        self.assertIsNone(json.loads((self.workspace/'state.json').read_text())['currentSnapshot'])
        receipt=json.loads(next((self.workspace/'.jobs').glob('*/receipt.json')).read_text())
        self.assertEqual(receipt['status'],'failed')

    def test_git_metadata_churn_keeps_application_pin_and_records_both_counts(self):
        self.write('safe.py','def enabled(value: bool) -> bool:\n    return value\n')
        def checkpoint(phase):
            if phase=='before_source_recheck':self.write('.git/objects/aa/synthetic-object','opaque metadata')
        with patch.object(store,'_checkpoint',side_effect=checkpoint):result=store.initialize(self.repo,self.workspace)
        coverage=result['coverage'];recheck=coverage['inventoryRecheck']
        self.assertEqual(recheck['status'],'ignored_git_metadata_changed')
        self.assertEqual(recheck['initial']['knownEntries'],1)
        self.assertEqual(recheck['final']['knownEntries'],2)
        self.assertEqual(coverage['sourceProcessing']['denominator'],1)
        self.write('.git/refs/remotes/origin/synthetic-ref','opaque metadata')
        synced=store.sync(self.workspace)
        self.assertEqual(synced['status'],'no_change')
        self.assertEqual(synced['snapshotId'],result['snapshotId'])

    def test_non_git_exclusion_change_still_blocks_without_false_file_failure(self):
        self.write('safe.py','def enabled(value: bool) -> bool:\n    return value\n')
        def checkpoint(phase):
            if phase=='before_source_recheck':self.write('node_modules/synthetic/private.js','opaque metadata')
        with patch.object(store,'_checkpoint',side_effect=checkpoint):
            with self.assertRaisesRegex(store.PipelineError,'source_or_generator_changed_during_analysis'):
                store.initialize(self.repo,self.workspace)
        receipt=json.loads(next((self.workspace/'.jobs').glob('*/receipt.json')).read_text())
        self.assertEqual(receipt['failure'],{'phase':'source_recheck','code':'source_or_generator_changed_during_analysis'})
        attempt=json.loads((self.workspace/'last-coverage-attempt.json').read_text())
        self.assertEqual(attempt['summary']['counts'],{'analyzed':1})
        self.assertIsNone(json.loads((self.workspace/'state.json').read_text())['currentSnapshot'])

    def test_application_hash_change_still_blocks_even_with_git_metadata_churn(self):
        self.write('safe.py','def enabled(value: bool) -> bool:\n    return value\n')
        def checkpoint(phase):
            if phase=='before_source_recheck':
                self.write('.git/objects/aa/synthetic-object','opaque metadata')
                self.write('safe.py','def enabled(value: bool) -> bool:\n    return not value\n')
        with patch.object(store,'_checkpoint',side_effect=checkpoint):
            with self.assertRaisesRegex(store.PipelineError,'source_or_generator_changed_during_analysis'):
                store.initialize(self.repo,self.workspace)

    def test_git_named_link_boundary_is_not_ignored_as_metadata_churn(self):
        row={'path':'.git/objects/synthetic','status':'excluded','reason':'ignored_directory'}
        source={'path':'safe.py','status':'eligible','sourceDigest':'a'*64}
        def discovery(entries):return {'detectedFiles':1,'sourceBytes':10,'unsupportedFiles':0,'excludedFiles':0,'excludedDirectories':0,'inventory':{'entries':entries,'frontiers':[]}}
        baseline=discovery([source]);ignored=discovery([source,row])
        linked=discovery([source,{**row,'status':'blocked','reason':'linked_source_forbidden'}])
        self.assertEqual(store._analysis_inventory_digest(baseline),store._analysis_inventory_digest(ignored))
        self.assertNotEqual(store._analysis_inventory_digest(baseline),store._analysis_inventory_digest(linked))

    def test_paused_run_recovers_after_ignored_git_metadata_changes(self):
        self.write('safe.py','def enabled(value: bool) -> bool:\n    return value\n')
        def checkpoint(phase):
            if phase=='after_file':raise store.PipelineCancelled()
        with patch.object(store,'_checkpoint',side_effect=checkpoint):
            with self.assertRaises(store.PipelineCancelled):store.initialize(self.repo,self.workspace)
        self.write('.git/objects/aa/synthetic-object','opaque metadata')
        result=store.recover(self.workspace)
        self.assertEqual(result['recoveredRunCount'],1)
        self.assertEqual(result['coverage']['analyzedFiles'],1)
        self.assertIsNotNone(json.loads((self.workspace/'state.json').read_text())['currentSnapshot'])

    def test_inventory_receipt_larger_than_one_mib_is_bounded_and_readable(self):
        self.workspace.mkdir();job=self.workspace/'.jobs'/('run-'+'a'*32);job.mkdir(parents=True)
        receipt={'runId':job.name,'snapshotId':'ps-'+'b'*32,'status':'paused',
                 'discovery':{'entries':[{'path':'.git/objects/synthetic/'+str(i)+'x'*160,'status':'excluded','reason':'ignored_directory'}for i in range(6000)]}}
        store._atomic(job/'receipt.json',receipt)
        self.assertGreater((job/'receipt.json').stat().st_size,1024*1024)
        self.assertEqual(store._receipts(self.workspace)[0][1],receipt)
        with patch.object(store,'INVENTORY_JSON_MAX',1024):
            with self.assertRaisesRegex(store.PipelineError,'file_boundary_or_budget_invalid'):store._receipts(self.workspace)

    def test_cte_references_do_not_link_to_documented_schema_tables(self):
        self.write('query.sql', 'WITH recent AS (SELECT id FROM seed) SELECT recent.id FROM recent; '
                   'SELECT id FROM recent;')
        self.write('schema.md', '## RECENT\n|column|type|\n|---|---|\n|ID|INT|\n\n'
                   '## SEED\n|column|type|\n|---|---|\n|ID|INT|\n')
        result = store.initialize(self.repo, self.workspace)
        references = store.query(self.workspace, result['snapshotId'], predicate='SQL_REFERENCES')['records']
        schema_links = store.query(self.workspace, result['snapshotId'],
                                   predicate='SQL_DOCUMENT_SCHEMA_CANDIDATE')['records']
        recent = [row for row in references if row['targetName'] == 'recent']
        self.assertEqual({'cte_or_relation_candidate', 'relation_candidate'},
                         {row['relationKind'] for row in recent})
        linked_refs = {row['sourceRecordId'] for row in schema_links if 'object' in row}
        self.assertEqual({row['id'] for row in references if row['relationKind'] == 'relation_candidate'},
                         linked_refs)
        cte_id = next(row['id'] for row in recent if row['relationKind'] == 'cte_or_relation_candidate')
        self.assertFalse(any(row['sourceRecordId'] == cte_id for row in schema_links))

    def test_scoped_duplicate_fqns_and_candidate_links_are_source_bound(self):
        source='''package synthetic;
import org.springframework.web.bind.annotation.GetMapping;
class Controller {
@GetMapping("/documents") public String list(){ session.selectList("synthetic.DocumentMapper.find"); return "documents"; }
}'''
        self.write('app/src/main/java/Controller.java',source)
        self.write('other/src/main/java/Controller.java',source.replace('/documents','/other'))
        self.write('app/src/main/webapp/list.jsp','<form action="/documents" method="get"></form>')
        self.write('app/src/main/resources/mapper.xml','<mapper namespace="synthetic.DocumentMapper"><select id="find">select o.ID from DOCUMENTS o</select></mapper>')
        self.write('docs/schema.md','## DOCUMENTS\n|column|type|\n|---|---|\n|ID|INT|\n')
        result=store.initialize(self.repo,self.workspace,java_scope='lexical-module',failure_mode='retain')
        self.assertEqual(result['coverage']['failedFiles'],0)
        rows=list(store.iter_records(self.workspace))
        types=[r for r in rows if r.get('qualifiedName')=='synthetic.Controller' and r.get('kind')=='symbol']
        self.assertEqual(len({r['id'] for r in types}),2)
        for name in ['UI_ENDPOINT_CANDIDATE','JAVA_MAPPER_DECLARATION_CANDIDATE','SQL_DOCUMENT_SCHEMA_CANDIDATE','ENDPOINT_HANDLER_CANDIDATE']:
            links=[r for r in rows if r.get('name')==name and r['resolution']=='unique_source_candidate']
            self.assertTrue(links,name)
            for link in links:
                self.assertFalse(link['runtimeVerified']);self.assertIn('targetSourceDigest',link)
        self.repo.rename(self.repo.with_name('source-hidden'))
        self.assertEqual(result['snapshotId'],store.status(self.workspace)['snapshotId'])

    def test_screen_service_mapper_schema_chain_stays_candidate_with_source_offline(self):
        self.write('web/src/main/java/Controller.java','''package synthetic;
import application.DocumentService;
import org.springframework.web.bind.annotation.PostMapping;
class Controller { DocumentService service;
@PostMapping("/documents") public void submit(){service.saveDocument();}
}''')
        self.write('service/src/main/java/DocumentService.java','''package application;
class DocumentService { public void saveDocument(){ session.insert("application.Mapper.save"); } }''')
        self.write('web/src/main/webapp/form.jsp','<form action="/documents" method="post"></form>')
        self.write('service/src/main/resources/mapper.xml','<mapper namespace="application.Mapper"><insert id="save">insert into DOCUMENTS(ID) values(#{id})</insert></mapper>')
        self.write('docs/schema.md','## DOCUMENTS\n|column|type|\n|---|---|\n|ID|INT|\n')
        result=store.initialize(self.repo,self.workspace,java_scope='lexical-module')
        self.repo.rename(self.repo.with_name('source-hidden'))
        rows=list(store.iter_records(self.workspace));by_id={r['id']:r for r in rows}
        link=next(r for r in rows if r.get('predicate')=='JAVA_TYPED_METHOD_CANDIDATE')
        self.assertEqual(link['resolution'],'unique_source_candidate');self.assertEqual(link['classpath'],'UNKNOWN')
        self.assertEqual(by_id[link['subject']]['name'],'submit');self.assertEqual(by_id[link['object']]['name'],'saveDocument')
        self.assertNotEqual(link['predicate'],'CALLS');self.assertFalse(link['runtimeVerified'])
        for name in ['UI_ENDPOINT_CANDIDATE','ENDPOINT_HANDLER_CANDIDATE','JAVA_MAPPER_DECLARATION_CANDIDATE','SQL_DOCUMENT_SCHEMA_CANDIDATE']:
            self.assertTrue(any(r.get('predicate')==name and r.get('object') in by_id for r in rows),name)
        self.assertEqual(result['snapshotId'],store.status(self.workspace)['snapshotId'])
        outgoing=store.query(self.workspace,snapshot_id=result['snapshotId'],kind='assertion',subject_id=link['subject'],predicate='JAVA_TYPED_METHOD_CANDIDATE')
        incoming=store.query(self.workspace,snapshot_id=result['snapshotId'],object_id=link['object'],predicate='JAVA_TYPED_METHOD_CANDIDATE')
        exact_path=store.query(self.workspace,snapshot_id=result['snapshotId'],path='web/src/main/java/Controller.java',record_ids=[link['id']])
        self.assertEqual(outgoing['total'],1);self.assertEqual(incoming['total'],1);self.assertEqual(exact_path['returned'],1)
        self.assertEqual(outgoing['records'][0]['id'],link['id'])
        for kwargs in ({'path':'../private'}, {'subject_id':True}, {'predicate':'x'*101}):
            with self.assertRaises(store.PipelineError):store.query(self.workspace,snapshot_id=result['snapshotId'],**kwargs)

    def test_typed_cross_module_candidates_keep_duplicate_targets_ambiguous(self):
        self.write('web/src/main/java/Use.java','import application.Service; class Use { Service service; void run(){service.apply();service.needsArgument();} }')
        text='package application; class Service { void apply(){} void needsArgument(int n){} }'
        self.write('one/src/main/java/Service.java',text);self.write('two/src/main/java/Service.java',text)
        store.initialize(self.repo,self.workspace,java_scope='lexical-module')
        rows=list(store.iter_records(self.workspace));links=[r for r in rows if r.get('predicate')=='JAVA_TYPED_METHOD_CANDIDATE']
        self.assertEqual(len(links),1);self.assertEqual(links[0]['resolution'],'ambiguous')
        self.assertNotIn('object',links[0]);self.assertEqual(links[0]['candidateCountLowerBound'],2)

    def test_refresh_removes_stale_relation_index_and_old_pin_stays_readable(self):
        self.write('web/src/main/java/Use.java','import application.Service; class Use { Service service; void run(){service.apply();} }')
        self.write('core/src/main/java/Service.java','package application; class Service { void apply(){} }')
        old=store.initialize(self.repo,self.workspace,java_scope='lexical-module')['snapshotId']
        original=store.query(self.workspace,snapshot_id=old,predicate='JAVA_TYPED_METHOD_CANDIDATE')
        self.assertEqual(original['total'],1)
        self.write('core/src/main/java/Service.java','package application; class Service { void different(){} }')
        new=store.sync(self.workspace)['snapshotId']
        self.assertEqual(store.query(self.workspace,snapshot_id=new,predicate='JAVA_TYPED_METHOD_CANDIDATE')['total'],0)
        self.assertEqual(store.query(self.workspace,snapshot_id=old,predicate='JAVA_TYPED_METHOD_CANDIDATE')['total'],1)

    def test_legacy_index_absence_is_explicit_and_ordinary_reads_still_work(self):
        self.write('one.py','def allowed(x: int) -> bool:\n    return x > 0\n')
        original=store._resolve
        def legacy(dbs,*args,**kwargs):
            result=original(dbs,*args,**kwargs)
            for db in dbs:db.execute('DROP TABLE relationships');db.commit()
            return result
        with patch.object(store,'_resolve',side_effect=legacy):sid=store.initialize(self.repo,self.workspace)['snapshotId']
        self.assertGreater(store.query(self.workspace,snapshot_id=sid)['total'],0)
        with self.assertRaisesRegex(store.PipelineError,'relationship_index_unavailable'):
            store.query(self.workspace,snapshot_id=sid,predicate='CALLS')

    def test_result_and_parameter_type_links_require_selected_source_declarations(self):
        self.write('core/src/main/java/Document.java','package demo; class Document {}')
        self.write('core/src/main/java/Filter.java','package demo; class Filter {}')
        self.write('data/src/main/resources/mapper.xml','<mapper namespace="demo.Mapper"><resultMap id="document" type="demo.Document"><id column="ID" property="id"/></resultMap><select id="find" parameterType="demo.Filter" resultMap="document">SELECT a.ID FROM DOCUMENTS a</select></mapper>')
        sid=store.initialize(self.repo,self.workspace,java_scope='lexical-module')['snapshotId']
        for predicate in ['MYBATIS_RESULT_TYPE_CANDIDATE','MYBATIS_PARAMETER_TYPE_CANDIDATE']:
            result=store.query(self.workspace,snapshot_id=sid,predicate=predicate)
            self.assertEqual(result['total'],1);link=result['records'][0]
            self.assertEqual(link['resolution'],'unique_source_candidate');self.assertFalse(link['runtimeVerified'])
            self.assertIn('type_aliases_and_effective_result_or_parameter_binding_unverified',link['limitations'])


if __name__=='__main__':unittest.main()
