"""Pure ABI/layout, policy and contract tests; never load AudioToolbox."""
import json
import os
from pathlib import Path
import plistlib
import unittest
from unittest.mock import Mock,patch

HERE=Path(__file__).resolve().parent

def source(n):
    ns={'__name__':'_pure','__file__':str(HERE/n)};exec(compile((HERE/n).read_bytes(),n,'exec'),ns);return ns
W=source('aud10_ctypes_worker.py');P=source('aud10_ctypes_proof.py')

class FixedProof(unittest.TestCase):
    def test_abi(self):
        W['abi']();Desc=W['Desc'];t=W['TRIPLE'];self.assertTrue(W['identity'](Desc(*t,2,0)));self.assertFalse(W['identity'](Desc(*t,6,0)));self.assertFalse(W['identity'](Desc(0,*t[1:],2,0)))
    def test_invalid_before_native(self):
        for args in (['render','1','121'],['other','1','120'],['scan','0','120'],['scan','01','120'],['scan','1','120','evil']):
            with self.assertRaises(ValueError): W['arguments'](args)
    def test_manifest_bound(self):
        row={'type':'aufx','subtype':'hpas','manufacturer':'appl','name':'Apple: AUHipass','version':100};d={'CFBundleIdentifier':'com.apple.audio.units.Components','AudioComponents':[row]};self.assertEqual(P['manifest'](plistlib.dumps(d)),100)
        for bad in ({**d,'AudioComponents':[row,row]}, {**d,'CFBundleIdentifier':'fake'}):
            with self.assertRaises(RuntimeError):P['manifest'](plistlib.dumps(bad))
    def test_policy_only(self):
        root=P['FRAMEWORK'];stage=Path('/private/tmp/fixed');exe=P['REAL_PYTHON'];lib=P['FRAMEWORK_LIBRARY'];std=P['FRAMEWORK_STDLIB'];q=P['policy'](exe,lib,std,stage,stage/'worker.py')
        self.assertIn('(deny default)',q);self.assertIn('(deny network*)',q);self.assertIn('(allow process-exec (literal "'+str(exe)+'"))',q);self.assertNotIn('(allow file-write',q);self.assertNotIn('(allow process-fork',q);self.assertNotIn('(subpath "/Users/runner")',q);self.assertNotIn('(subpath "/private/tmp")',q);self.assertNotIn('(subpath "/Library")',q);self.assertNotIn('(subpath "/Library/Frameworks")',q);self.assertNotIn('(subpath '+json.dumps(str(root))+')',q)
    def test_independent_pcm_gate(self):
        pcm=P['fixture']();self.assertEqual(len(pcm),192000)
        with self.assertRaises(RuntimeError):P['verify'](pcm,pcm)
    def test_no_local_host(self):
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaises(RuntimeError):P['hosted']()

    def test_retained_leader_cleanup_order(self):
        own=P['own'];child=Mock(pid=421);child.wait.return_value=0
        leader=(421,17,421,501,'Z','Sat Dec 26 15:00:00 2026')
        with patch.object(own.os,'getuid',return_value=501),patch.object(own.os,'getpid',return_value=17),patch.object(own.os,'getpgid',return_value=421),patch.object(own.os,'getsid',return_value=421),patch.object(own,'rows',side_effect=[[leader],[leader],[leader],[leader],[]]),patch.object(own,'peek',return_value=0),patch.object(own.os,'killpg') as kill:
            owner=own.Owned(child);owner.confirm();owner.normal();self.assertTrue(owner.cleanup());kill.assert_not_called();child.wait.assert_called_once_with(timeout=2);child.poll.assert_not_called()
    def test_descendant_refusal_and_identity(self):
        own=P['own'];child=Mock(pid=421);owner=own.Owned(child);owner.uid=501
        leader=(421,17,421,501,'S','start');desc=(422,421,421,501,'S','later')
        owner.confirmed=True;owner.known={own.identity(leader)}
        with patch.object(own,'rows',return_value=[leader,desc]):
            with self.assertRaises(own.Unverified):owner.normal()
        with patch.object(own,'rows',return_value=[(421,17,421,501,'S','reused')]):
            with self.assertRaises(own.Unverified):owner.normal()
        child.wait.assert_not_called();child.poll.assert_not_called()
    def test_unconfirmed_no_group_signal(self):
        own=P['own'];child=Mock(pid=421)
        with patch.object(own,'peek',return_value=None),patch.object(own.os,'kill') as direct,patch.object(own.os,'killpg') as group:
            self.assertFalse(own.Owned(child).cleanup());direct.assert_called_once_with(421,own.signal.SIGKILL);group.assert_not_called();child.wait.assert_called_once_with(timeout=3)

    def test_runtime_layout_closed_diagnostic(self):
        root=P['RUNTIME'];framework=P['FRAMEWORK']
        with patch.object(Path,'resolve',side_effect=[root.parents[2],framework,root]):
            self.assertEqual(P['runtime_path_status']('secret-cache','secret-prefix'),{'toolCache':'exact','pythonPrefix':'exact','runtimeCanonical':'exact'})
        with patch.object(Path,'resolve',return_value=Path('/secret/unknown')):
            self.assertEqual(P['path_status']('secret',root),'other')
        with patch.object(Path,'resolve',return_value=root/'Frameworks'):
            self.assertEqual(P['path_status']('secret',root),'withinCacheVersionOther')
        with patch.object(Path,'resolve',side_effect=OSError('secret-exception')):
            self.assertEqual(P['path_status']('secret',root),'unresolved')

if __name__=='__main__':unittest.main()
