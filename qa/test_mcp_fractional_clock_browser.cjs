'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 process.env.CUT_STUDIO_EXPERIMENTAL_FRACTIONAL='1';
 const c=await launch(),p=c.page;
 try{
  const file=path.join(c.store,'owned-clock.mp4');
  execFileSync(ff,['-v','error','-nostdin','-f','lavfi','-i','color=cyan:size=320x180:rate=30000/1001',
   '-frames:v','6','-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-bf','0','-video_track_timescale','30000',
   '-movie_timescale','30000','-color_range','tv','-colorspace','bt709',
   '-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709','-movflags','+write_colr',
   '-timecode','00:00:00;00',file],{timeout:10000});
  await p.goto(c.info+'fractional-workbench.html',{waitUntil:'networkidle0'});
  await p.click('#frac-new');await p.waitForFunction(()=>document.querySelector('#frac-id').value.length===32);
  const id=await p.$eval('#frac-id',e=>e.value);
  await p.$eval('#frac-start-tc',e=>e.value='00:00:59;29');await p.click('#frac-start-apply');
  await (await p.$('#frac-upload')).uploadFile(file);
  await p.waitForFunction(()=>!document.querySelector('#frac-source-in').disabled&&
    document.querySelector('#frac-source-clock').textContent.startsWith('00:00:00;00 · 0 ·'));
  await p.click('#frac-source-in');await p.waitForFunction(()=>!document.querySelector('#frac-source-next').disabled);
  await p.$eval('#frac-source-next',e=>e.click());
  await p.waitForFunction(()=>document.querySelector('#frac-source-clock').textContent.startsWith('00:00:00;01 · 1 ·'));
  await p.click('#frac-source-out');await p.click('#frac-add');
  const saved=p.waitForResponse(r=>r.url().endsWith('/api/fractional/save')&&r.ok());
  await p.click('#frac-save');const doc=(await (await saved).json()).project;
  assert.equal(doc.cuts[0].lengthFrames,1);
  const storePath=path.join(c.store,'fractional-projects-v1',id+'.json'),before=fs.readFileSync(storePath);
  await p.reload({waitUntil:'networkidle0'});await p.click('#frac-open');
  await p.waitForSelector('#frac-cuts tr td:nth-child(2)');
  const wire=execFileSync(py,['-B','qa/test_mcp_fractional_clock.py','--browser-bridge',c.store,id,'1'],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:15000});
  const result=JSON.parse(wire);
  assert.equal(result.revision,doc.revision);assert.equal(result.timecode,'00:01:00;02');
  assert.equal(result.endFrameExclusive,1);assert.equal(result.isExclusiveOut,true);
  assert.ok((await p.$eval('#frac-clock',e=>e.textContent)).endsWith(result.timecode));
  assert.equal(await p.$eval('#frac-cuts tr td:nth-child(2)',e=>e.textContent),result.startTimecode+' · 0');
  assert.ok(!wire.includes(doc.cuts[0].assetId));assert.deepEqual(fs.readFileSync(storePath),before);
  assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome native fractional edit/save/reopen: frame 0 00:00:59;29 -> exact exclusive Out 00:01:00;02, official MCP matches.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
