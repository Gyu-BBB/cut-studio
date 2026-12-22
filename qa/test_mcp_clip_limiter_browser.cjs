'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const run=args=>execFileSync(ff,['-v','error','-nostdin',...args],{timeout:13000});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const source=path.join(c.store,'private-loudness-step.wav');
  run(['-f','lavfi','-i','aevalsrc=if(lt(t\\,0.5)\\,0.02\\,0.5)*sin(2*PI*1000*t)|if(lt(t\\,0.5)\\,0.015\\,0.4)*sin(2*PI*1000*t):s=48000:d=1.50',
    '-c:a','pcm_s24le','-threads','1',source]);
  const sourceBefore=fs.readFileSync(source);
  async function post(endpoint,body,file){
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},
    body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const asset=(await post('assets',sourceBefore,path.basename(source))).asset;
  const project={id:'native-limiter-proof',version:1,name:'MCP Limiter Native QA',width:1280,height:720,fps:25,
   assets:[asset],tracks:[{id:'a1',name:'Audio',type:'audio'}],clips:[{id:'audio',kind:'audio',trackId:'a1',
    assetId:asset.id,start:.08,duration:1.2,sourceIn:.12,audioFX:{eq:{enabled:true,bands:[{frequency:1000,gain:2}]},compressor:{enabled:true,threshold:-6,ratio:1.5}}}]};
  await post('save',project);
  const folder=path.join(c.store,'projects'),file=path.join(folder,project.id+'.cutstudio.json');
  const media=path.join(c.store,'media'),inventory=()=>fs.readdirSync(media).sort().map(name=>[name,fs.readFileSync(path.join(media,name))]);
  fs.chmodSync(folder,0o700);
  const before=fs.readFileSync(file),mediaBefore=inventory();
  const wire=execFileSync(py,['-B','qa/test_mcp_clip_limiter.py','--browser-bridge',c.store,project.id],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf-8'});
  for(const secret of [c.store,asset.id,path.basename(source)])assert.ok(!wire.includes(secret),secret);
  const reply=JSON.parse(wire),saved=JSON.parse(fs.readFileSync(path.join(folder,reply.projectId+'.cutstudio.json')));
  const expected=JSON.parse(before);expected.id=reply.projectId;expected.clips[0].audioFX.limiter=reply.plannedLimiter;
  assert.deepEqual(saved,expected);
  assert.deepEqual(inventory(),mediaBefore);
  const plan=reply.plannedLimiter;assert.equal(plan.enabled,true);
  const controlId='manual-limiter-reference';
  await post('save',{...JSON.parse(before),id:controlId,name:'Manual control'});
  async function load(id){
   await p.goto(c.info,{waitUntil:'networkidle0'});
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=audio]',{visible:true});
   await p.focus('.tl-clip[data-clip-id=audio]');await p.keyboard.press('Enter');
   await p.waitForSelector('[data-audio-fx="limiter.enabled"]');
  }
  async function audioOutput(stem=false){
   const old=await p.$eval('#export-link',x=>x.download);
   await p.click('#export-format-open');await p.click(stem?'#export-stems':'#export-wav');
   await p.waitForFunction((prior,ext)=>{
    const e=document.querySelector('#export-link');
    return !e.hidden&&e.download!==prior&&e.download.endsWith(ext);
   },{timeout:26000},old,stem?'.zip':'.wav');
   const name=await p.$eval('#export-link',x=>x.download),output=path.join(c.store,'exports',name);
   if(!stem)return run(['-i',output,'-vn','-map','0:a:0','-c:a','pcm_s24le','-f','s24le','pipe:1']);
   const wav=execFileSync('/usr/bin/unzip',['-p',output,'track-01.wav'],{maxBuffer:1024*1024});
   return execFileSync(ff,['-v','error','-nostdin','-i','pipe:0','-map','0:a:0','-c:a','pcm_f32le','-f','f32le','pipe:1'],
      {input:wav,timeout:10000,maxBuffer:1024*1024});
  }
  await load(project.id);const dry=await audioOutput(true);
  await load(controlId);
  await p.$eval('[data-audio-fx="limiter.enabled"]',n=>{n.closest('details').open=true;});
  await p.click('[data-audio-fx="limiter.enabled"]');
  for(const [k,v] of Object.entries(plan)){
   if(k==='enabled')continue;
   await p.$eval('[data-audio-fx="limiter.'+k+'"]',(n,value)=>{
    n.value=String(value);n.dispatchEvent(new Event('change',{bubbles:true}));
   },v);
  }
  const manualSave=p.waitForResponse(r=>r.url()===c.info+'api/save'&&r.request().method()==='POST');
  await p.click('#project-save');assert.equal((await manualSave).status(),200);
  const manual=JSON.parse(fs.readFileSync(path.join(folder,controlId+'.cutstudio.json')));
  assert.deepEqual(manual.clips[0].audioFX,saved.clips[0].audioFX);
  const native=await audioOutput(),nativeStem=await audioOutput(true);
  await load(reply.projectId);
  assert.equal(await p.$eval('[data-audio-fx="limiter.enabled"]',e=>e.checked),true);
  const throughMcp=await audioOutput(),processed=await audioOutput(true);
  assert.deepEqual(throughMcp,native);
  assert.equal(throughMcp.length,61440*6);
  assert.deepEqual(throughMcp.subarray(0,3840*6),Buffer.alloc(3840*6));
  assert.deepEqual(processed,nativeStem);
  assert.equal(processed.length,61440*8);
  const ceiling=10**(-12/20);
  for(let ch=0;ch<2;ch++){
   let peak=0,dryPeak=0,postPeak=0,flat=0;
   for(let i=0;i<61440;i++){
    const level=Math.abs(processed.readFloatLE(i*8+ch*4));
    peak=Math.max(peak,level);
    dryPeak=Math.max(dryPeak,Math.abs(dry.readFloatLE(i*8+ch*4)));
    postPeak=Math.max(postPeak,Math.abs(throughMcp.readIntLE(i*6+ch*3,3))/(2**23));
    if(Math.abs(level-ceiling)<=2/(2**23))flat++;
   }
   assert.ok(Math.abs(peak-ceiling)<=2/(2**23),[peak,ceiling,dryPeak]);
   assert.ok(dryPeak>ceiling*1.35,[peak,ceiling,dryPeak]);
   assert.ok(flat>1000,[peak,flat]);
   // The separately rendered native master deliberately differs from the
   // clip ceiling: the existing post-mix limiter has a 1/.97 output gain.
   assert.ok(Math.abs(postPeak-ceiling/.97)<=3/(2**23),[postPeak,ceiling]);
  }
  let quietDelta=0;
  for(let i=6000*8;i<18000*8;i+=4)quietDelta=Math.max(quietDelta,Math.abs(processed.readFloatLE(i)-dry.readFloatLE(i)));
  assert.ok(quietDelta<1e-8,quietDelta);
  assert.deepEqual(fs.readFileSync(source),sourceBefore);
  assert.deepEqual(inventory(),mediaBefore);
  assert.deepEqual(fs.readFileSync(file),before);
  assert.deepEqual(c.errors,[]);
  console.log('PASS real Mac Chrome + SDK: manual and MCP hard limiter PCM24 identical. Both pre-master float channels reached −12 dBFS within 2 PCM24 LSB with independently verified hard clipping and quiet bypass; post-master gain separately checked.');
 }finally{await c.cleanup();}
})().catch(error=>{console.error(error);process.exitCode=1;});
