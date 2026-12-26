"""Pure ABI/layout, policy and contract tests; never load AudioToolbox."""
import json
import os
from pathlib import Path
import plistlib
import unittest
from unittest.mock import patch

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
        root=P['RUNTIME'];stage=Path('/private/tmp/fixed');exe=root/'bin/python3.13';lib=root/'lib/libpython3.13.dylib';std=root/'lib/python3.13';q=P['policy'](exe,lib,std,stage,stage/'worker.py')
        self.assertIn('(deny default)',q);self.assertIn('(deny network*)',q);self.assertIn('(allow process-exec (literal "'+str(exe)+'"))',q);self.assertNotIn('(allow file-write',q);self.assertNotIn('(allow process-fork',q);self.assertNotIn('(subpath "/Users/runner")',q);self.assertNotIn('(subpath "/private/tmp")',q)
    def test_independent_pcm_gate(self):
        pcm=P['fixture']();self.assertEqual(len(pcm),192000)
        with self.assertRaises(RuntimeError):P['verify'](pcm,pcm)
    def test_no_local_host(self):
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaises(RuntimeError):P['hosted']()

if __name__=='__main__':unittest.main()
