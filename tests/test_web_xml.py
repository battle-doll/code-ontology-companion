"""Synthetic deployment descriptors only. No container or company source."""
import hashlib
import json
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills/manage-code-ontology/scripts'))
import pipeline_adapters as adapters
import pipeline_web_xml as webxml


def analyze(text, path='WEB-INF/web.xml', **options):
    return adapters.analyze_file(path, text, hashlib.sha256(text.encode()).hexdigest(), **options)


DESCRIPTOR = '''<web-app xmlns="https://jakarta.ee/xml/ns/jakartaee" version="6.0" metadata-complete="true">
 <servlet><servlet-name>front</servlet-name><servlet-class>example.FrontServlet</servlet-class><load-on-startup>1</load-on-startup><async-supported>true</async-supported>
  <init-param><param-name>mode</param-name><param-value>SYNTHETIC_PRIVATE_VALUE</param-value></init-param>
 </servlet>
 <filter><filter-name>guard</filter-name><filter-class>example.GuardFilter</filter-class></filter>
 <listener><listener-class>example.StartListener</listener-class></listener>
 <servlet-mapping><servlet-name>front</servlet-name><url-pattern>/api/*</url-pattern><url-pattern>*.sample</url-pattern></servlet-mapping>
 <filter-mapping><filter-name>guard</filter-name><url-pattern>/*</url-pattern><dispatcher>REQUEST</dispatcher><dispatcher>ASYNC</dispatcher></filter-mapping>
 <filter-mapping><filter-name>guard</filter-name><servlet-name>front</servlet-name></filter-mapping>
 <context-param><param-name>setting</param-name><param-value>ANOTHER_SYNTHETIC_PRIVATE_VALUE</param-value></context-param>
</web-app>'''


