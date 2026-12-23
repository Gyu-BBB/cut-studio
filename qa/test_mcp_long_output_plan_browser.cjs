'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const video=path.join(c.store,'fixture.mp4');
  execFileSync(ff,['-v','error','-nostdin','-f','lavfi','-i','testsrc2=s=160x90:r=30:d=1','-f','lavfi','-i','sine=frequency=550:sample_rate=48000:duration=1','-t','1','-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-c:a','aac',video],{timeout:10000});
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.click('#project-new');
  await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(video);await p.waitForSelector('.asset-add');await p.click('.asset-add');
  const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await saved;
  const id=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
  fs.chmodSync(path.join(c.store,'projects'),0o700);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  const duration=await p.$eval('#duration-time',e=>e.textContent);
  assert.ok(duration.endsWith('01:00'),duration);
  const planned=JSON.parse(execFileSync(py,['-B','qa/test_mcp_long_output_plan.py',c.store,id,'mp4','720x720','24'],{env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:30000}));
  assert.deepEqual([planned.programFrames,planned.projectFps,planned.outputFrames,planned.outputWidth,planned.outputHeight],[30,30,24,720,720]);
  await p.click('#export-format-open');await p.click('input[name=format][value=mp4]');
  await p.select('#export-output-size','720x720');await p.select('#export-output-fps','24');
  await p.click('#export-format-form button[type=submit]');await p.click('#project-export');
  await p.waitForSelector('#export-link:not([hidden])',{timeout:20000});
  const out=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
  const streams=JSON.parse(execFileSync(fp,['-v','error','-show_streams','-of','json',out],{timeout:5000})).streams;
  assert.deepEqual([+streams[0].nb_frames,streams[0].avg_frame_rate,streams[0].width,streams[0].height,+streams[1].duration_ts],
      [planned.outputFrames,'24/1',planned.outputWidth,planned.outputHeight,planned.nominalAudioSamples]);
  assert.deepEqual(c.errors,[]);
  console.log('OUT-04 native timeline duration and chosen 720-square 24fps native one-second output match SDK whole-program metadata plan.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
