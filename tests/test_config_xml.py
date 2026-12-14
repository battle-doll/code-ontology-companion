import hashlib
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/manage-code-ontology/scripts'))
import pipeline_adapters as a


def facts(source):return a.analyze_file('example.xml', source, hashlib.sha256(source.encode()).hexdigest())


class ConfigXmlTests(unittest.TestCase):
    def test_spring_refs_and_private_values(self):
        source = '<beans>\n<bean id="service" class="demo.Service"><property name="store" ref="store"/><property name="key" value="synthetic-private-value"/></bean>\n<bean id="store" class="demo.Store"/><import resource="classpath:/config/app.xml"/></beans>'
        result = facts(source)
        row = next(r for r in result['records'] if r['name']=='CONFIG_BEAN_REFERENCE')
        self.assertEqual(row['resolution'],'file_static')
        self.assertIn(row['object'],{r['id'] for r in result['records']})
        self.assertEqual(row['span']['lineStart'],2)
        self.assertNotIn('synthetic-private-value',str(result))

    def test_tiles_view_source_without_execution_association(self):
        result = facts('<tiles-definitions><definition name="document.page" template="/WEB-INF/layout.jsp"><put-attribute name="body" value="/WEB-INF/order/page.jsp"/></definition></tiles-definitions>')
        targets=[r['targetName'] for r in result['records'] if r['name']=='VIEW_TEMPLATE']
        self.assertEqual(len(targets),2)
        self.assertFalse(result['coverage']['xml']['configuration']['runtimeVerified'])

    def test_dynamic_resource_never_becomes_path(self):
        result=facts('<beans><import resource="${environment}/secret.xml"/></beans>')
        row=next(r for r in result['records'] if r['name']=='CONFIG_RESOURCE_REFERENCE')
        self.assertEqual(row['resolution'],'unresolved');self.assertIsNone(row['targetName'])

    def test_wsdl_and_xsd_are_contracts_not_live_endpoints(self):
        source='<definitions xmlns="http://schemas.xmlsoap.org/wsdl/"><portType name="DocumentPort"><operation name="submit"><input message="m:Request"/></operation></portType></definitions>'
        result=facts(source)
        self.assertTrue(any(r.get('framework')=='WsdlOperation' for r in result['records']))
        self.assertTrue(any(r['name']=='API_CONTRACT_REFERENCE' for r in result['records']))
        source='<schema xmlns="http://www.w3.org/2001/XMLSchema"><element name="document" type="xs:string"/></schema>'
        self.assertTrue(any(r.get('framework')=='XsdElement' for r in facts(source)['records']))


if __name__=='__main__':unittest.main()
