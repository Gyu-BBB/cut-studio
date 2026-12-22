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
  const source=path.join(c.store,'private-hum-sibilance.wav');
  const tone='0.12*sin(2*PI*500*t)+0.04*sin(2*PI*50*t)+0.09*sin(2*PI*60*t)+if(lt(t\\,1)\\,0.012\\,0.32)*sin(2*PI*6500*t)';
  run(['-f','lavfi','-i','aevalsrc='+tone+'|'+tone+':s=48000:d=2.5',
    '-c:a','pcm_s24le','-threads','1',source]);
  const sourceBefore=fs.readFileSync(source);
  async function post(endpoint,body,file){
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},
    body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const asset=(await post('assets',sourceBefore,path.basename(source))).asset;
  const project={id:'native-dialogue-cleanup-proof',version:1,name:'MCP Dialogue Cleanup Native QA',width:1280,height:720,fps:25,
   assets:[asset],tracks:[{id:'a1',name:'Audio',type:'audio'}],clips:[{id:'audio',kind:'audio',trackId:'a1',
    assetId:asset.id,start:.08,duration:2,sourceIn:.12,audioFX:{eq:{enabled:true,bands:[{frequency:1000,gain:2}]},limiter:{enabled:true}}}]};
  await post('save',project);
  const folder=path.join(c.store,'projects'),file=path.join(folder,project.id+'.cutstudio.json');
  const media=path.join(c.store,'media'),inventory=()=>fs.readdirSync(media).sort().map(name=>[name,fs.readFileSync(path.join(media,name))]);
  fs.chmodSync(folder,0o700);
  const before=fs.readFileSync(file),mediaBefore=inventory();
  const wire=execFileSync(py,['-B','qa/test_mcp_clip_dialogue_cleanup.py','--browser-bridge',c.store,project.id],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf-8'});
  for(const secret of [c.store,asset.id,path.basename(source)])assert.ok(!wire.includes(secret),secret);
  const reply=JSON.parse(wire),saved=JSON.parse(fs.readFileSync(path.join(folder,reply.projectId+'.cutstudio.json')));
  const expected=JSON.parse(before);expected.id=reply.projectId;Object.assign(expected.clips[0].audioFX,reply.plannedDialogueCleanup);
  assert.deepEqual(saved,expected);
  assert.deepEqual(inventory(),mediaBefore);
  const plan=reply.plannedDialogueCleanup;assert.equal(plan.deesser.enabled,true);assert.equal(plan.dehum.enabled,true);
  const controlId='manual-dialogue-cleanup-reference';
  await post('save',{...JSON.parse(before),id:controlId,name:'Manual control'});
  async function load(id){
   await p.goto(c.info,{waitUntil:'networkidle0'});
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=audio]',{visible:true});
   await p.focus('.tl-clip[data-clip-id=audio]');await p.keyboard.press('Enter');
   await p.waitForSelector('[data-audio-fx="deesser.enabled"]');
  }
  async function pcm(){
   const old=await p.$eval('#export-link',x=>x.download);
   await p.click('#export-format-open');await p.click('#export-wav');
   await p.waitForFunction(prior=>{
    const e=document.querySelector('#export-link');
    return !e.hidden&&e.download!==prior&&e.download.endsWith('.wav');
   },{timeout:26000},old);
   const name=await p.$eval('#export-link',x=>x.download);
   return run(['-i',path.join(c.store,'exports',name),'-vn','-map','0:a:0','-c:a','pcm_s24le','-f','s24le','pipe:1']);
  }
  await load(project.id);const dry=await pcm();
  await load(controlId);
  for(const [group,values] of Object.entries(plan)){
   for(const [key,v] of Object.entries(values)){
    await p.$eval('[data-audio-fx="'+group+'.'+key+'"]',(n,value)=>{
     n.closest('details').open=true;
     if(n.type==='checkbox')n.checked=value;
     else n.value=String(value);
     n.dispatchEvent(new Event('change',{bubbles:true}));
    },v);
   }
  }
  const manualSave=p.waitForResponse(r=>r.url()===c.info+'api/save'&&r.request().method()==='POST');
  await p.click('#project-save');assert.equal((await manualSave).status(),200);
  const manual=JSON.parse(fs.readFileSync(path.join(folder,controlId+'.cutstudio.json')));
  assert.deepEqual(manual.clips[0].audioFX,saved.clips[0].audioFX);
  const native=await pcm();
  await load(reply.projectId);
  assert.equal(await p.$eval('[data-audio-fx="deesser.enabled"]',e=>e.checked),true);
  const throughMcp=await pcm();
  assert.deepEqual(throughMcp,native);
  assert.equal(throughMcp.length,99840*6);
  assert.deepEqual(throughMcp.subarray(0,3840*6),Buffer.alloc(3840*6));
  function amplitude(buf,a,b,hz,ch){
   let real=0,imag=0;
   for(let i=a;i<b;i++){
    const v=buf.readIntLE(i*6+ch*3,3),p=i*2*Math.PI*hz/48000;
    real+=v*Math.cos(p);imag+=v*Math.sin(p);
   }
   return Math.hypot(real,imag);
  }
  function gain(hz,a,b,ch){
   return 20*Math.log10(amplitude(throughMcp,a,b,hz,ch)/amplitude(dry,a,b,hz,ch));
  }
  function levels(ch){
   return [gain(60,69000,93000,ch),gain(6500,69000,93000,ch),gain(6500,25000,39400,ch),
           gain(500,69000,93000,ch),gain(50,69000,93000,ch)];
  }
  for(const ch of [0,1]){
   const [hum,loud,quiet,voice,otherHum]=levels(ch);
   assert.ok(hum < -26 && loud < -4 && Math.abs(quiet)<1.2 && Math.abs(voice)<.4 && Math.abs(otherHum)<.6,
             JSON.stringify([hum,loud,quiet,voice,otherHum]));
  }
  assert.deepEqual(fs.readFileSync(source),sourceBefore);
  assert.deepEqual(inventory(),mediaBefore);
  assert.deepEqual(fs.readFileSync(file),before);
  assert.deepEqual(c.errors,[]);
  console.log('PASS real Mac Chrome + SDK: manual and MCP paired cleanup PCM24 identical; [target hum, strong sibilance, quiet sibilance, 500 Hz reference, unselected 50 Hz] dB '+levels(0).map(n=>n.toFixed(3)).join(', ')+'.');
 }finally{await c.cleanup();}
})().catch(error=>{console.error(error);process.exitCode=1;});
