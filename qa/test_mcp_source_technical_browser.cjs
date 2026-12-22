'use strict';
const {launch}=require('./test_audio_meter_browser.cjs'), assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page, fixtures=[
  {name:'PRIVATE_ProRes.mov',container:'mov',video:'prores',profile:'standard',aud:'pcm_s16le',pix:'yuv422p10le',
   enc:['-c:v','prores_ks','-profile:v','2'],tag:[]},
  {name:'PRIVATE_HEVC.mp4',container:'mp4',video:'hevc',profile:'main',aud:'aac',pix:'yuv420p',
   enc:['-c:v','libx265','-preset','ultrafast','-x265-params','log-level=error:pools=1:frame-threads=1'],tag:['-tag:v','hvc1']}
 ];
 try{
  for(const n of ['projects','media'])fs.chmodSync(path.join(c.store,n),0o700);
  const results=[];
  async function post(endpoint,body,name){
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
    body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  for(const f of fixtures){
   const src=path.join(c.store,f.name);
   execFileSync(ff,['-v','error','-nostdin','-f','lavfi','-i','testsrc2=s=320x180:r=24:d=0.1666667',
    '-f','lavfi','-i','sine=frequency=430:sample_rate=48000:duration=0.1666667',
    ...f.enc,'-threads','1','-pix_fmt',f.pix,'-c:a',f.aud,...f.tag,src],{timeout:20000});
   const imported=(await post('assets',fs.readFileSync(src),f.name)).asset;
   assert.deepEqual([imported.width,imported.height,imported.hasAudio],[320,180,true]);
   assert.deepEqual(imported.sourceTechnical,{container:f.container,videoCodec:f.video,videoProfile:f.profile,
    declaredRate:'24/1',clockStatus:'timescale_reported',audioTrackCount:1,audioCodecs:[f.aud]});
   results.push([f,src,imported]);
  }
  const id='source-tech-native-qa';
  await post('save',{id,name:'MCP Source Tech QA',version:1,width:1280,height:720,fps:24,
   assets:results.map(r=>r[2]),tracks:[{id:'v1',name:'Video',type:'visual'}],clips:[]});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});
  for(const [fixture,src,asset] of results){
   const card='.asset-card[data-asset-id="'+asset.id+'"] .asset-info';
   await p.waitForSelector(card);await p.$eval(card,e=>e.click());
   await p.waitForFunction(()=>document.querySelector('#source-screen video')?.readyState>=2);
   await p.click('#source-metadata summary');
   const vals=await p.$$eval('#source-metadata-values [data-source-technical]',ns=>Object.fromEntries(ns.map(n=>[n.dataset.sourceTechnical,n.textContent])));
   assert.deepEqual(vals,{container:fixture.container,videoCodec:fixture.video+' · '+fixture.profile,
    dimensions:'320 × 180',audio:'1 · '+fixture.aud,clock:'24/1 · timescale_reported'});
   await p.click('#source-close');
   const original=path.join(c.store,'media',asset.id+path.extname(src));
   const before=fs.readFileSync(original);assert.deepEqual(before,fs.readFileSync(src));
   const stash=original+'.opaque-test-stash';fs.renameSync(original,stash);
   try{
    const wire=JSON.parse(execFileSync(py,['-B','qa/test_mcp_source_technical.py','--browser-bridge',c.store,id,asset.id],
     {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:30000}));
    assert.deepEqual(wire.technical,asset.sourceTechnical);
    assert.deepEqual([wire.width,wire.height,wire.hasAudio,wire.basis],[320,180,true,'registration_metadata_only']);
    assert.equal(fs.existsSync(original),false);
   }finally{fs.renameSync(stash,original);}
   assert.deepEqual(fs.readFileSync(original),before);
  }
  assert.deepEqual(c.errors,[]);
  console.log('MED-12: tiny ProRes MOV and HEVC MP4 native Chrome inspector match approved MCP; reports work without originals and preserve bytes.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
