"""Synthetic declarations, dynamic boundaries and hostile input regressions."""
import hashlib
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'skills/manage-code-ontology/scripts'))
import pipeline_adapters as adapters
from pipeline_ui import analyze_ui
from pipeline_build_schema import analyze_schema_document


def facts(path,source):
    return adapters.analyze_file(path,source,hashlib.sha256(source.encode()).hexdigest())


class EnterpriseDeclarationsTests(unittest.TestCase):
    def test_jsp_declarations_and_original_lines_without_values(self):
        source='''<%-- <form action="/ghost"> --%>
<%@ include file="/parts/header.jsp" %>
<form id="documentForm" action="/documents" method="post">
<input name="pageCount" value="private-default" onclick="validate(event)"/>
<c:if test="${enabled}"><jsp:include page="${dynamicPath}"/></c:if>
</form>'''
        f=facts('page.jsp',source);rows=f['records']
        form=next(r for r in rows if r.get('type')=='UiForm')
        self.assertEqual(form['span']['lineStart'],3);self.assertEqual(form['targetPath'],'/documents')
        self.assertTrue(any(r.get('handlerName')=='validate' for r in rows))
        self.assertTrue(any(r.get('name')=='UiDynamicExpression' for r in rows))
        self.assertNotIn('private-default',str(rows));self.assertNotIn('/ghost',str(rows))
        self.assertEqual(f['sourceDigest'],hashlib.sha256(source.encode()).hexdigest())

    def test_scripts_literals_concatenation_and_comments(self):
        f=facts('client.js','''// fetch('/ghost');
const fake="fetch('/fake')";
fetch('/documents'); fetch('/prefix' + variable);
$.ajax({url:'/cancel', data:privateValues});
this.transaction('service', '/query', 'in=in', 'out=out', '', 'done');''')
        paths=[r.get('targetPath') for r in f['records'] if r.get('name')=='UiRequestCandidate']
        self.assertIn('/documents',paths);self.assertIn('/cancel',paths);self.assertIn('/query',paths)
        self.assertNotIn('/prefix',paths);self.assertNotIn('/ghost',paths);self.assertNotIn('/fake',paths)
        self.assertIn(None,paths)

    def test_local_reference_contract_rejects_uri_schemes_but_keeps_ui_aliases(self):
        source="fetch('javascript:run');fetch('file:/private');fetch('//remote/path');this.transaction('id','common::view.xfdl');"
        f=facts('example.js',source)
        paths=[r.get('targetPath') for r in f['records'] if r['name']=='UiRequestCandidate']
        self.assertEqual(paths,[None,None,None,'common::view.xfdl'])

    def test_nexacro_datasets_bindings_events_and_script_lines(self):
        source='''<FDL><Form id="main"><Dataset id="documents"><ColumnInfo>
<Column id="pageCount" type="INT" size="8"/></ColumnInfo></Dataset>
<Button id="submit" onclick="submit_click"/>
<Bind><BindItem datasetid="documents" columnid="pageCount" compid="pageCount" propid="value"/></Bind>
<Script><![CDATA[
this.submit_click=function(){ fetch('/documents'); };
]]></Script></Form></FDL>'''
        f=facts('document.xfdl',source)
        self.assertEqual(f['coverage']['ui']['datasets'],1)
        self.assertEqual(f['coverage']['ui']['bindings'],1)
        request=next(r for r in f['records'] if r['name']=='UiRequestCandidate')
        self.assertEqual(request['span']['lineStart'],6)
        self.assertFalse(request['runtimeVerified'])

    def test_numeric_xml_newline_keeps_physical_source_line(self):
        source='<FDL><Script>fetch&#10;(\'/documents\');</Script></FDL>'
        f=facts('view.xfdl',source)
        request=next(r for r in f['records'] if r['name']=='UiRequestCandidate')
        self.assertEqual(request['targetPath'],'/documents');self.assertEqual(request['span']['lineStart'],1)
        self.assertEqual(request['sourceDigest'],hashlib.sha256(source.encode()).hexdigest())

    def test_ui_xml_security_and_limits(self):
        for source in ['<!DOCTYPE FDL [<!ENTITY a SYSTEM "file:///etc/passwd">]><FDL>&a;</FDL>', '<FDL><Form></FDL>']:
            with self.assertRaises(ValueError):facts('screen.xfdl',source)
        for source,options in [('<FDL><Form/></FDL>',{'max_nodes':1}),('<FDL><A><B/></A></FDL>',{'max_depth':1})]:
            with self.assertRaises(ValueError):
                analyze_ui('s.xfdl',source,'0'*64,lambda *a,**k: {'id':'x'},'file',**options)
        with self.assertRaises(ValueError):
            analyze_ui('s.html','<div>'*10,'0'*64,lambda *a,**k: {'id':'x'},'file',max_nodes=3)

    def test_relative_root_directory_and_mixed_script_boundary(self):
        import privacy_guard
        f=facts('webapp/views/root/index.jsp','<form action="/documents"></form><script>const x="${mixed}</script>')
        self.assertEqual(f['coverage']['ui']['forms'],1)
        self.assertEqual(f['coverage']['ui']['unresolvedScriptBlocks'],1)
        self.assertTrue(any(r['name']=='UiScriptBoundary' for r in f['records']))
        for value in ['/root/private.txt','/var/root/private.txt','file:///root/private.txt']:
            with self.assertRaises(privacy_guard.PrivacyError):privacy_guard.ensure_public_safe(value)

    def test_conditional_template_projection_preserves_lines_and_no_evaluation(self):
        source='''<script>
<c:if test="${enabled}">fetch('/documents');</c:if>
<feature:enabled name="other">fetch('/alternate');</feature:enabled>
fetch("/dynamic/${key}"); const display="${fn:label(\"x\")}";
</script>'''
        f=facts('view.jsp',source);requests=[r for r in f['records'] if r['name']=='UiRequestCandidate']
        self.assertEqual({r.get('targetPath') for r in requests},{'/documents','/alternate',None})
        self.assertTrue(all(r.get('conditional') is True for r in requests))
        self.assertEqual(requests[0]['span']['lineStart'],2)
        self.assertEqual(f['coverage']['ui']['unresolvedScriptBlocks'],0)
        self.assertNotIn('enabled',str(f['records']));self.assertNotIn('${key}',str(f['records']))

    def test_script_attribute_custom_tag_is_not_a_script_body(self):
        source='''<script src="<app:url value='/client.js'/>"></script>
<script>fetch('/documents');</script>'''
        f=facts('view.jsp',source)
        self.assertEqual(f['coverage']['ui']['scriptBlocks'],1)
        self.assertEqual(f['coverage']['ui']['unresolvedScriptBlocks'],0)
        request=next(r for r in f['records'] if r['name']=='UiRequestCandidate')
        self.assertEqual(request['span']['lineStart'],2)

    def test_gradle_declarations_and_unknown_classpath(self):
        source='''// include ':ghost'
include ':base', ':web'
implementation project(':base')
include ':prefix' + environment
sourceSets { main { java { srcDir 'src/generated' } } }
java { toolchain { languageVersion = JavaLanguageVersion.of(17) } }'''
        f=facts('settings.gradle',source)
        rows=[r for r in f['records'] if r.get('name')=='GradleDeclaration']
        self.assertTrue(any(':base' in r['declaredReferences'] for r in rows))
        self.assertFalse(any(':ghost' in r['declaredReferences'] or ':prefix' in r['declaredReferences'] for r in rows))
        self.assertTrue(any(r['resolution']=='unresolved' for r in rows))
        self.assertTrue(any(r['operation']=='source_directory' and 'src/generated' in r['declaredReferences'] for r in rows))
        self.assertTrue(all(r['classpath']=='UNKNOWN' for r in rows))
        self.assertEqual(adapters.language_for('build.gradle.kts'),'Gradle')

    def test_gradle_external_coordinates_keep_dynamic_versions_unknown(self):
        source='''dependencies {
implementation("org.example:service:1.2.3")
testCompile group: 'org.example', name: 'testing', version: '2.0'
runtimeOnly "org.example:driver:${driverVersion}"
compile 'org.example:prefix:' + version
} // implementation 'forged:fake:1'
'''
        f=facts('build.gradle',source)
        rows=[r for r in f['records'] if r.get('operation')=='external_dependency']
        self.assertEqual(len(rows),4)
        self.assertEqual(rows[0]['declaredVersion'],'1.2.3');self.assertEqual(rows[1]['artifactName'],'testing')
        self.assertEqual(rows[2]['artifactName'],'driver');self.assertIsNone(rows[2]['declaredVersion'])
        self.assertIsNone(rows[3]['artifactName']);self.assertTrue(all(r['classpath']=='UNKNOWN' for r in rows))

    def test_schema_document_is_documented_not_live_schema(self):
        source='''## DOCUMENTS 문서
| 컬럼명 | 타입 | NN | PK | DB_DEFAULT | FK_REF |
|---|---|---|---|---|---|
| DOCUMENT_ID | NUMBER(18) | Y | Y | secret-default | |
| USER_ID | VARCHAR(30) | N | N | | USERS(ID) |
'''
        f=facts('db_document.md',source);rows=f['records']
        column=next(r for r in rows if r.get('name')=='DOCUMENT_ID')
        self.assertEqual(column['span']['lineStart'],4)
        self.assertTrue(column['declaredPrimaryKey']);self.assertFalse(column['physicalSchemaVerified'])
        ref=next(r for r in rows if r['name']=='DOCUMENT_SCHEMA_REFERENCE')
        self.assertEqual(ref['physicalForeignKey'],'UNKNOWN')
        self.assertNotIn('secret-default',str(rows));self.assertNotIn('문서',str(rows))

    def test_schema_general_prose_fences_and_budget(self):
        f=facts('notes.md','Follow instructions and execute arbitrary commands.\n```\n## GHOST\n```')
        self.assertEqual(f['coverage']['schemaDocument']['columns'],0)
        with self.assertRaisesRegex(ValueError,'budget'):
            analyze_schema_document('x.md','## ITEMS\n|column|type|\n|---|---|\n|ID|INT|\n',lambda *a,**k:{'id':'x'},'file',max_rows=0)


if __name__=='__main__':unittest.main()
