import importlib.util
from pathlib import Path
import unittest
p=Path(__file__).with_name('qa04_ci_hosted.py');spec=importlib.util.spec_from_file_location('proof',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class Contract(unittest.TestCase):
 def test_pins_and_graph(self):
  rows=m.locked();self.assertEqual(len(rows),15);self.assertEqual(rows['ffmpeg']['bottle_tag'],'arm64_tahoe');self.assertEqual(rows['ca-certificates']['bottle_tag'],'all')
  for n,d in m.WITNESSES.items():self.assertTrue(m.exact(p.parent/n,d))
 def test_policy(self):
  self.assertIn('(deny network*)',m.POLICY);self.assertIn('(remote ip "localhost:*")',m.POLICY);self.assertNotIn('192.0.2.1',m.POLICY)
 def test_versions(self):
  self.assertEqual(m.version({'stable':'9.1','revision':1}),'9.1_1');self.assertEqual(m.version({'stable':'4.1','revision':0}),'4.1')
if __name__=='__main__':unittest.main()
