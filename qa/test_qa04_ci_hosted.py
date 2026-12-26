import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch
p=Path(__file__).with_name('qa04_ci_hosted.py');spec=importlib.util.spec_from_file_location('proof',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class Contract(unittest.TestCase):
 def test_pins_and_graph(self):
  rows=m.locked();self.assertEqual(len(rows),15);self.assertEqual(rows['ffmpeg']['bottle_tag'],'arm64_tahoe');self.assertEqual(rows['ca-certificates']['bottle_tag'],'all')
  for n,d in m.WITNESSES.items():self.assertTrue(m.exact(p.parent/n,d))
 def test_witness_terminal(self):
  for n,h in m.WITNESSES.items():
   src=m.exact(p.parent/n,h);d=m.derived(n,src);self.assertEqual(d[:-len(m.FINISH)],src[:-len(m.TERMINALS[n])]);self.assertEqual(m.sha(d),m.DERIVED_PINS[n])
   with self.assertRaises(m.Refuse):m.derived(n,src+b'changed')
 def test_owned_group(self):
  lead=(50,4,50,501,'S','a');child=(51,50,51,501,'S','b');other=(80,4,80,501,'S','c')
  group=m.own.Ownership(50,501);same,escaped=group.confirm([lead,child,other]);self.assertEqual(same,[lead]);self.assertEqual(escaped,[child])
  zombie=(50,4,50,501,'Z','a');orphan=(51,1,51,501,'S','b');self.assertTrue(group.remaining([zombie,orphan,other]));self.assertFalse(group.remaining([zombie,other]))
  with self.assertRaises(m.own.OwnershipError):group.remaining([(50,4,50,501,'S','reused')])
 def test_diagnostic(self):
  for failure,enum in [(m.Refuse('nonzero exit'),'nonzeroExit'),(m.Refuse('signal exit'),'signalExit'),(m.Refuse('sensitive secret path /private/data'),'refused'),(OSError('raw credential'),'osError'),(m.own.OwnershipError('pid string'),'ownership')]:
   with patch.object(m,'run',side_effect=failure):
    with self.assertRaisesRegex(m.CommandRefusal,'^phase=chromeSignature reason='+enum+'$'):m.command('chromeSignature',['private argv'],{},Path('/'))
  with patch.object(m,'run',return_value=b'private stdout') as f:
   with self.assertRaisesRegex(m.Refuse,'^unknown command phase$'):m.command('unknown private',[],{},Path('/'))
   f.assert_not_called()
   self.assertEqual(m.command('nodeVersion',[],{},Path('/')),b'private stdout')
 def test_policy(self):
  self.assertIn('(deny network*)',m.POLICY);self.assertIn('(remote ip "localhost:*")',m.POLICY);self.assertNotIn('192.0.2.1',m.POLICY)
 def test_versions(self):
  self.assertEqual(m.version({'stable':'9.1','revision':1}),'9.1_1');self.assertEqual(m.version({'stable':'4.1','revision':0}),'4.1')
if __name__=='__main__':unittest.main()
