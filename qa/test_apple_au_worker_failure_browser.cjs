'use strict';
// Isolated validation of real AU output followed by controlled process failure.
// Must only be run in an explicitly disposable checkout under the system temp.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),assert=require('node:assert/strict'),
 crypto=require('node:crypto'),{execFileSync,spawnSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',root=fs.realpathSync(path.join(__dirname,'..'));
const install=path.join(root,'.apple-highpass-local-v1'),source=path.join(root,'native/apple_offline_highpass_worker.swift');
const installed=path.join(install,'worker'),receipt=path.join(install,'receipt.json');
const env={PATH:'/usr/bin:/bin',LC_ALL:'C'};
const sha=body=>crypto.createHash('sha256').update(body).digest('hex');
(async()=>{
 const tempRoot=fs.realpathSync(os.tmpdir());
 assert.equal(process.env.CUT_STUDIO_QA_DISPOSABLE_AU,'1');
 assert.ok(root.startsWith('/private/tmp/')||root.startsWith(tempRoot+'/'),'never replace a helper in a live/source checkout');
 assert.equal(fs.lstatSync(install).isSymbolicLink(),false);
 const goodWorker=fs.readFileSync(installed),goodReceipt=fs.readFileSync(receipt);
 const clean=JSON.parse(goodReceipt);
 assert.equal(clean.sourceSha256,sha(fs.readFileSync(source)));assert.equal(clean.workerSha256,sha(goodWorker));
 const work=fs.mkdtempSync(path.join(os.tmpdir(),'cut-au-failure-stage-'));
 let c;
 try{
  // This additional source exists only in private test staging. The authored
  // app runtime has no failure switches, alternate paths, or loader changes.
  const swift=fs.readFileSync(source,'utf8'),token='exit(reject ? 70 : 0) // test-only nonzero exit after producing the candidate';
  assert.equal(swift.split(token).length,2);
  const patched=path.join(work,'control.swift'),worker=path.join(work,'worker');
  fs.writeFileSync(patched,swift.replace('let (pcm, reject) =','let (pcm, _) =').replace(token,`
    if CommandLine.arguments.contains("120") {
        _ = sleep(30) // Watchdog sees an active real worker after valid PCM.
    }
    exit(70) // Deliberately fail after output for both cases, in this QA copy only.
`));
  execFileSync('/usr/bin/nice',['-n','18','/usr/bin/swiftc','-module-cache-path',path.join(work,'swift-cache'),
    '-O',patched,'-o',worker],{env,cwd:work,timeout:120000});
  const failedWorker=fs.readFileSync(worker);
  assert.notEqual(sha(failedWorker),clean.workerSha256);
  const register=body=>{
   assert.ok(root.startsWith('/private/tmp/')||root.startsWith(tempRoot+'/'));
   fs.writeFileSync(installed,body);
   fs.writeFileSync(receipt,JSON.stringify({...clean,workerSize:body.length,workerSha256:sha(body)}));
  };
  register(failedWorker);
  c=await launch();const p=c.page;
  const file=path.join(c.store,'short-fixed-au.wav'),frames=9600;
  execFileSync(ff,['-v','error','-nostdin','-f','lavfi','-i',
    'aevalsrc=0.08*sin(2*PI*20*t)+0.12*sin(2*PI*1000*t)|0.16*sin(2*PI*40*t):s=48000:d=0.2',
    '-c:a','pcm_s24le','-threads','1',file]);
  const input=fs.readFileSync(file),pcm=execFileSync(ff,['-v','error','-i',file,'-f','f32le','-']);
  const direct=(program,cutoff,shortBound=10000)=>spawnSync(program,['--frames',String(frames),'--cutoff-hz',String(cutoff),'--render'],
    {input:pcm,cwd:work,env,timeout:shortBound,maxBuffer:200000});
  const rejected=direct(worker,80);
  assert.equal(rejected.status,70);assert.equal(rejected.stdout.length,frames*8);assert.equal(rejected.stderr.length,0);
  // Avoid changing app-owned artifact while any request can use it.
  register(goodWorker);
  const normal=direct(installed,80);
  assert.equal(normal.status,0);assert.deepEqual(rejected.stdout,normal.stdout);
  register(failedWorker);
  const send=(route,data,name)=>fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
   body:name?data:JSON.stringify(data)});
  const imported=await send('assets',input,path.basename(file));assert.equal(imported.status,201,await imported.clone().text());
  const {asset}=await imported.json(),id='au-failure-recovery';
  const project={id,name:id,version:1,width:1280,height:720,fps:25,assets:[asset],tracks:[{id:'a',type:'audio'}],
   clips:[{id:'clip',trackId:'a',assetId:asset.id,kind:'audio',start:0,sourceIn:0,duration:.20}]};
  const saved=await send('save',project);assert.equal(saved.status,200);
  const savedPath=path.join(c.store,'projects',id+'.cutstudio.json'),before=fs.readFileSync(savedPath),media=path.join(c.store,'media');
  const list=()=>fs.readdirSync(media).sort(),baseline=list();
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===1);
  await p.click('#apple-highpass-open');await p.select('#apple-highpass-source',asset.id);
  const runUI=async(cutoff,status)=>{
   await p.select('#apple-highpass-cutoff',String(cutoff));
   if(await p.$eval('#apple-highpass-approved',x=>!x.checked))await p.click('#apple-highpass-approved');
   await p.waitForFunction(()=>!document.querySelector('#apple-highpass-create').disabled);
   const response=p.waitForResponse(r=>r.request().method()==='POST'&&r.url()===c.info+'api/assets/apple-highpass',
    {timeout:25000});
   const started=performance.now();
   await p.click('#apple-highpass-create');
   const r=await response,body=await r.json();assert.equal(r.status(),status,JSON.stringify(body));
   return {body,elapsed:performance.now()-started};
  };
  for(const cutoff of [80,120]){
   const failed=await runUI(cutoff,400);
   assert.match(failed.body.error,/하이패스 처리를 완료하지 못했어요/);
   assert.ok(cutoff!==120||(failed.elapsed>=14000&&failed.elapsed<23000),failed.elapsed);
   assert.deepEqual(list(),baseline);assert.deepEqual(fs.readFileSync(savedPath),before);
   assert.equal(await p.$$eval('.asset-card',nodes=>nodes.length),1);
   assert.equal(await p.$eval('#apple-highpass-dialog',n=>n.open),true);
  }
  register(goodWorker);
  const success=(await runUI(80,201)).body.asset;
  assert.equal(success.appleHighpass.frames,frames);
  await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===2&&!document.querySelector('#apple-highpass-dialog').open);
  const derived=path.join(media,success.id+'.wav'),roundtrip=execFileSync(ff,['-v','error','-i',derived,'-f','f32le','-']);
  const pcm24=Buffer.alloc(frames*6);
  for(let i=0;i<normal.stdout.length/4;i++){
   const expected=normal.stdout.readFloatLE(i*4)*(1<<23);
   assert.ok(Math.abs(roundtrip.readFloatLE(i*4)*(1<<23)-expected)<=.500001);
   const lower=Math.floor(expected);
   const rounded=expected-lower===.5?lower+(Math.abs(lower)%2):Math.round(expected);
   pcm24.writeIntLE(rounded,i*3,3);
  }
  const repeat=await send('assets/apple-highpass',{assetId:asset.id,cutoffHz:80,approve:true});
  assert.equal(repeat.status,201);
  const next=path.join(media,(await repeat.json()).asset.id+'.wav');
  assert.deepEqual(fs.readFileSync(next),fs.readFileSync(derived));
  assert.deepEqual(execFileSync(ff,['-v','error','-i',derived,'-f','s24le','-']),pcm24);
  assert.deepEqual(fs.readFileSync(path.join(media,asset.id+'.wav')),input);
  assert.deepEqual(fs.readFileSync(savedPath),before);assert.deepEqual(c.errors,[]);
  console.log('Actual Mac AUHiPass produced correct PCM then deliberately exited nonzero or stalled; browser published nothing, watchdog recovered, subsequent WAV matches independent fixed worker and repeat byte-for-byte.');
 }finally{
  fs.writeFileSync(installed,goodWorker);fs.writeFileSync(receipt,goodReceipt);
  if(c)await c.cleanup();fs.rmSync(work,{recursive:true,force:true});
 }
})().catch(e=>{console.error(e);process.exitCode=1;});
