'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),
 {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch();
 try{
  await c.page.goto(c.info,{waitUntil:'networkidle0'});
  const post=async params=>c.page.evaluate(async args=>{
   const r=await fetch('/api/audio/apple-au-self-check',{method:'POST',
    headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(args)});
   return {status:r.status,body:await r.json()};
  },params);
  const saved=await c.page.evaluate(async()=>{
   const r=await fetch('/api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
     body:JSON.stringify({id:'probe-control',name:'control',version:1,width:1280,height:720,fps:30,assets:[],tracks:[{id:'a',type:'audio'}],clips:[]})});
   return r.status;
  });
  assert.equal(saved,200);
  const inventory=()=>['media','projects','exports'].flatMap(d=>fs.readdirSync(path.join(c.store,d),{recursive:true})
    .sort().map(name=>{const file=path.join(c.store,d,name);return [d+'/'+name,fs.statSync(file).isFile()?fs.readFileSync(file):null];}));
  const previous=inventory();
  for(const [effect,subtype,db] of [['eq','nbeq',-6],['highpass','hpas',-31],['dynamics','dcmp',-14.2]]){
   const {status,body}=await post({effect,approve:true});
   assert.equal(status,200,JSON.stringify(body));assert.equal(body.status,'signal-verified',JSON.stringify(body));
   assert.equal(body.component.subtype,subtype);
   assert.equal(body.frames,24000);assert.equal(body.liveComponentVersion,null);
   assert.equal(typeof body.systemManifestVersion,'number');assert.equal(body.thirdPartyHosting,false);
   assert.ok(body.measuredGainDb.every(x=>Math.abs(x-db)<.5));
   assert.deepEqual(inventory(),previous);
  }
  for(const request of [{effect:'eq'},{effect:'eq',approve:false},{effect:'au-any',approve:true},
    {effect:'eq',approve:true,worker:'/tmp/worker'},{effect:{subtype:'nbeq'},approve:true}]){
   assert.equal((await post(request)).status,400);
  }
  // A genuine healthy worker cannot be selected if its receipt is missing.
  // Test only in the disposable checkout; no worker replacement or execution.
  const tempRoot=fs.realpathSync(require('node:os').tmpdir()),root=fs.realpathSync(path.join(__dirname,'..'));
  assert.equal(process.env.CUT_STUDIO_QA_DISPOSABLE_AU,'1');
  assert.ok(root.startsWith('/private/tmp/')||root.startsWith(tempRoot+'/'));
  const receipt=path.join(root,'.apple-dynamics-local-v1','receipt.json');
  fs.renameSync(receipt,receipt+'.qa-hidden');
  try{
   const {body}=await post({effect:'dynamics',approve:true});
   assert.equal(body.status,'worker-unavailable');
   assert.deepEqual(inventory(),previous);
   assert.equal((await post({effect:'eq',approve:true})).body.status,'signal-verified');
  }finally{fs.renameSync(receipt+'.qa-hidden',receipt);}
  assert.equal((await post({effect:'dynamics',approve:true})).body.status,'signal-verified');
  assert.deepEqual(inventory(),previous);assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome: 3 real receipt-checked Apple worker diagnostics, no project/media writes, unsupported request rejection, unavailable worker isolation and recovery.');
 }finally{await c.cleanup();}
})().catch(error=>{console.error(error);process.exitCode=1;});
