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
  const source=path.join(c.store,'private-three-tone.wav');
  run(['-f','lavfi','-i','aevalsrc=0.025*(sin(2*PI*250*t)+sin(2*PI*1000*t)+sin(2*PI*4000*t))|0.020*(sin(2*PI*250*t)+sin(2*PI*1000*t)+sin(2*PI*4000*t)):s=48000:d=1.50',
    '-c:a','pcm_s24le','-threads','1',source]);
  const sourceBefore=fs.readFileSync(source);
  async function post(endpoint,body,file){
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},
    body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const asset=(await post('assets',sourceBefore,path.basename(source))).asset;
  const project={id:'native-eq-proof',version:1,name:'MCP EQ Native QA',width:1280,height:720,fps:25,
   assets:[asset],tracks:[{id:'a1',name:'Audio',type:'audio'}],clips:[{id:'audio',kind:'audio',trackId:'a1',
    assetId:asset.id,start:.08,duration:1.2,sourceIn:.12,audioFX:{compressor:{enabled:true,threshold:-6},limiter:{enabled:true}}}]};
  await post('save',project);
  const folder=path.join(c.store,'projects'),file=path.join(folder,project.id+'.cutstudio.json');
  const media=path.join(c.store,'media'),inventory=()=>fs.readdirSync(media).sort().map(name=>[name,fs.readFileSync(path.join(media,name))]);
  fs.chmodSync(folder,0o700);
  const before=fs.readFileSync(file),mediaBefore=inventory();
  const wire=execFileSync(py,['-B','qa/test_mcp_clip_audio_eq.py','--browser-bridge',c.store,project.id],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf-8'});
  for(const secret of [c.store,asset.id,path.basename(source)])assert.ok(!wire.includes(secret),secret);
  const reply=JSON.parse(wire),saved=JSON.parse(fs.readFileSync(path.join(folder,reply.projectId+'.cutstudio.json')));
  const expected=JSON.parse(before);expected.id=reply.projectId;expected.clips[0].audioFX.eq=reply.plannedEq;
  assert.deepEqual(saved,expected);
  assert.deepEqual(inventory(),mediaBefore);
  const plan=reply.plannedEq;assert.equal(plan.enabled,true);
  const controlId='manual-eq-reference';
  await post('save',{...JSON.parse(before),id:controlId,name:'Manual control'});
  async function load(id){
   await p.goto(c.info,{waitUntil:'networkidle0'});
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=audio]',{visible:true});
   await p.focus('.tl-clip[data-clip-id=audio]');await p.keyboard.press('Enter');
   await p.waitForSelector('[data-audio-fx="eq.enabled"]');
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
  await p.$eval('[data-audio-fx="eq.enabled"]',n=>{n.closest('details').open=true;});
  await p.click('[data-audio-fx="eq.enabled"]');
  for(const [i,band] of plan.bands.entries()){
   for(const [k,v] of Object.entries(band)){
    await p.$eval('[data-audio-fx="eq.bands.'+i+'.'+k+'"]',(n,value)=>{
     n.value=String(value);n.dispatchEvent(new Event('change',{bubbles:true}));
    },v);
   }
  }
  const manualSave=p.waitForResponse(r=>r.url()===c.info+'api/save'&&r.request().method()==='POST');
  await p.click('#project-save');assert.equal((await manualSave).status(),200);
  const manual=JSON.parse(fs.readFileSync(path.join(folder,controlId+'.cutstudio.json')));
  assert.deepEqual(manual.clips[0].audioFX,saved.clips[0].audioFX);
  const native=await pcm();
  await load(reply.projectId);
  assert.equal(await p.$eval('[data-audio-fx="eq.enabled"]',e=>e.checked),true);
  const throughMcp=await pcm();
  assert.deepEqual(throughMcp,native);
  assert.equal(throughMcp.length,61440*6);
  assert.deepEqual(throughMcp.subarray(0,3840*6),Buffer.alloc(3840*6));
  function amplitude(buf,hz){
   let re=0,im=0;
   for(let i=14500;i<57700;i++){
    const v=buf.readIntLE(i*6,3), phi=2*Math.PI*hz*i/48000;
    re+=v*Math.cos(phi);im+=v*Math.sin(phi);
   }
   return Math.hypot(re,im);
  }
  const measured=[250,1000,4000].map(hz=>20*Math.log10(amplitude(throughMcp,hz)/amplitude(dry,hz)));
  for(const [i,target] of [6,-8,3.5].entries())assert.ok(Math.abs(measured[i]-target)<.6,measured);
  assert.deepEqual(fs.readFileSync(source),sourceBefore);
  assert.deepEqual(inventory(),mediaBefore);
  assert.deepEqual(fs.readFileSync(file),before);
  assert.deepEqual(c.errors,[]);
  console.log('PASS real Mac Chrome + SDK: manually set native EQ and MCP copy decoded PCM24 exactly identical; independent three-band tone gain: '+measured.map(n=>n.toFixed(3)).join(', ')+' dB; compressor and limiter preserved.');
 }finally{await c.cleanup();}
})().catch(error=>{console.error(error);process.exitCode=1;});
