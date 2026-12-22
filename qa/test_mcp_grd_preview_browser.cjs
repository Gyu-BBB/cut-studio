'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3',ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const id='owned-grd-mcp-fixture',name='Synthetic GRD endpoints';
  const sent=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
   body:JSON.stringify({version:1,id,name,width:720,height:720,fps:24,tracks:[{id:'v',type:'visual'}],assets:[],clips:[]})});
  assert.ok(sent.ok);
  const wire=execFileSync(py,['-B','qa/test_mcp_grd_preview.py','--browser-bridge',c.store],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:15000});
  const info=JSON.parse(wire),staged=path.join(c.store,'mcp-media-import','e'.repeat(32)+'.grd'),before=fs.readFileSync(staged);
  assert.ok(!wire.includes('PRIVATE')&&!wire.includes(c.store));
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const reopen=async count=>{
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction((name,count)=>document.querySelector('#project-name').value===name&&
    document.querySelectorAll('.tl-clip').length===count,{},name,count);
  };
  await reopen(0);await p.click('#fill-layer-open');
  await (await p.$('#fill-grd-file')).uploadFile(staged);
  await p.waitForFunction(()=>document.querySelector('#fill-layer-mode').value==='grd');
  const set=(selector,value)=>p.$eval(selector,(e,value)=>{e.value=String(value);e.dispatchEvent(new Event('input',{bubbles:true}));},value);
  await set('#fill-layer-angle',info.angle);await set('#fill-layer-opacity',info.opacityPercent);
  const preview=await p.$eval('#fill-layer-preview',e=>{
   const ctx=e.getContext('2d');return [0,Math.floor(e.height/2),e.height-1].map(y=>[...ctx.getImageData(64,y,1,1).data]);
  });
  const expected=[[255,0,0,204],[127,0,128,153],[0,0,255,102]];
  function close(samples){for(let i=0;i<3;i++)for(let j=0;j<4;j++)
    assert.ok(Math.abs(samples[i][j]-expected[i][j])<=2,{i,j,got:samples[i],expected:expected[i]});}
  close(preview);
  await p.click('#fill-layer-save');await p.waitForFunction(()=>!document.querySelector('#fill-layer-dialog').open);
  const save=p.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/save')&&r.ok());
  await p.click('#project-save');await save;await reopen(1);
  const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'))).clips[0].fillDocument;
  assert.deepEqual([saved.width,saved.height,saved.angle,saved.opacity],[info.width,info.height,info.angle,info.opacityPercent/100]);
  assert.deepEqual(saved.grd.colors,info.colors);assert.deepEqual(saved.grd.alphas,info.alphas);
  const downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  await p.click('#export-frame-png');
  let file;for(let i=0;i<90&&!file;i++){file=fs.readdirSync(downloads).find(n=>n.endsWith('.png'));if(!file)await new Promise(r=>setTimeout(r,100));}
  assert.ok(file);
  const raw=execFileSync(ff,['-v','error','-i',path.join(downloads,file),'-pix_fmt','rgba','-frames:v','1','-threads','1','-f','rawvideo','-'],
   {timeout:8000,maxBuffer:3*1024*1024});
  assert.equal(raw.length,720*720*4);
  close([0,360,719].map(y=>[...raw.subarray(4*(y*720+64),4*(y*720+64)+4)]));
  assert.deepEqual(fs.readFileSync(staged),before);assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome actual GRD file picker/apply/reopen and exported 720×720 PNG match MCP endpoints, 90° geometry, and 80% overall opacity.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
