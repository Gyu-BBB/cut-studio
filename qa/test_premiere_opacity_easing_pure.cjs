'use strict';
const assert=require('node:assert/strict'),crypto=require('node:crypto'),fs=require('node:fs'),path=require('node:path');
global.window={};require('../static/transform-keys.js');
const transform=window.CutStudioTransformKeys,d=require('../static/premiere-opacity-keys-draft.js'),codec=require('../static/native-preset-codec.js');
const hash=async b=>crypto.createHash('sha256').update(b).digest('hex');
const reference={presetName:'Synthetic',matchName:'AE.ADBE Opacity',parameterName:'Opacity',recordedScalar:'0.55',recordedUnits:'%',recordedTimingCode:'2',recordedAnchorIn:'0',recordedAnchorOut:'100',recordedKeys:[['0','0.1','5','0','0','1','0','1'],['50','0.2','5','0','0','1','0','1'],['100','0.3','5','0','0','1','0','1']],rawUnitsUnverified:true,sourceInterpolationVerified:false,mappingVerified:false};
const rows=[{positionBasisPoints:'0',opacityPercent:'20'},{positionBasisPoints:'5000',opacityPercent:'100'},{positionBasisPoints:'10000',opacityPercent:'40'}];
(async()=>{
 const input=JSON.stringify(reference),rowInput=JSON.stringify(rows);
 const raw=new TextEncoder().encode('synthetic reference only'),p=await d.inspect(raw,()=>reference,hash);
 const expected={linear:[.4,.85],easeIn:[.25,.9625],easeOut:[.55,.7375],smooth:[.325,.90625],hold:[.2,1]};
 for(const [mode,[a,b]] of Object.entries(expected)){
  const r=await d.draft(p,rows,mode,true,hash),keys=r.preset.settings.transformKeys;
  assert.deepEqual(keys.opacity,[{t:0,v:.2,ease:mode},{t:.5,v:1,ease:mode},{t:1,v:.4,ease:mode}]);
  assert.deepEqual(transform.normalize(keys),keys);
  for(const [t,v] of [[0,.2],[.125,a],[.5,1],[.625,b],[1,.4]])assert.ok(Math.abs(transform.sample(keys,t).opacity-v)<1e-9,mode+' '+t);
  assert.equal(r.receipt.nativeInterpolation,mode);
  assert.equal(r.receipt.nativePresetSha256,await hash(Buffer.from(codec.serialize(r.preset))));
  assert.equal(r.receipt.sourceSha256,await hash(raw));
  for(const k of ['automaticTimingConversion','automaticInterpolationConversion','sourceRewritten','projectMutated','nativeToPremiereMappingVerified','hostCompatibilityVerified'])assert.equal(r.receipt[k],false);
 }
 for(const mode of ['',null,'bezier','constructor','__proto__','Adobe linear'])await assert.rejects(()=>d.draft(p,rows,mode,true,hash));
 await assert.rejects(()=>d.draft(p,rows,'hold',false,hash));await assert.rejects(()=>d.draft({...p},rows,'smooth',true,hash));
 assert.equal(JSON.stringify(reference),input);assert.equal(JSON.stringify(rows),rowInput);
 const s=fs.readFileSync(path.resolve(__dirname,'../static/premiere-opacity-keys-draft.js'),'utf8');
 for(const x of ["ease.append(blank,...options);ease.value=''","ease.addEventListener('change',changed)","generation++;completed=null","ease.value!==interpolation","tr().ease+': '+tr()[interpolation]","for(const opt of options)opt.textContent=w[opt.value]","선택한 네이티브 보간","selected native interpolation","not an opacity-only patch"])assert.ok(s.includes(x),x);
 console.log('CUT_PRESET_EASING_PURE_PASS');
})().catch(()=>{process.exitCode=1;});
