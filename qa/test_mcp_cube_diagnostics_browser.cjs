'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3',ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const inputs=[[255,0,255],[255,64,0],[63,192,128]];
const expected=inputs.map(([r,g,b])=>[b,255-r,g]);
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const id='owned-cube-mcp-fixture',name='Synthetic RGB LUT diagnostic';
  const sent=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
   body:JSON.stringify({version:1,id,name,width:720,height:720,fps:24,tracks:[{id:'v',type:'visual'}],assets:[],clips:[]})});
  assert.ok(sent.ok);
  const wire=execFileSync(py,['-B','qa/test_mcp_cube_diagnostics.py','--browser-bridge',c.store],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:15000});
  const info=JSON.parse(wire),staged=path.join(c.store,'mcp-media-import','b'.repeat(32)+'.cube'),before=fs.readFileSync(staged);
  assert.ok(!wire.includes('PRIVATE')&&!wire.includes(c.store));
  assert.deepEqual(info.map(x=>x.outputRgb8),expected);
  const image=path.join(c.store,'owned-lut-color-strips.png'),rgb=Buffer.alloc(120*120*3);
  for(let y=0;y<120;y++)for(let x=0;x<120;x++)rgb.set(inputs[Math.floor(x/40)],3*(y*120+x));
  execFileSync(ff,['-v','error','-f','rawvideo','-pix_fmt','rgb24','-s','120x120','-i','-','-frames:v','1','-threads','1',image],{input:rgb,timeout:7000});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const reopen=async count=>{
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction((name,count)=>document.querySelector('#project-name').value===name&&
    document.querySelectorAll('.tl-clip').length===count,{},name,count);
  };
  await reopen(0);
  await (await p.$('#media-input')).uploadFile(image);
  await p.waitForSelector('.asset-card .asset-add');await p.click('.asset-card .asset-add');
  await p.waitForSelector('.tl-clip[data-kind=image].is-selected');
  await p.click('#browse-clip-lut');await p.waitForSelector('#lut-library-dialog[open]');
  await p.waitForFunction(()=>document.querySelector('#lut-library-dialog').getAttribute('aria-busy')==='false');
  await (await p.$('#lut-library-file')).uploadFile(staged);
  await p.waitForFunction(()=>document.querySelectorAll('#lut-library-list button').length===1);
  await p.click('#lut-library-apply');await p.waitForFunction(()=>!document.querySelector('#lut-library-dialog').open);
  const save=p.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/save')&&r.ok());
  await p.click('#project-save');await save;await reopen(1);
  const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'))).clips[0];
  assert.ok(/^[a-f0-9]{64}$/.test(saved.lutId));
  const downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  await p.click('#export-frame-png');
  let file;for(let i=0;i<90&&!file;i++){file=fs.readdirSync(downloads).find(n=>n.endsWith('.png'));if(!file)await new Promise(r=>setTimeout(r,100));}
  assert.ok(file);
  const raw=execFileSync(ff,['-v','error','-i',path.join(downloads,file),'-pix_fmt','rgba','-frames:v','1','-threads','1','-f','rawvideo','-'],
   {timeout:8000,maxBuffer:3*1024*1024});
  assert.equal(raw.length,720*720*4);
  for(let i=0;i<3;i++){
   const px=4*(360*720+(120+240*i)),sample=[...raw.subarray(px,px+4)];
   assert.equal(sample[3],255);
   for(let j=0;j<3;j++)assert.ok(Math.abs(sample[j]-expected[i][j])<=2,JSON.stringify({sample,expected:expected[i]}));
  }
  assert.deepEqual(fs.readFileSync(staged),before);assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome native CUBE library file picker/apply/reopen and PNG RGB samples match three independent trilinear MCP diagnostics.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
