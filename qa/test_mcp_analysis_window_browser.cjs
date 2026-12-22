const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const name='private-synthetic-camera-original.mp4';
  const source=path.join(c.store,name);
  execFileSync(ff,['-v','error','-nostdin','-f','lavfi','-i','color=cyan:s=320x180:r=30:d=1',
    '-f','lavfi','-i','sine=frequency=500:sample_rate=48000:duration=1','-c:v','libx264',
    '-threads','1','-pix_fmt','yuv420p','-c:a','aac','-ac','2','-timecode','01:02:03:04',
    '-metadata','reel_name=private-synthetic-reel',source],{timeout:8000});
  const importResp=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':'application/octet-stream','X-Filename':name},body:fs.readFileSync(source)});
  assert.ok(importResp.ok,await importResp.clone().text());
  const asset=(await importResp.json()).asset;
  assert.equal(asset.sourceMetadata.timecode,'01:02:03:04');
  assert.equal(asset.sourceMetadata.audio[0].codec,'aac');
  const privateTitle='private-synthetic-title-not-in-tool';
  const one={id:'one',assetId:asset.id,trackId:'v1',kind:'video',start:0,duration:.5,sourceIn:0};
  const project={id:'native-analysis-qa',version:1,name:'MCP Analysis Native QA',width:1280,height:720,fps:30,
   assets:[asset],tracks:[{id:'v1',name:'private-track-label',type:'visual'}],
   clips:[one,{...one,id:'two',start:.5,sourceIn:.5},{id:'title',trackId:'v1',kind:'text',start:1,duration:.5,
     sourceIn:0,text:privateTitle,fontSize:64}]};
  const saved=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':'application/json'},body:JSON.stringify(project)});
  assert.ok(saved.ok,await saved.clone().text());
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),project.id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===3);
  const file=path.join(c.store,'projects',project.id+'.cutstudio.json');
  const thin=path.join(c.store,'analysis-project-only');fs.mkdirSync(path.join(thin,'projects'),{recursive:true});
  fs.copyFileSync(file,path.join(thin,'projects',path.basename(file)));
  assert.deepEqual(fs.readdirSync(thin),['projects']);
  const raw=execFileSync(py,['-B','qa/test_mcp_analysis_window.py','--browser-bridge',thin,project.id,'5','41'],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf-8'});
  for(const disallowed of [asset.id,name,'private-synthetic-reel',privateTitle,'private-track-label',thin,'/media/']){
   assert.ok(!raw.includes(disallowed),disallowed);
  }
  const result=JSON.parse(raw);
  assert.deepEqual(result.clips.map(x=>[x.clipId,x.sourceSlot,x.intersectionStartFrame,x.intersectionEndFrameExclusive]),
    [['one',1,5,15],['two',1,15,30],['title',null,30,41]]);
  assert.equal(result.sources.length,1);
  const meta=result.sources[0];
  assert.deepEqual([meta.width,meta.height,meta.durationMicroseconds,meta.savedAudioFirstCodec,meta.savedAudioFirstChannels],
    [320,180,1000000,'aac',2]);
  assert.deepEqual(meta.savedTimecode,{hours:1,minutes:2,seconds:3,frames:4,notation:'colon'});
  assert.deepEqual(meta.savedIntegralClockHint,{fps:30,frameCount:30});
  assert.equal(result.readiness.approvedJobProfile,'blocked'); // plain-video proof excludes captions/titles
  assert.equal(result.readiness.filesVerified,false);
  assert.deepEqual(fs.readdirSync(thin),['projects']);
  assert.deepEqual(c.errors,[]);
  console.log('PASS Mac Chrome registered AAC/timecode and reopened native project; official SDK read saved-workspace-only facts, shared source slots and range, without media directory or private identifiers.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
