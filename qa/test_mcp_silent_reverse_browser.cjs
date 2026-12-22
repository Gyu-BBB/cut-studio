'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe',sdk=process.env.CUT_STUDIO_MCP_PYTHON;
const w=160,h=90,n=18,sourceIn=7,timelineIn=3;
const run=(args,input)=>execFileSync(ff,['-v','error',...args],{input,maxBuffer:1024*1024,timeout:15000});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');assert.ok(sdk);
 const c=await launch(),p=c.page;
 try{
  const source=path.join(c.store,'reverse-generated.mp4'),input=Buffer.alloc(34*w*h*3,32);
  for(let frame=0;frame<34;frame++)for(let y=0;y<h;y++)for(let bit=0;bit<6;bit++){
   if(!(frame&(1<<bit)))continue;
   const off=(frame*w*h+y*w+10+20*bit)*3;input.fill(224,off,off+13*3);
  }
  run(['-f','rawvideo','-pixel_format','rgb24','-s','160x90','-r','30','-i','-','-c:v','libx264',
       '-pix_fmt','yuv420p','-threads','1',source],input);
  const post=async(endpoint,body,name)=>{
   const resp=await fetch(c.info+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
    body:name?body:JSON.stringify(body)});
   assert.ok(resp.ok,await resp.clone().text());return resp.json();
  };
  const sourceBytes=fs.readFileSync(source),{asset}=await post('api/assets',sourceBytes,'reverse-generated.mp4');
  assert.deepEqual(asset.reverseSource,{fps:30,frames:34});assert.equal(asset.hasAudio,false);
  const id='native-silent-reverse',manualId='native-manual-reverse',file=x=>path.join(c.store,'projects',x+'.cutstudio.json');
  await post('api/save',{id,name:id,version:1,width:1280,height:720,fps:30,tracks:[{id:'v',type:'visual',name:'Video'}],
   assets:[asset],clips:[{id:'clip',trackId:'v',assetId:asset.id,kind:'video',start:timelineIn/30,
   duration:n/30,sourceIn:sourceIn/30,scale:.125}]});
  const before=fs.readFileSync(file(id)),initial=JSON.parse(before);
  fs.chmodSync(path.join(c.store,'projects'),0o700);
  const receipt=JSON.parse(execFileSync(sdk,['-B','qa/test_mcp_silent_reverse.py',c.store],
   {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:16000}));
  assert.equal(receipt.filesVerified,false);
  assert.equal(receipt.audioPolicy,'silent');
  assert.deepEqual([receipt.timelineInFrame,receipt.timelineOutFrameExclusive,receipt.sourceInFrame,
   receipt.sourceOutFrameExclusive,receipt.firstDisplayedSourceFrame,receipt.lastDisplayedSourceFrame],[3,21,7,25,24,7]);
  const copy=JSON.parse(fs.readFileSync(file(receipt.projectId)));
  assert.deepEqual(copy,{...initial,id:receipt.projectId,clips:[{...initial.clips[0],reverseVideo:true}]});
  await post('api/save',{...initial,id:manualId});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(id){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip');await p.$eval('.tl-clip',node=>node.focus());await p.keyboard.press('Enter');
  }
  await open(manualId);
  await p.click('#clip-retime');await p.select('#clip-retime-mode','reverse');
  await p.waitForFunction(()=>!document.querySelector('#clip-retime-apply').disabled);
  await p.click('#clip-retime-apply');
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
  await p.click('#project-save');await save;
  assert.deepEqual(JSON.parse(fs.readFileSync(file(manualId))),{...copy,id:manualId});
  const expected=Array.from({length:n},(_,j)=>sourceIn+n-1-j);
  const xs=Array.from({length:6},(_,j)=>576+20*j);
  async function browserExport(id){
   await open(id);
   await p.click('#clip-retime');assert.equal(await p.$eval('#clip-retime-mode',e=>e.value),'reverse');
   await p.click('#clip-retime-close');
   const ruler=await p.$eval('.tl-ruler .tl-line',e=>{const r=e.getBoundingClientRect();
    return [r.left,r.top+r.height/2,Number(document.querySelector('#timeline-zoom').value)];});
   for(const j of [0,4,9,14,17]){
    await p.mouse.click(ruler[0]+(j+timelineIn)*ruler[2]/30,ruler[1]);
    await p.waitForFunction((xs,want)=>{
     const ctx=document.querySelector('#viewer-canvas').getContext('2d');
     return xs.reduce((acc,x,bit)=>acc+((ctx.getImageData(x,360,1,1).data[0]>130?1:0)<<bit),0)===want;
    },{timeout:8000},xs,expected[j]);
   }
   const prior=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(prior=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==prior;},{timeout:25000},prior);
   return path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  }
  const outputs=[await browserExport(manualId),await browserExport(receipt.projectId)];
  const hash=out=>run(['-i',out,'-an','-pix_fmt','rgb24','-threads','1','-c:v','rawvideo','-f','framehash','-']);
  assert.deepEqual(hash(outputs[0]),hash(outputs[1]));
  for(const out of outputs){
   const rows=run(['-i',out,'-vf','format=rgb24,crop=160:1:560:360','-threads','1','-f','rawvideo','-']);
   assert.equal(rows.length,(n+timelineIn)*160*3);
   const decoded=Array.from({length:n},(_,j)=>xs.reduce((acc,x,bit)=>acc+((rows[((j+timelineIn)*160+x-560)*3]>130?1:0)<<bit),0));
   assert.deepEqual(decoded,expected);
   const meta=JSON.parse(execFileSync(probe,['-v','error','-select_streams','v:0','-show_frames',
    '-show_entries','frame=best_effort_timestamp_time','-of','json',out],{encoding:'utf8'}));
   assert.deepEqual(meta.frames.map(f=>Math.round(Number(f.best_effort_timestamp_time)*30)),Array.from({length:n+timelineIn},(_,i)=>i));
   const pcm=run(['-i',out,'-vn','-f','s16le','-']);assert.ok(pcm.length>1000&&pcm.every(v=>v===0));
  }
  assert.deepEqual(fs.readFileSync(file(id)),before);
  assert.deepEqual(fs.readFileSync(path.join(c.store,'media',asset.id+'.mp4')),sourceBytes);
  assert.deepEqual(c.errors,[]);
  console.log('Native inspector and approved silent reverse agree on decoded RGB, PTS, silent PCM and exact source order:',expected);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
