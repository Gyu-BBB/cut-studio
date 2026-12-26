"""Pure data boundary for the exact native draft. No project or host."""
import json
from pathlib import Path
import subprocess
import unittest
import visual_presets

ROOT=Path(__file__).resolve().parents[1]

class NativeOpacityDraft(unittest.TestCase):
    def test_generated_native_format(self):
        # The reviewed JS draft codec runs with a fixed synthetic reference
        # adapter; actual structural parser coverage is tested in the Node suite.
        code="""const d=require('./static/premiere-opacity-draft.js'),c=require('node:crypto');const h=async b=>c.createHash('sha256').update(b).digest('hex');(async()=>{const p=await d.inspect(new TextEncoder().encode('fixed synthetic reference'),()=>({matchName:'AE.ADBE Opacity',parameterName:'Opacity',recordedUnits:'%',recordedScalar:'0.6500',mappingVerified:false,rawUnitsUnverified:true}),h);const r=await d.draft(p,'37',true,h);process.stdout.write(d.serialize(r.preset));})().catch(()=>process.exit(1));"""
        result=subprocess.run(['node','-e',code],cwd=ROOT,capture_output=True,timeout=5,check=True)
        self.assertFalse(result.stderr)
        self.assertLess(len(result.stdout),2048)
        native=json.loads(result.stdout)
        def normalize_effects(rows):
            self.assertEqual(rows,[])
            return []
        checked=visual_presets.validate_preset(native,normalize_effects)
        self.assertEqual(checked['settings'],native['settings'])
        self.assertEqual(checked['settings']['opacity'],.37)
        self.assertIsNone(checked['lut'])
        self.assertEqual(checked['settings']['effects'],[])
        self.assertEqual(checked['settings']['motionKeys'],[])
        self.assertEqual(checked['settings']['transformKeys'],{})
        patch=visual_presets.apply_preset(native,Path('/not-opened-synthetic'),normalize_effects)
        self.assertEqual(patch,{**native['settings'],'lutId':None,'lutName':None})
        self.assertEqual(patch['x'],.5)
        self.assertEqual(patch['scale'],1)
        self.assertEqual(patch['cropLeft'],0)

if __name__=='__main__':unittest.main()
