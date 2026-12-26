"""Pure exact native preset validator/application boundary, no host or project."""
import json
from pathlib import Path
import subprocess
import unittest
import visual_presets
import transform_keys

ROOT=Path(__file__).resolve().parents[1]

class NativeOpacityKeysDraft(unittest.TestCase):
    def test_exact_generated_native_keyframe_format(self):
        # Fixed synthetic parser adapter; actual reference tree and lexical
        # parser refusal are separately tested by Node. No Adobe host I/O.
        code="""const d=require('./static/premiere-opacity-keys-draft.js'),c=require('node:crypto');const h=async b=>c.createHash('sha256').update(b).digest('hex');(async()=>{const p=await d.inspect(new TextEncoder().encode('fixed synthetic key reference'),()=>({presetName:'Synthetic',matchName:'AE.ADBE Opacity',parameterName:'Opacity',recordedScalar:'0.55',recordedUnits:'%',recordedTimingCode:'2',recordedAnchorIn:'0',recordedAnchorOut:'100',recordedKeys:[['0','0.1','5','0','0','1','0','1'],['50','0.2','5','0','0','1','0','1'],['100','0.3','5','0','0','1','0','1']],rawUnitsUnverified:true,sourceInterpolationVerified:false,mappingVerified:false}),h);const rows=[{positionBasisPoints:'0',opacityPercent:'20'},{positionBasisPoints:'3750',opacityPercent:'90'},{positionBasisPoints:'10000',opacityPercent:'10'}];const r=await d.draft(p,rows,'linear',true,h);process.stdout.write(d.serialize(r.preset));})().catch(()=>process.exit(1));"""
        result=subprocess.run(['node','-e',code],cwd=ROOT,capture_output=True,timeout=5,check=True)
        self.assertFalse(result.stderr);self.assertLess(len(result.stdout),4096)
        preset=json.loads(result.stdout)
        def normalize_effects(rows):
            self.assertEqual(rows,[])
            return []
        checked=visual_presets.validate_preset(preset,normalize_effects)
        self.assertEqual(checked['settings'],preset['settings'])
        expected=[{'t':0,'v':.2,'ease':'linear'},{'t':.375,'v':.9,'ease':'linear'},{'t':1,'v':.1,'ease':'linear'}]
        self.assertEqual(checked['settings']['transformKeys'],{'opacity':expected})
        self.assertEqual(transform_keys.normalize_transform_keys(checked['settings']['transformKeys']),{'opacity':expected})
        self.assertEqual(checked['settings']['opacity'],.2)
        patch=visual_presets.apply_preset(preset,Path('/not-opened-synthetic'),normalize_effects)
        self.assertEqual(patch,{**preset['settings'],'lutId':None,'lutName':None})
        self.assertEqual(patch['motionKeys'],[]);self.assertEqual(patch['effects'],[])
        self.assertEqual(patch['transformKeys']['opacity'],expected)

if __name__=='__main__':unittest.main()
