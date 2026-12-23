"""Fixed optional VST3 source and policy guards; no plug-in run in units."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import fixed_vst3_local as native
import project_package


class FixedVst3QA(unittest.TestCase):
    def test_opt_in_guard_precedes_worker_read_or_run(self):
        with patch.dict(os.environ,{native.ENABLE:'0'}), \
             patch.object(native,'_checked_artifacts',side_effect=AssertionError('do not read worker')), \
             patch.object(native.subprocess,'run',side_effect=AssertionError('do not launch')):
            self.assertFalse(native.available())
            with self.assertRaises(ValueError):native._worker(b'',Path('/unused'))

    def test_only_owned_source_and_indivisible_state(self):
        source={'id':'synthetic','type':'audio','filename':'synthetic.wav','appleEqPcmSource':{'bits':16,'frames':24000}}
        self.assertTrue(native._eligible(source))
        for patch_ in ({'type':'video'},{'appleEqPcmSource':{'bits':24,'frames':24000}},
                       {'appleEqPcmSource':{'bits':16,'frames':24001}},{'fixedVst3Gain':{'prior':True}}):
            self.assertFalse(native._eligible(source|patch_))
        receipt=native.recipe(source,'a'*64,'b'*64)
        self.assertEqual(receipt['stateHex'],'4353473102000000')
        self.assertEqual(receipt['hostSha256'],native.PINS['HostProof'])
        self.assertEqual(receipt['pluginSha256'],native.PINS['GainProof.vst3/Contents/MacOS/GainProof'])
        with self.assertRaisesRegex(ValueError,'VST3'):
            project_package.dependencies({'assets':[{'fixedVst3Gain':receipt}],'clips':[]},'unused',[],[])
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,'VST3'):
                project_package.export(Path(d)/'bad.zip',{'assets':[{'fixedVst3Gain':receipt}]},lambda _:self.fail('read'),{'.wav'})
