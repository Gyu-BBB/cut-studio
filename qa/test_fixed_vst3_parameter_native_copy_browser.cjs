'use strict';
// Explicit disposable certified build only. Never use a live/editor checkout.
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {spawn,execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3';
const root=fs.realpathSync(path.join(__dirname,'..')),route='assets/fixed-vst3-parameter-gain',frames=24000;
function wav(){
 const body=Buffer.alloc(frames*4);
 for(let i=0;i<frames;i++){body.writeInt16LE(i*19%16001-8000,i*4);body.writeInt16LE(i*47%14001-7000,i*4+2);}
 const h=Buffer.alloc(44);h.write('RIFF');h.writeUInt32LE(body.length+36,4);h.write('WAVEfmt ',8);h.writeUInt32LE(16,16);
 h.writeUInt16LE(1,20);h.writeUInt16LE(2,22);h.writeUInt32LE(48000,24);h.writeUInt32LE(192000,28);h.writeUInt16LE(4,32);
 h.writeUInt16LE(16,34);h.write('data',36);h.writeUInt32LE(body.length,40);return Buffer.concat([h,body]);
}
const decode=file=>execFileSync(ff,['-v','error','-nostdin','-i',file,'-vn','-c:a','pcm_s24le','-f','s24le','-'],{timeout:15000,maxBuffer:600000});
(async()=>{
 assert.ok(root.startsWith('/private/tmp/'));assert.equal(process.env.CUT_STUDIO_QA_DISPOSABLE_VST3_PARAMETER,'1');
 assert.equal(process.env.CUT_STUDIO_FIXED_VST3_PARAMETER_ENABLE,'1');assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  await p.setViewport({width:1480,height:1200});
  const raw=wav(),request=(r,body,name,base=c.info)=>fetch(base+'api/'+r,{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},body:name?body:JSON.stringify(body)});
  const uploaded=await request('assets',raw,'owned-synthetic.wav');assert.equal(uploaded.status,201,await uploaded.clone().text());
  const {asset:source}=await uploaded.json();assert.deepEqual(source.appleEqPcmSource,{bits:16,frames});
  const id='fixed-vst3-native-proof',project={id,name:id,version:1,width:1280,height:720,fps:30,assets:[source],
   tracks:[{id:'a',type:'audio',name:'Audio'}],clips:[{id:'audio',trackId:'a',assetId:source.id,kind:'audio',start:0,sourceIn:0,duration:.5}]};
  const response=await request('save',project);assert.equal(response.status,200);
  const saved=path.join(c.store,'projects',id+'.cutstudio.json'),dir=path.join(c.store,'media');
  const sourceFile=path.join(dir,source.id+'.wav'),before=fs.readFileSync(saved);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===1);
  assert.deepEqual(await (await fetch(c.info+'api/'+route)).json(),{available:true});

  async function create(previous){
   await p.click('#fixed-vst3-parameter-open');
   await p.select(previous?'#fixed-vst3-parameter-previous':'#fixed-vst3-parameter-source',previous||source.id);
   if(previous){assert.equal(await p.$eval('#fixed-vst3-parameter-step',e=>e.disabled),true);}
   else await p.select('#fixed-vst3-parameter-step','2');
   assert.equal(await p.$eval('#fixed-vst3-parameter-step',e=>e.value),'2');
   assert.equal(await p.$eval('#fixed-vst3-parameter-create',e=>e.disabled),true);
   await p.click('#fixed-vst3-parameter-approved');await p.waitForFunction(()=>!document.querySelector('#fixed-vst3-parameter-create').disabled);
   const waiting=p.waitForResponse(r=>r.url()===c.info+'api/'+route&&r.request().method()==='POST');
   await p.click('#fixed-vst3-parameter-create');const r=await waiting,data=await r.json();assert.equal(r.status(),201,JSON.stringify(data));
   await p.waitForFunction(()=>!document.querySelector('#fixed-vst3-parameter-dialog').open);return data.asset;
  }
  async function exportAudio(){
   const prior=await p.$eval('#export-link',e=>e.download);
   await p.click('#export-format-open');await p.click('#export-wav');
   await p.waitForFunction(old=>{const x=document.querySelector('#export-link');return !x.hidden&&x.download!==old;},{timeout:30000},prior);
   return decode(path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download)));
  }
  const originalRender=await exportAudio();assert.equal(originalRender.length,frames*6);
  const result=await create();assert.equal(result.fixedVst3Gain.sourceId,source.id);
  assert.equal(result.fixedVst3Gain.stateHex,'4353473103000000');
  assert.equal(result.fixedVst3Gain.stepIndex,2);assert.equal(result.fixedVst3Gain.schema,'cut-studio.fixed-vst3-parameter-gain-copy.v1');
  assert.equal(result.fixedVst3Gain.frames,frames);
  const resultFile=path.join(dir,result.id+'.wav'),candidate=decode(resultFile);
  assert.equal(candidate.length,frames*6);
  for(let i=0;i<frames*2;i++)assert.equal(candidate.readIntLE(i*3,3),raw.readInt16LE(44+i*2)*192);
  assert.deepEqual(fs.readFileSync(saved),before);assert.deepEqual(fs.readFileSync(sourceFile),raw);
  const card='.asset-card[data-asset-id="'+result.id+'"]';
  await p.$eval(card+' .asset-info',n=>n.click());
  await p.waitForFunction(id=>{const a=document.querySelector('#source-screen audio');return a&&a.readyState>=2&&a.currentSrc.endsWith('/media/'+id);},{},result.id);
  const preview=await p.evaluate(async({a,b})=>{
   const ctx=new AudioContext({sampleRate:48000});
   try{
    const src=await ctx.decodeAudioData(await (await fetch('/media/'+a)).arrayBuffer());
    const copy=await ctx.decodeAudioData(await (await fetch('/media/'+b)).arrayBuffer());
    let max=0;
    for(let ch=0;ch<2;ch++)for(let i=0;i<Math.min(src.length,copy.length);i++)max=Math.max(max,Math.abs(copy.getChannelData(ch)[i]-src.getChannelData(ch)[i]*.75));
    return {sourceFrames:src.length,copyFrames:copy.length,sourceChannels:src.numberOfChannels,copyChannels:copy.numberOfChannels,max};
   }finally{await ctx.close();}
  },{a:source.id,b:result.id});
  assert.deepEqual([preview.sourceFrames,preview.copyFrames,preview.sourceChannels,preview.copyChannels],[24000,24000,2,2],JSON.stringify(preview));
  assert.ok(preview.max<=1/32768,JSON.stringify(preview));
  await p.click('#source-close');
  await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===2);
  const persisted=JSON.parse(fs.readFileSync(saved));
  assert.deepEqual(persisted.assets.find(a=>a.id===result.id).fixedVst3Gain,result.fixedVst3Gain);
  assert.equal(persisted.clips[0].assetId,source.id);
  const repeated=await create(result.id);
  assert.deepEqual(repeated.fixedVst3Gain,result.fixedVst3Gain);
  assert.deepEqual(fs.readFileSync(path.join(dir,repeated.id+'.wav')),fs.readFileSync(resultFile));
  if(process.env.CUT_STUDIO_QA_FIXED_VST3_PARAMETER_MCP==='1'){
   for(const folder of ['projects','media'])fs.chmodSync(path.join(c.store,folder),0o700);
   for(const previous of [null,result.id]){
    const sdk=JSON.parse(execFileSync(py,['-B','-m','qa.test_mcp_fixed_vst3_parameter_copy',c.store,source.id,'2',...(previous?[previous]:[])],
      {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:120000}));
    assert.equal(sdk.stepIndex,2);
    const sdkSidecar=JSON.parse(fs.readFileSync(path.join(dir,sdk.id+'.json')));
    assert.deepEqual(sdkSidecar.fixedVst3Gain,result.fixedVst3Gain);
    assert.deepEqual(fs.readFileSync(path.join(dir,sdk.id+'.wav')),fs.readFileSync(resultFile));
   }
  }
  // Explicit timeline edit by test user; creation itself never replaced the original.
  await p.$eval('.tl-clip[data-clip-id=audio]',n=>n.focus());await p.keyboard.press('Enter');
  await p.click('#delete-clip');await p.$eval(card+' .asset-add',n=>n.click());
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===1);
  await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===1);
  const current=fs.readFileSync(saved),now=JSON.parse(current);assert.equal(now.clips[0].assetId,result.id);
  const exported=await exportAudio();assert.equal(exported.length,frames*6);
  // Native renderer applies its ordinary mix headroom to both source and copy.
  for(let i=0;i<frames*2;i++)assert.ok(Math.abs(exported.readIntLE(i*3,3)-originalRender.readIntLE(i*3,3)*.75)<=2);
  assert.equal((await request('package/export',now)).status,400);
  assert.equal((await request('exchange/export',now)).status,400);
  const inventory=()=>fs.readdirSync(dir).sort(),unchanged=inventory();
  const replay={assetId:source.id,previousAssetId:result.id,stepIndex:2,approve:true};
  for(const req of [{...replay,approve:false},{...replay,stepIndex:1},{...replay,stepIndex:true},{...replay,stepIndex:4},{...replay,assetId:result.id},{...replay,path:'no-selector'}])
   assert.equal((await request(route,req)).status,400);
  const changed=Buffer.from(raw);changed[44]^=1;
  try{
   fs.writeFileSync(sourceFile,changed);assert.equal((await request(route,replay)).status,400);assert.deepEqual(inventory(),unchanged);
  }finally{fs.writeFileSync(sourceFile,raw);}
  // Disposable registration receipt tamper: fixed capability and copy fail closed.
  const receiptFile=path.join(root,'.fixed-vst3-parameter-copy-v1','receipt.json'),receipt=fs.readFileSync(receiptFile);
  try{
   fs.writeFileSync(receiptFile,'{}');
   assert.deepEqual(await (await fetch(c.info+'api/'+route)).json(),{available:false});
   assert.equal((await request(route,replay)).status,400);assert.deepEqual(inventory(),unchanged);
  }finally{fs.writeFileSync(receiptFile,receipt);}
  assert.deepEqual(await (await fetch(c.info+'api/'+route)).json(),{available:true});
  // Actual native endpoint under two separate own test-only process settings.
  // On failure valid PCM candidate bytes are never published.
  for(const failure of ['exit','timeout']){
   const server=spawn(py,[path.join(root,'server.py'),'--port','0'],{cwd:root,env:{...process.env,CUT_STUDIO_DATA:c.store,
    CUT_STUDIO_QA_VST3_PARAMETER_FAILURE:failure,PYTHONDONTWRITEBYTECODE:'1'}});
   try{
    const info=await new Promise((resolve,reject)=>{let text='';const timer=setTimeout(()=>reject(Error('server timeout')),15000);
      server.stdout.on('data',x=>{text+=x;const m=text.match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);resolve(m[0]);}});server.on('error',reject);});
    const r=await request(route,replay,null,info);assert.equal(r.status,400,await r.clone().text());
    assert.match((await r.json()).error,/선택형 VST3 작업기 검증/);
    assert.deepEqual(inventory(),unchanged);assert.deepEqual(fs.readFileSync(sourceFile),raw);assert.deepEqual(fs.readFileSync(saved),current);
   }finally{if(server.exitCode===null&&server.signalCode===null)await new Promise(resolve=>{server.once('close',resolve);server.kill('SIGINT');});}
  }
  assert.deepEqual(c.errors,[]);
  console.log('AUD-10 selectable app-owned VST3 Mac UI copy/replay after save/reopen, exact PCM, native audio preview+output 0.75 gain, failed/timed-out native worker publishes nothing, original and saved project untouched. Preview max deviation='+preview.max);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