class WebXmlTests(unittest.TestCase):
    def test_declarations_links_dispatchers_order_and_private_values(self):
        facts = analyze(DESCRIPTOR)
        cov = facts['coverage']['xml']['webApp']
        self.assertEqual({'servlet': 1, 'filter': 1, 'listener': 1, 'servlet-mapping': 1, 'filter-mapping': 2,
                          'url-pattern': 3, 'dispatcher': 2, 'implementationReference': 3, 'namedReference': 4,
                          'parameter': 2}, cov['detected'])
        self.assertEqual(cov['detected'], cov['extracted'])
        self.assertTrue(cov['supportedInventoryComplete'])
        self.assertFalse(cov['semanticComplete'])
        rows = facts['records']
        for predicate in ('WEB_SERVLET_MAPPING', 'WEB_FILTER_MAPPING', 'WEB_FILTER_SERVLET_TARGET', 'WEB_URL_PATTERN', 'WEB_DISPATCHER'):
            links = [r for r in rows if r['name'] == predicate]
            self.assertTrue(links)
            self.assertTrue(all(r['resolution'] == 'file_static' and 'object' in r for r in links))
        mappings = [r for r in rows if r.get('operation') == 'filter-mapping']
        self.assertEqual([1, 2], [r['descriptorOrder'] for r in mappings])
        self.assertTrue(all(not r['runtimeOrderKnown'] for r in mappings))
        servlet = next(r for r in rows if r.get('operation') == 'servlet')
        self.assertEqual(1, servlet['loadOnStartupDeclared'])
        self.assertTrue(servlet['asyncSupportedDeclared'])
        classes = [r for r in rows if r['name'] == 'WEB_CLASS_REFERENCE']
        self.assertTrue(all(r['resolution'] == 'declared_name' and 'object' not in r for r in classes))
        encoded = json.dumps(facts)
        self.assertNotIn('SYNTHETIC_PRIVATE_VALUE', encoded)
        self.assertNotIn('ANOTHER_SYNTHETIC_PRIVATE_VALUE', encoded)

    def test_supported_namespaces_and_schema_locations_do_not_trigger_io(self):
        for namespace in sorted(webxml.WEB_NAMESPACES):
            source = '<web-app' + (' xmlns="' + namespace + '"' if namespace else '') + ' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:schemaLocation="https://example.invalid/not-read.xsd"><servlet><servlet-name>s</servlet-name><servlet-class>example.S</servlet-class></servlet></web-app>'
            with self.subTest(namespace=namespace), patch('builtins.open', side_effect=AssertionError('file IO')), patch.object(socket, 'socket', side_effect=AssertionError('network IO')):
                facts = analyze(source)
            self.assertEqual(1, facts['coverage']['xml']['webApp']['extracted']['servlet'])

    def test_duplicate_missing_and_wildcard_targets_are_never_guessed(self):
        source = '''<web-app>
<servlet><servlet-name>s</servlet-name><servlet-class>example.One</servlet-class></servlet>
<servlet><servlet-name>s</servlet-name><servlet-class>example.Two</servlet-class></servlet>
<filter><filter-name>f</filter-name><filter-class>example.F</filter-class></filter>
<servlet-mapping><servlet-name>s</servlet-name><url-pattern>/x</url-pattern></servlet-mapping>
<filter-mapping><filter-name>missing</filter-name><servlet-name>*</servlet-name></filter-mapping>
</web-app>'''
        facts = analyze(source)
        links = [r for r in facts['records'] if r['name'] in {'WEB_SERVLET_MAPPING', 'WEB_FILTER_MAPPING', 'WEB_FILTER_SERVLET_TARGET'}]
        self.assertEqual(['ambiguous', 'unresolved', 'wildcard_unresolved'], [r['resolution'] for r in links])
        self.assertTrue(all('object' not in r for r in links))
        self.assertTrue(facts['coverage']['xml']['webApp']['supportedInventoryComplete'])
        self.assertFalse(facts['coverage']['xml']['webApp']['namedReferencesResolved'])

    def test_url_pattern_categories_and_interpolation_omissions(self):
        patterns = ['', '/', '/*', '/area/*', '*.sample', '/exact', '${dynamic}', '/bad*']
        source = '<web-app><servlet><servlet-name>s</servlet-name><servlet-class>example.S</servlet-class></servlet><servlet-mapping><servlet-name>s</servlet-name>' + ''.join('<url-pattern>' + p + '</url-pattern>' for p in patterns) + '</servlet-mapping></web-app>'
        facts = analyze(source)
        cov = facts['coverage']['xml']['webApp']
        self.assertEqual(8, cov['detected']['url-pattern'])
        self.assertEqual(6, cov['extracted']['url-pattern'])
        self.assertEqual(2, cov['omitted']['url-pattern'])
        self.assertFalse(cov['supportedInventoryComplete'])
        self.assertEqual({'context_root', 'default', 'path', 'extension', 'exact'}, {r['patternType'] for r in facts['records'] if r.get('operation') == 'url-pattern'})
        self.assertNotIn('${dynamic}', json.dumps(facts))

    def test_foreign_namespace_or_nested_name_does_not_forge_components(self):
        facts = analyze('<web-app xmlns="https://jakarta.ee/xml/ns/jakartaee" xmlns:f="urn:foreign"><f:servlet><f:servlet-name>forged</f:servlet-name></f:servlet><servlet><servlet-name><span>nested</span></servlet-name></servlet></web-app>')
        cov = facts['coverage']['xml']['webApp']
        self.assertEqual(1, cov['detected']['servlet'])
        self.assertEqual(1, cov['omitted']['servlet'])
        self.assertNotIn('forged', json.dumps(facts))
        unknown = analyze('<web-app xmlns="urn:unknown"><servlet><servlet-name>forged</servlet-name></servlet></web-app>')
        self.assertFalse(unknown['coverage']['xml']['webApp']['namespaceSupported'])
        self.assertNotIn('forged', json.dumps(unknown))

    def test_hash_and_original_lines_survive_comments_cdata_and_namespaces(self):
        source = '''<?xml version="1.0"?>
<web-app xmlns="http://xmlns.jcp.org/xml/ns/javaee">
<!-- <servlet><servlet-name>fake</servlet-name></servlet> -->
<servlet>
 <servlet-name>s</servlet-name>
 <servlet-class>example.S</servlet-class>
</servlet>
<servlet-mapping><servlet-name>s</servlet-name>
 <url-pattern><![CDATA[/real/*]]></url-pattern>
</servlet-mapping>
</web-app>'''
        facts = analyze(source)
        servlet = next(r for r in facts['records'] if r.get('operation') == 'servlet')
        pattern = next(r for r in facts['records'] if r.get('operation') == 'url-pattern')
        self.assertEqual({'lineStart': 4, 'lineEnd': 7}, servlet['span'])
        self.assertEqual({'lineStart': 9, 'lineEnd': 9}, pattern['span'])
        self.assertTrue(all(r['sourceDigest'] == hashlib.sha256(source.encode()).hexdigest() for r in facts['records']))
        self.assertEqual(len(facts['records']), len({r['id'] for r in facts['records']}))

    def test_existing_xxe_syntax_depth_node_and_record_guards_remain(self):
        for source in ('<!DOCTYPE web-app [<!ENTITY x SYSTEM "file:///tmp/synthetic">]><web-app>&x;</web-app>',
                       '<!DOCTYPE web-app SYSTEM "https://example.invalid/external.dtd"><web-app/>',
                       '<web-app><servlet></web-app>'):
            with self.assertRaises(adapters.AdapterError):
                analyze(source)
        with self.assertRaisesRegex(adapters.AdapterError, 'xml_budget_exceeded'):
            analyze('<web-app>' + '<x>' * 101 + '</x>' * 101 + '</web-app>')
        with self.assertRaisesRegex(adapters.AdapterError, 'xml_budget_exceeded'):
            analyze('<web-app><x/><x/></web-app>', max_ast_nodes=2)
        with self.assertRaisesRegex(adapters.AdapterError, 'record_budget_exceeded'):
            analyze(DESCRIPTOR, max_records=2)

    def test_jsp_listener_parameter_names_and_unsupported_settings_are_explicit(self):
        facts = analyze('<web-app><servlet><servlet-name>page</servlet-name><jsp-file>/synthetic.jsp</jsp-file></servlet><security-constraint/><session-config/><servlet-mapping><servlet-name>page</servlet-name><url-pattern>/</url-pattern></servlet-mapping></web-app>')
        ref = next(r for r in facts['records'] if r['name'] == 'WEB_JSP_REFERENCE')
        self.assertEqual('/synthetic.jsp', ref['targetName'])
        self.assertNotIn('object', ref)
        cov = facts['coverage']['xml']['webApp']
        self.assertEqual({'security-constraint': 1, 'session-config': 1}, cov['unsupportedElements'])
        self.assertTrue(cov['hasUnsupportedSettings'])
        self.assertTrue(cov['supportedInventoryComplete'])

    def test_pipeline_persists_real_edges_and_recomputes_changed_descriptor(self):
        import pipeline_store as store
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repo, workspace = root / 'source', root / 'workspace'
            repo.mkdir()
            path = repo / 'web.xml'
            path.write_text(DESCRIPTOR)
            store.initialize(repo, workspace)
            rows = list(store.iter_records(workspace))
            self.assertTrue(any(r['name'] == 'WEB_SERVLET_MAPPING' and 'object' in r for r in rows))
            routes = store.query(workspace, term='/api/*')['records']
            self.assertEqual(['/api/*'], [r['routePattern'] for r in routes])
            path.write_text(DESCRIPTOR.replace('<servlet-name>front</servlet-name><url-pattern>', '<servlet-name>missing</servlet-name><url-pattern>'))
            store.sync(workspace)
            rows = [r for r in store.iter_records(workspace) if r['name'] == 'WEB_SERVLET_MAPPING']
            self.assertEqual(1, len(rows))
            self.assertEqual('unresolved', rows[0]['resolution'])
            self.assertNotIn('object', rows[0])

    def test_mcp_exposes_sealed_web_relations_and_route_search(self):
        import importlib.util
        import os
        import pipeline_acl as acl
        import pipeline_access as access
        import pipeline_store as store
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repo, workspace = root / 'source', root / 'workspace'
            repo.mkdir()
            (repo / 'web.xml').write_text(DESCRIPTOR)
            with patch.dict(os.environ, {'CODE_ONTOLOGY_HOME': str(root / 'registry'), acl.PRINCIPAL_ENV: 'local-owner'}):
                result = store.initialize(repo, workspace)
                acl.initialize_access(workspace)
                access.register(str(workspace))
                spec = importlib.util.spec_from_file_location('web_xml_mcp_test', ROOT / 'mcp/server.py')
                server = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(server)
                arguments = {'workspace_id': result['workspaceId'], 'snapshot_id': result['snapshotId'], 'kind': 'framework', 'term': '/api/*'}
                response = server._handle({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'ontology_pipeline_search', 'arguments': arguments}})['result']
                self.assertFalse(response['isError'], response)
                records = response['structuredContent']['data']['records']
                self.assertEqual(['/api/*'], [r['routePattern'] for r in records])
                arguments.update(kind='assertion', term='WEB_SERVLET_MAPPING')
                response = server._handle({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {'name': 'ontology_pipeline_search', 'arguments': arguments}})['result']
                self.assertFalse(response['isError'], response)
                self.assertEqual('file_static', response['structuredContent']['data']['records'][0]['resolution'])

    def test_web_helper_changes_invalidate_file_cache(self):
        import pipeline_store as store
        config = {'sourceRoots': ['.'], 'budgets': {}}
        before, read = store._spec(config), store._read
        def changed(path, *args, **kwargs):
            data = read(path, *args, **kwargs)
            return data + b'\n# synthetic change\n' if path.name == 'pipeline_web_xml.py' else data
        with patch.object(store, '_read', side_effect=changed):
            self.assertNotEqual(before, store._spec(config))


if __name__ == '__main__':
    unittest.main()
