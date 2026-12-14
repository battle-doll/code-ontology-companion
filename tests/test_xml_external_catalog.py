import hashlib
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/manage-code-ontology/scripts'))
import pipeline_adapters as a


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


if __name__ == '__main__':unittest.main()
