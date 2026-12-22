'use strict';
// Explicit opt-in reference run. Each browser child owns an isolated store;
// run small fixtures serially and fail closed on timeout/schema/limits.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {spawnSync}=require('node:child_process');
const app=process.env.CUT_STUDIO_KDENLIVE_BUNDLE;
assert.ok(app&&path.isAbsolute(app)&&fs.statSync(path.join(app,'Contents','MacOS','melt')).isFile(),
  'Set CUT_STUDIO_KDENLIVE_BUNDLE to an existing authorized Kdenlive installation.');
const cases=[
 ['orderedStack','test_kdenlive_effect_stack_browser.cjs',['--roundtrip-export'],true,
  {ownNativeRGB:4,ownMltRGB:4,crossRGB:16}],
 ['mirror','test_mirror_effects_browser.cjs',[],false,
  {horizontalLuma:3,verticalLuma:3,bothLuma:3,nativeAlpha:1}],
 ['threshold','test_binary_threshold_browser.cjs',['--import-stock','--roundtrip-export'],true,
  {luma128RGB:4,luma132RGB:4,alpha128NormalRGB:8,alpha128InvertRGB:8,nativeAlphaPreserve:0}],
 ['greyscale','test_kdenlive_greyscale_browser.cjs',[],true,{crossRGB:2}],
 ['volume','test_kdenlive_volume_stack_browser.cjs',['--roundtrip-export'],true,
  Object.fromEntries([0,-6,3].flatMap(db=>['cross','native','mlt'].map(src=>[db+'dB'+src+'PCM24',3])))],
];
const env={...process.env,CUT_STUDIO_QA_LOOPBACK_ONLY:'1',CUT_STUDIO_STOCK_SERIAL:'1'};
const cwd=path.dirname(__dirname);
const parser=spawnSync(process.env.PYTHON||'python3',['-B','-m','unittest','qa.test_kdenlive_effect_stack'],
 {cwd,env,encoding:'utf8',stdio:'inherit',timeout:15000});
assert.equal(parser.status,0,parser.error||parser.signal||'parser/refusal tests failed');
const out=[];
for(const [name,entry,args,roundtrip,limits] of cases){
 const run=spawnSync(process.execPath,[path.join(__dirname,entry),...args],{
  cwd,env,encoding:'utf8',timeout:120000,maxBuffer:2*1024*1024,
 });
 process.stdout.write(run.stdout??'');process.stderr.write(run.stderr??'');
 assert.equal(run.status,0,run.error||run.signal||name+' reference case failed');
 const rows=(run.stdout??'').split(/\r?\n/).filter(s=>s.startsWith('CUT_STOCK_REPORT '));
 assert.equal(rows.length,1,name+' must report one verified case');
 const report=JSON.parse(rows[0].slice('CUT_STOCK_REPORT '.length));
 assert.equal(report.case,name);
 if(roundtrip){
  assert.equal(report.roundtrip,true);
  assert.equal(report.atomicUnsupported,true);
 }
 if(name==='orderedStack')assert.equal(report.cancelConfirmed,true);
 if(name==='volume')assert.equal(report.samplesPerChannel,19200);
 assert.deepEqual(Object.keys(report.metrics).sort(),Object.keys(limits).sort());
 const measured=Object.fromEntries(Object.entries(limits).map(([metric,max])=>{
  const value=report.metrics[metric];
  assert.ok(Number.isInteger(value)&&value>=0&&value<=max,`${name}:${metric} = ${value}; expected 0..${max}`);
  return [metric,{measured:value,maxAllowed:max}];
 }));
 out.push({case:name,roundtrip,atomicUnsupported:report.atomicUnsupported??false,measured});
}
console.log('CUT_STOCK_ACCEPTANCE '+JSON.stringify({schema:1,cases:out}));
