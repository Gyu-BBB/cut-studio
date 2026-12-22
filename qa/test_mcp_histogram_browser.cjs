'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const ff='/opt/homebrew/bin/ffmpeg';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page,id='fixture-opaque-hist';
 try{
  const input=path.join(c.store,'source-proof.mp4');
  execFileSync(ff,['-nostdin','-v','error','-f','lavfi','-i',
   'color=white:s=1280x720:r=30:d=1.2,drawbox=x=0:y=0:w=448:h=ih:color=black:t=fill',
   '-c:v','libx264','-threads','1','-preset','ultrafast','-pix_fmt','yuv420p','-an',input]);
  const post=(route,data,file)=>fetch(c.info+'api/'+route,{method:'POST',headers:{
   'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},
   body:file?data:JSON.stringify(data)});
  const uploaded=await post('assets',fs.readFileSync(input),'nonpublic-name.mp4');
  assert.equal(uploaded.status,201,await uploaded.clone().text());
  const {asset}=await uploaded.json();
  const draft={id,version:1,name:id,width:1280,height:720,fps:30,assets:[asset],
   tracks:[{id:'v',name:'video',type:'visual'}],
   clips:[{id:'clip',kind:'video',assetId:asset.id,trackId:'v',start:0,duration:1.2,sourceIn:0}]};
  const saved=await post('save',draft);assert.equal(saved.status,200,await saved.clone().text());
  const originals=[path.join(c.store,'media',asset.id+'.mp4'),path.join(c.store,'projects',id+'.cutstudio.json')];
  const sourceBefore=originals.map(f=>fs.readFileSync(f));
  for(const dir of ['media','projects'])fs.chmodSync(path.join(c.store,dir),0o700);
  const exports=fs.readdirSync(path.join(c.store,'exports'));
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='fixture-opaque-hist');
  await p.click('#cs-scopes-toggle');await p.select('#cs-scopes-mode','hist');
  await p.waitForFunction(()=>document.querySelector('#cs-scopes-summary').textContent==='빈 최고값: R 255 · G 255 · B 255');
  const browserBins=await p.evaluate(()=>{
   const canvas=document.createElement('canvas');canvas.width=180;canvas.height=100;
   const ctx=canvas.getContext('2d');ctx.imageSmoothingEnabled=false;
   ctx.drawImage(document.querySelector('#viewer-canvas'),0,0,180,100);
   const pixels=ctx.getImageData(0,0,180,100).data,counts=Array.from({length:3},()=>Array(256).fill(0));
   for(let i=0;i<pixels.length;i+=4)for(let ch=0;ch<3;ch++)counts[ch][pixels[i+ch]]++;
   return counts;
  });
  const result=JSON.parse(execFileSync(py,['-B','qa/test_mcp_histogram_bridge.py',c.store,id,asset.id],{
   env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:48000}));
  assert.deepEqual([result.timelineFrame,result.fps,result.sampleWidth,result.sampleHeight],[0,30,180,100]);
  const expected=Array(256).fill(0);expected[0]=6300;expected[255]=11700;
  assert.deepEqual(result.rgbCounts,[expected,expected,expected]);
  assert.deepEqual(result.rgbCounts,browserBins);
  assert.deepEqual(result.dominantRGB,[255,255,255]);
  const canvasPlot=await p.$eval('#cs-scopes-plot',node=>{
   const buf=node.getContext('2d').getImageData(500,30,2,2).data;
   return [...buf].some(v=>v>125);
  });
  assert.equal(canvasPlot,true);
  assert.deepEqual(originals.map(f=>fs.readFileSync(f)),sourceBefore);
  assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')),exports);
  assert.equal(fs.existsSync(path.join(c.store,'mcp-render-output')),false);
  assert.deepEqual(c.errors,[]);
  console.log('COL-09: actual Chrome native 180×100 and SDK scoped histogram agree for all 768 RGB bins and known 6300/11700 black/white patch counts.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
