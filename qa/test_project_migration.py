import json
import tempfile
import unittest
from pathlib import Path

import project_migration as migration

class MigrationTest(unittest.TestCase):
    def test_strict_bounded_json(self):
        for data in (b'[]', b'{"version":1,"version":2}',b'{"version":NaN}',b'\xff',
                     b' '* (migration.MAX_BYTES+1)):
            with self.subTest(data=data[:50]),self.assertRaises(ValueError):
                migration.parse(data)
        report,copy=migration.review(b'{"version":2}',lambda _:self.fail('version bypass'),lambda _:self.fail('version bypass'))
        self.assertFalse(report['canCopy']);self.assertEqual(report['sourceVersion'],2);self.assertIsNone(copy)

    def test_comparison_distinguishes_loss_and_limits(self):
        original={'version':1,'id':'fixture','name':'fixture','width':1280,'height':720,
                  'fps':30,'tracks':[],'assets':[],'clips':[{'opacity':2,'unknown':True}]}
        normalized={**original,'clips':[{'opacity':1}]}
        inspect=lambda _: {'missing':[],'issues':[]}
        report,_=migration.review(json.dumps(original).encode(),inspect,lambda _:normalized)
        self.assertEqual(report['comparison'],'complete')
        self.assertEqual([(i['name'],i['reason']) for i in report['issues']],
                         [('clips[1].opacity','changed'),('clips[1].unknown','omitted')])
        oversized={**original,**{f'unsupported{i}':True for i in range(102)}}
        report,result=migration.review(json.dumps(oversized).encode(),inspect,lambda _:normalized)
        self.assertEqual(report['comparison'],'limited')
        self.assertEqual(len(report['issues']),100)
        self.assertIsNone(result)
        only100={**original,**{f'unsupported{i}':True for i in range(98)}}
        report,_=migration.review(json.dumps(only100).encode(),inspect,lambda _:normalized)
        self.assertEqual(report['comparison'],'complete')
        self.assertEqual(len(report['issues']),100)

    def test_fresh_copy_does_not_touch_original(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);source=folder/'initial.cutstudio.json'; source.write_bytes(b'old original')
            def write(path,obj):path.write_text(json.dumps(obj))
            copy=migration.make_copy({'id':'initial','name':'Fixture'},folder,write)
            self.assertNotEqual(copy['id'],'initial')
            self.assertEqual(source.read_bytes(),b'old original')
            self.assertEqual(json.loads((folder/(copy['id']+'.cutstudio.json')).read_text()),copy)
