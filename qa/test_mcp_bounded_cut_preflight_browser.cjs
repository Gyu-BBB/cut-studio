'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const py=process.env.CUT_STUDIO_MCP_PYTHON;assert.ok(py);
 const c=await launch(),p=c.page,n=3;
 try{
  const dir=path.join(c.store,'projects');fs.chmodSync(dir,0o700);
  const files=[];
  for(let i=0;i<n;i++){
   const file=path.join(c.store,'small'+i+'.mp4');files.push(file);
   execFileSync(ff,['-v','error','-nostdin','-f','lavfi','-i','testsrc2=s=320x180:r=30',
     '-f','lavfi','-i','sine=frequency='+String(250+i*100)+':sample_rate=48000','-t','1',
     '-vf','hue=h='+String(i*60),'-c:v','libx264','-preset','ultrafast','-threads','1','-pix_fmt','yuv420p',
     '-c:a','aac','-movflags','+faststart',file],{timeout:10000});
  }
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');await (await p.$('#media-input')).uploadFile(...files);
  await p.waitForFunction(n=>document.querySelectorAll('.asset-card').length===n,{timeout:20000},n);
  for(let i=0;i<n;i++){
   await p.$eval('.tl-ruler .tl-line',(line,t)=>{const z=Number.parseFloat(line.style.getPropertyValue('--second'));const x=line.getBoundingClientRect().left+t*z;
    line.dispatchEvent(new PointerEvent('pointerdown',{button:0,clientX:x,bubbles:true}));document.dispatchEvent(new PointerEvent('pointerup',{button:0,clientX:x,bubbles:true}));},i);
   const id=await p.$$eval('.asset-card',(cards,name)=>cards.find(e=>e.querySelector('.asset-name')?.textContent===name)?.dataset.assetId,path.basename(files[i]));
   await p.$eval('.asset-card[data-asset-id="'+id+'"] .asset-add',e=>e.click());
  }
  const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await saved;
  const doc=await p.evaluate(async()=> (await fetch('/api/project/'+localStorage.getItem('cutStudioLast')).then(r=>r.json())).project);
  assert.deepEqual(doc.clips.map(x=>[x.start,x.duration,x.sourceIn]),Array.from({length:n},(_,i)=>[i,1,0]));
  const source=path.join(dir,doc.id+'.cutstudio.json'),before=fs.readFileSync(source);
  const report=id=>JSON.parse(execFileSync(py,['-B',path.join(__dirname,'test_mcp_bounded_cut_preflight.py'),c.store,id],
    {cwd:path.join(__dirname,'..'),env:{...process.env,PYTHONPATH:path.join(__dirname,'..')+':'+__dirname},timeout:17000,encoding:'utf8'}));
  const candidate=report(doc.id);
  assert.equal(candidate.hevc_full_native.structuralCandidate,true);
  assert.equal(candidate.hevc_full_native.candidateSourceCount,n);
  assert.equal(candidate.hevc_full_native.candidateDurationFrames,n*30);
  assert.equal(candidate.hevc_full_native.candidateScaledVideoBranches,1);
  assert.equal(candidate.hevc_full_native.mediaCertified,false);
  assert.equal(candidate.hevc_range.structuralCandidate,false);
  assert.deepEqual(fs.readFileSync(source),before);
  async function post(route,data){
   const result=await fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(data)});
   assert.ok(result.ok,await result.clone().text());return result.json();
  }
  let active=null;
  async function render(project){
   const job=await post('render',{...project,exportFormat:'hevc'});active=job.id;
   try{
    for(let i=0;i<140;i++){
     const s=await fetch(c.info+'api/render/'+job.id).then(r=>r.json());
     if(s.state==='complete'){active=null;return s;}
     if(s.state==='failed')throw Error(JSON.stringify(s));
     await sleep(250);
    }
    throw Error('render timeout');
   }finally{if(active){await post('render-cancel',{id:active});active=null;}}
  }
  const fast=await render(doc);assert.equal(fast.renderGraph,'boundedHardCutConcat');
  const changed=structuredClone(doc);changed.id='ordinary-hard-cut';changed.name='Ordinary hard cut';changed.clips[1].opacity=.5;
  await post('save',changed);
  const no=report(changed.id);assert.equal(no.hevc_full_native.structuralCandidate,false);
  assert.equal(no.hevc_full_native.reason,'saved_structure');
  const ordinary=await render(changed);assert.equal(ordinary.renderGraph,undefined);
  for(const result of [fast,ordinary]){
   const streams=JSON.parse(execFileSync(fp,['-v','error','-show_streams','-of','json',path.join(c.store,'exports',result.filename)])).streams;
   assert.deepEqual([streams[0].codec_name,+streams[0].nb_frames,streams[0].width,streams[0].height],['hevc',90,1280,720]);
  }
  assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({eligibleNativeMarker:fast.renderGraph,noneligibleNativeMarker:ordinary.renderGraph??null,sourceCount:n,framesPerOutput:90,outputProfile:'720p30',sdkMediaCertified:false,resourceGuardEvaluated:false}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
