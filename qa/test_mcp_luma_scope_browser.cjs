'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const ff='/opt/homebrew/bin/ffmpeg';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page,id='fixture-opaque-luma';
 try{
  const input=path.join(c.store,'source-proof.mp4');
  execFileSync(ff,['-nostdin','-v','error','-f','lavfi','-i',
   'color=red:s=1280x720:r=30:d=1.2,drawbox=x=320:y=0:w=320:h=ih:color=0x00dc00:t=fill,drawbox=x=640:y=0:w=320:h=ih:color=blue:t=fill,drawbox=x=960:y=0:w=320:h=ih:color=white:t=fill,scale=in_color_matrix=bt601:out_color_matrix=bt709:flags=accurate_rnd',
   '-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709','-c:v','libx264','-threads','1','-preset','ultrafast','-qp','0','-pix_fmt','yuv420p','-an',input]);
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
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='fixture-opaque-luma');
  await p.click('#cs-scopes-toggle');await p.select('#cs-scopes-mode','luma');
  await p.waitForFunction(()=>document.querySelector('#cs-scopes-summary').textContent.match(/상위 1% (9[0-9]|100)%/),{timeout:9000});
  const browserSummary=await p.$eval('#cs-scopes-summary',n=>n.textContent);
  const browserBins=await p.evaluate(()=>{
   const canvas=document.createElement('canvas');canvas.width=180;canvas.height=100;
   const ctx=canvas.getContext('2d');ctx.imageSmoothingEnabled=true;
   ctx.drawImage(document.querySelector('#viewer-canvas'),0,0,180,100);
   const pixels=ctx.getImageData(0,0,180,100).data,counts=Array.from({length:180},()=>Array(64).fill(0));
   for(let i=0;i<pixels.length;i+=4){
    const level=Math.round(Math.round(.2126*pixels[i]+.7152*pixels[i+1]+.0722*pixels[i+2])*63/255);
    counts[(i/4)%180][level]++;
   }
   return counts.map(column=>column.map((count,level)=>[level,count]).filter(x=>x[1]));
  });
  const result=JSON.parse(execFileSync(py,['-B','qa/test_mcp_luma_scope_bridge.py',c.store,id,asset.id],{
   env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:48000}));
  assert.deepEqual([result.timelineFrame,result.fps,result.sampleWidth,result.sampleHeight,result.levelCount],[0,30,180,100,64]);
  const expected=Array.from({length:180},(_,i)=>[[[13,39,4,63][Math.floor(i/45)],100]]);
  assert.deepEqual(result.waveformColumns.map(col=>col.reduce((a,b)=>a[1]>=b[1]?a:b)[0]),
    expected.map(col=>col[0][0]));
  assert.deepEqual(result.waveformColumns,browserBins);
  assert.deepEqual([result.p1Percent,result.p99Percent],[7,99]);
  assert.equal(browserSummary,'휘도 분포: 하위 1% '+result.p1Percent+'%, 상위 1% '+result.p99Percent+'%');
  const plotted=await p.$eval('#cs-scopes-plot',node=>{
   const ctx=node.getContext('2d');
   return [[20,13],[65,39],[110,4],[155,63]].map(([col,level])=>{
    const x=Math.round(35+col*467/180),y=Math.round(111-level*100/63);
    const area=ctx.getImageData(x-1,y-1,3,3).data;
    return Array.from({length:9},(_,i)=>i*4).some(i=>area[i+1]>125&&area[i+2]>150);
   });
  });
  assert.deepEqual(plotted,[true,true,true,true]);
  assert.deepEqual(originals.map(f=>fs.readFileSync(f)),sourceBefore);
  assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')),exports);
  assert.equal(fs.existsSync(path.join(c.store,'mcp-render-output')),false);
  assert.deepEqual(c.errors,[]);
  console.log('COL-04: actual Chrome scope and SDK agree, 180 columns × 64 luminance levels on four independent bar intensities, P1=7%, P99=99%.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
