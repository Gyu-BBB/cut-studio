'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const run=(args,opts={})=>execFileSync(ff,['-v','error','-nostdin',...args],{timeout:13000,...opts});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const src=['left','right'].map(side=>path.join(c.store,'private-'+side+'.wav'));
  for(const [i,f] of src.entries()){
   run(['-f','lavfi','-i','aevalsrc='+(i?'0|0.15':'0.20|0')+':s=48000:d=1','-c:a','pcm_s24le','-threads','1',f]);
  }
  const originals=src.map(f=>fs.readFileSync(f));
  async function post(endpoint,body,file){
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},
    body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const assets=[];
  for(const [i,f] of src.entries())assets.push((await post('assets',originals[i],path.basename(f))).asset);
  const id='native-crossfade-proof',tracks=[{id:'a1',name:'Audio',type:'audio'}];
  const project={id,version:1,name:'MCP Crossfade Native QA',width:1280,height:720,fps:25,assets,tracks,
   clips:[{id:'left',kind:'audio',trackId:'a1',assetId:assets[0].id,start:0,duration:.56,sourceIn:.12,
           audioFX:{limiter:{enabled:true,ceiling:-3}}},
          {id:'right',kind:'audio',trackId:'a1',assetId:assets[1].id,start:.36,duration:.52,sourceIn:.08}]};
  await post('save',project);
  const folder=path.join(c.store,'projects'),file=path.join(folder,id+'.cutstudio.json');
  const media=path.join(c.store,'media'),inventory=()=>fs.readdirSync(media).sort().map(name=>[name,fs.readFileSync(path.join(media,name))]);
  fs.chmodSync(folder,0o700);
  const before=fs.readFileSync(file),mediaBefore=inventory();
  async function load(id){
   await p.goto(c.info,{waitUntil:'networkidle0'});
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=right]',{visible:true});
   await p.focus('.tl-clip[data-clip-id=right]');await p.keyboard.press('Enter');
   await p.waitForSelector('#audio-crossfade-apply:not(:disabled)',{visible:true});
  }
  async function exportAudio(stem=false){
   const old=await p.$eval('#export-link',x=>x.download);
   await p.click('#export-format-open');await p.click(stem?'#export-stems':'#export-wav');
   await p.waitForFunction((prior,ext)=>{
    const e=document.querySelector('#export-link');
    return !e.hidden&&e.download!==prior&&e.download.endsWith(ext);
   },{timeout:26000},old,stem?'.zip':'.wav');
   const name=await p.$eval('#export-link',x=>x.download),output=path.join(c.store,'exports',name);
   if(!stem)return run(['-i',output,'-vn','-map','0:a:0','-c:a','pcm_s24le','-f','s24le','pipe:1']);
   const wav=execFileSync('/usr/bin/unzip',['-p',output,'track-01.wav'],{maxBuffer:1024*1024});
   return run(['-i','pipe:0','-map','0:a:0','-c:a','pcm_f32le','-f','f32le','pipe:1'],{input:wav,maxBuffer:1024*1024});
  }
  const start=17280,stop=26880,n=stop-start,total=42240;
  for(const curve of ['gain','power']){
   const wire=execFileSync(py,['-B','qa/test_mcp_audio_crossfade.py','--browser-bridge',c.store,id,curve],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf-8'});
   for(const secret of [c.store,...assets.map(a=>a.id),...src.map(f=>path.basename(f))])assert.ok(!wire.includes(secret),secret);
   const reply=JSON.parse(wire),saved=JSON.parse(fs.readFileSync(path.join(folder,reply.projectId+'.cutstudio.json')));
   const expected=JSON.parse(before);expected.id=reply.projectId;
   expected.clips[1].audioCrossfade={fromId:'left',duration:.20,kind:curve};
   assert.deepEqual(saved,expected);
   assert.deepEqual([reply.timelineInFrame,reply.timelineOutFrameExclusive,reply.timelineInSample,reply.timelineOutSampleExclusive],[9,14,start,stop]);
   const manualId='manual-'+curve;
   await post('save',{...JSON.parse(before),id:manualId,name:manualId});
   await load(manualId);
   await p.select('#audio-crossfade-kind',curve);await p.click('#audio-crossfade-apply');
   const manualSave=p.waitForResponse(r=>r.url()===c.info+'api/save'&&r.request().method()==='POST');
   await p.click('#project-save');assert.equal((await manualSave).status(),200);
   const manual=JSON.parse(fs.readFileSync(path.join(folder,manualId+'.cutstudio.json')));
   assert.deepEqual(manual.clips,saved.clips);
   const native=await exportAudio(),nativeStem=await exportAudio(true);
   await load(reply.projectId);
   assert.equal(await p.$eval('#audio-crossfade-kind',e=>e.value),curve);
   const throughMcp=await exportAudio(),processed=await exportAudio(true);
   assert.ok(throughMcp.equals(native),'PCM24 program mismatch');
   assert.ok(processed.equals(nativeStem),'Float32 pre-master stem mismatch');
   assert.equal(throughMcp.length,total*6);assert.equal(processed.length,total*8);
   const a=processed.readFloatLE(800*8),b=processed.readFloatLE((total-800)*8+4);
   assert.ok(Math.abs(a-.2)<1e-6&&Math.abs(b-.15)<1e-6,[a,b]);
   let residual=0;
   for(let i=0;i<total;i++){
    const t=Math.max(0,Math.min(1,(i-start)/n));
    const g=x=>curve==='gain'?x:Math.sin(.5*Math.PI*x);
    residual=Math.max(residual,Math.abs(processed.readFloatLE(i*8)-a*g(1-t)),
                              Math.abs(processed.readFloatLE(i*8+4)-b*g(t)));
   }
   assert.ok(residual<2e-6,[curve,residual]);
   assert.deepEqual(fs.readFileSync(file),before);
   assert.deepEqual(inventory(),mediaBefore);
   console.log('PASS '+curve+': UI and MCP decoded PCM24/Float32 exactly match; all '+total+' stereo sample boundaries and envelope residual '+residual+'.');
  }
  for(const [i,f] of src.entries())assert.deepEqual(fs.readFileSync(f),originals[i]);
  assert.deepEqual(c.errors,[]);
 }finally{await c.cleanup();}
})().catch(error=>{console.error(error);process.exitCode=1;});
