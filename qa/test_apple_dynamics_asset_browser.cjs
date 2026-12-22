'use strict';
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path'),
      {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch(),p=c.page;
 try{
  await p.setViewport({width:1480,height:1200});
  const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
  const run=args=>execFileSync(ff,['-v','error','-nostdin','-xerror',...args],{timeout:12000,maxBuffer:1000000});
  const file=path.join(c.store,'quiet-and-loud.wav');
  run(['-f','lavfi','-i','aevalsrc=if(between(t\\,0.25\\,0.75)\\,0.65\\,0.02)*sin(2*PI*1000*t)|if(between(t\\,0.25\\,0.75)\\,0.325\\,0.01)*sin(2*PI*1000*t):s=48000:d=1','-c:a','pcm_s24le','-threads','1',file]);
  const bytes=fs.readFileSync(file),route='assets/apple-dynamics',id='native-apple-dynamics';
  const req=(r,body,name)=>fetch(c.info+'api/'+r,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},body:name?body:JSON.stringify(body)});
  assert.deepEqual(await (await fetch(c.info+'api/'+route)).json(),{available:true});
  const imported=await req('assets',bytes,path.basename(file));assert.equal(imported.status,201,await imported.clone().text());
  const {asset:source}=await imported.json();
  const save=await req('save',{id,name:id,version:1,width:1280,height:720,fps:30,assets:[source],
   tracks:[{id:'a',type:'audio'}],clips:[{id:'a1',kind:'audio',trackId:'a',assetId:source.id,start:0,sourceIn:0,duration:1}]});
  assert.equal(save.status,200,await save.clone().text());
  const dir=path.join(c.store,'media'),saved=path.join(c.store,'projects',id+'.cutstudio.json');
  const registered=path.join(dir,source.id+'.wav'), before=fs.readFileSync(saved);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===1);
  async function create(earlier){
   await p.click('#apple-dynamics-open');
   await p.select(earlier?'#apple-dynamics-previous':'#apple-dynamics-source',earlier||source.id);
   assert.equal(await p.$eval('#apple-dynamics-cutoff',e=>e.value),'-25');
   assert.equal(await p.$eval('#apple-dynamics-create',e=>e.disabled),true);
   await p.click('#apple-dynamics-approved');
   await p.waitForFunction(()=>!document.querySelector('#apple-dynamics-create').disabled,{timeout:5000});
   const promise=p.waitForResponse(r=>r.url()===c.info+'api/'+route&&r.request().method()==='POST');
   await p.click('#apple-dynamics-create');
   const r=await promise,body=await r.json();
   assert.equal(r.status(),201,JSON.stringify(body));
   await p.waitForFunction(()=>!document.querySelector('#apple-dynamics-dialog').open);
   return body.asset;
  }
  const result=await create();
  assert.deepEqual(fs.readFileSync(saved),before);
  assert.equal(result.appleDynamics.unit,'aufx/dcmp/appl');
  assert.equal(result.appleDynamics.thresholdDb,-25);
  assert.equal(result.appleDynamics.latencyCompensationSamples,256);
  assert.equal(result.appleDynamics.frames,48000);
  assert.equal(result.appleDynamics.sourceId,source.id);
  const f=path.join(dir,result.id+'.wav'),decode=f=>run(['-i',f,'-f','f32le','-']);
  const input=decode(registered),out=decode(f);
  const independently=execFileSync(path.resolve(__dirname,'../.apple-dynamics-local-v1/worker'),['--frames','48000','--threshold-db','-25','--render'],{input,maxBuffer:1000000,timeout:15000});
  assert.equal(out.length,48000*8);
  for(let i=0;i<out.length;i+=4) assert.ok(Math.abs(out.readFloatLE(i)-independently.readFloatLE(i))<=.500001/(1<<23));
  function ratio(a,b,ch){
   let x=0,y=0;
   for(let i=a;i<b;i++){x+=input.readFloatLE(i*8+ch*4)**2;y+=out.readFloatLE(i*8+ch*4)**2;}
   return 10*Math.log10(y/x);
  }
  for(const ch of [0,1]){
   assert.ok(Math.abs(ratio(1000,10000,ch))<.05);
   const loud=ratio(24000,34000,ch);assert.ok(loud < -13 && loud > -16,loud);
  }
  await p.click('#project-save');
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===2);
  const replay={assetId:source.id,previousAssetId:result.id,approve:true},anchored=fs.readFileSync(saved);
  assert.equal(JSON.parse(anchored).clips[0].assetId,source.id);
  for(const patch of [{approve:false},{thresholdDb:-24},{assetId:result.id},{helper:'worker'}]){
   const r=await req(route,{...replay,...patch});assert.equal(r.status,400,await r.clone().text());
  }
  const inventory=fs.readdirSync(dir).sort(),modified=Buffer.from(bytes),data=modified.indexOf(Buffer.from('data'))+8;
  modified[data]^=1;
  try{
   fs.writeFileSync(registered,modified);
   const changed=await req(route,replay);assert.equal(changed.status,400);
   assert.match((await changed.json()).error,/원본 WAV의 샘플이 이전 사본/);
   assert.deepEqual(fs.readdirSync(dir).sort(),inventory);
  }finally{fs.writeFileSync(registered,bytes);}
  const repeated=await create(result.id);
  assert.deepEqual(repeated.appleDynamics,result.appleDynamics);
  assert.deepEqual(fs.readFileSync(path.join(dir,repeated.id+'.wav')),fs.readFileSync(f));
  assert.deepEqual(fs.readFileSync(saved),anchored);
  assert.deepEqual(fs.readFileSync(registered),bytes);
  assert.deepEqual(c.errors,[]);
  console.log('Actual Mac Chromium Apple dynamics: phase-aligned PCM24, measured quiet/loud response, bounded recipe, exact saved-state replay, changed PCM rejection and recovery.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
