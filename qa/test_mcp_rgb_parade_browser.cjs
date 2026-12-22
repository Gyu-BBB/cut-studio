'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const ff='/opt/homebrew/bin/ffmpeg';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page,id='fixture-rgb-parade';
 try{
  const input=path.join(c.store,'source-proof.mp4');
  execFileSync(ff,['-nostdin','-v','error','-f','lavfi','-i',
   'color=0xcc0000:s=1280x720:r=30:d=1.2,drawbox=x=320:y=0:w=320:h=ih:color=0x00dc00:t=fill,drawbox=x=640:y=0:w=320:h=ih:color=0x0000cc:t=fill,drawbox=x=960:y=0:w=320:h=ih:color=white:t=fill,scale=in_color_matrix=bt601:out_color_matrix=bt709:flags=accurate_rnd',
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
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='fixture-rgb-parade');
  await p.click('#cs-scopes-toggle');await p.select('#cs-scopes-mode','rgb');
  await p.waitForFunction(()=>document.querySelector('#cs-scopes-summary').textContent.match(/상위 1% (9[0-9]|100)%/),{timeout:9000});
  assert.equal(await p.$eval('#cs-scopes-plot',node=>node.getAttribute('aria-label')),'RGB 퍼레이드');
  const browser=await p.evaluate(()=>{
   const canvas=document.createElement('canvas');canvas.width=180;canvas.height=100;
   const ctx=canvas.getContext('2d');ctx.imageSmoothingEnabled=true;
   ctx.drawImage(document.querySelector('#viewer-canvas'),0,0,180,100);
   const pixels=ctx.getImageData(0,0,180,100).data;
   const counts=Array.from({length:3},()=>Array.from({length:58},()=>Array(64).fill(0)));
   for(let i=0;i<pixels.length;i+=4){
    const col=Math.floor((i/4%180)*58/180);
    for(let c=0;c<3;c++)counts[c][col][Math.round(pixels[i+c]*63/255)]++;
   }
   return counts.map(ch=>ch.map(column=>column.map((count,level)=>[level,count]).filter(x=>x[1])));
  });
  const data=JSON.parse(execFileSync(py,['-B','qa/test_mcp_rgb_parade_bridge.py',c.store,id,asset.id],{
   env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:48000}));
  const measured=[data.redColumns,data.greenColumns,data.blueColumns];
  const bandLevels=[[50,0,0],[0,54,0],[0,0,50],[63,63,63]];
  const expected=Array.from({length:3},()=>Array.from({length:58},()=>Array(64).fill(0)));
  for(let x=0;x<180;x++)for(let chan=0;chan<3;chan++){
   const col=Math.floor(x*58/180);
   expected[chan][col][bandLevels[Math.floor(x/45)][chan]]+=100;
  }
  const expectedPacked=expected.map(ch=>ch.map(col=>col.map((count,level)=>[level,count]).filter(x=>x[1])));
  assert.deepEqual([data.timelineFrame,data.fps,data.sampleWidth,data.sampleHeight,data.columnsPerChannel,data.levelCount],[0,30,180,100,58,64]);
  assert.deepEqual(measured,browser);
  assert.deepEqual(measured,expectedPacked);
  const plotted=await p.$eval('#cs-scopes-plot',node=>{
   const ctx=node.getContext('2d');
   return [[5,50,0],[20,54,1],[35,50,2],[49,63,0],[49,63,1],[49,63,2]].map(([col,level,c])=>{
    const x=Math.round(35+(col+c*58)*467/174),y=Math.round(111-level*100/63);
    const area=ctx.getImageData(x-1,y-1,3,3).data;
    return Array.from({length:9},(_,i)=>i*4).some(i=>area[i+c]>125&&area[i+c]>area[i+(c+1)%3]+30);
   });
  });
  assert.deepEqual(plotted,[true,true,true,true,true,true]);
  assert.deepEqual(originals.map(f=>fs.readFileSync(f)),sourceBefore);
  assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')),exports);
  assert.equal(fs.existsSync(path.join(c.store,'mcp-render-output')),false);
  assert.deepEqual(c.errors,[]);
  console.log('COL-05: actual Chrome parade and SDK match all channel densities on independently expected Rec.709 colored bars.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
