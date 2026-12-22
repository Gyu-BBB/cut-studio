// Mac: CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_linear_speed_curve_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const mode=process.argv[2]??'linear-150-50';
const start=mode==='linear-50-150'?50:mode==='linear-150-50'?150:Number(mode.match(/^linear-custom-(\d+)$/)?.[1]);
assert.ok(Number.isInteger(start)&&start>=25&&start<=175&&start!==100);
const custom=mode.startsWith('linear-custom-');
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const source=path.join(c.store,'speed-curve.mp4'),audio=path.join(c.store,'tones.raw');
  const rate=48000,a=431,b=719,length=112;
  const samples=Buffer.alloc(length*1600*2);
  for(let i=0;i<samples.length/2;i++)samples.writeInt16LE(Math.round(11000*Math.sin(2*Math.PI*(i<80*1600?a:b)*i/rate)),i*2);
  fs.writeFileSync(audio,samples);
  const w=160,h=90,input=Buffer.alloc(length*w*h*3,32);
  for(let i=0;i<length;i++)for(let y=0;y<h;y++)for(let j=0;j<7;j++){
   if(!(i&(1<<j)))continue;
   const off=(i*w*h+y*w+10+20*j)*3;input.fill(224,off,off+13*3);
  }
  execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgb24','-s','160x90','-r','30','-i','-',
     '-f','s16le','-ar',String(rate),'-ac','1','-i',audio,'-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-threads','1',source],{input});
  const post=async(route,body,file)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const bytes=fs.readFileSync(source);
  const {asset}=await post('api/assets',bytes,'speed-curve.mp4');
  assert.deepEqual(asset.reverseSource,{fps:30,frames:112});
  const id='speed-curve', clip={id:'clip',kind:'video',trackId:'v',assetId:asset.id,start:3/30,sourceIn:37/30,duration:61/30,scale:.125};
  await post('api/save',{version:1,id,name:id,width:1280,height:720,fps:30,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],clips:[clip]});
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForSelector('.tl-clip');await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');
  const xs=Array.from({length:7},(_,j)=>576+20*j);
  const render=async()=>{
   const before=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==old;},{timeout:50000},before);
   const file=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   const rows=execFileSync(ff,['-v','error','-i',file,'-vf','format=rgb24,crop=160:1:560:360','-threads','1','-f','rawvideo','-']);
   assert.equal(rows.length,64*160*3);
   const readFrame=f=>xs.reduce((acc,x,j)=>acc+((rows[(f*160+x-560)*3]>130?1:0)<<j),0);
   assert.deepEqual([readFrame(0),readFrame(1),readFrame(2)],[0,0,0]);
   return {file,frames:Array.from({length:61},(_,i)=>readFrame(i+3))};
  };
  const normal=await render();
  assert.deepEqual(normal.frames,Array.from({length:61},(_,i)=>i+37));
  await p.keyboard.press('Escape');
  const blocked=await p.evaluate(({clip,asset})=>{
   const plan=(c,a)=>window.CutStudioRetime.plan(c,a,false,30,0,'linear-150-50');
   return [plan({...clip,duration:91/30},asset).error,
    plan(clip,{...asset,reverseSource:{fps:25,frames:112}}).error,
    plan({...clip,motionKeys:[{}]},asset).error,
    plan({...clip,maskShape:'ellipse'},asset).error,
    plan({...clip,transition:{kind:'dissolve'}},asset).error];
  },{clip,asset});
  assert.deepEqual(blocked,['curveLimit','curveLimit','curveConflict','curveConflict','curveConflict']);
  await p.click('#clip-retime');await p.select('#clip-retime-mode',custom?'linear-custom':mode);
  const setRate=async n=>p.$eval('#clip-curve-custom-start',(e,n)=>{
   e.value=String(n);e.dispatchEvent(new Event('input',{bubbles:true}));
  },n);
  if(custom){
   for(const bad of [24,100,176,75.5]){
    await setRate(bad);
    assert.ok(await p.$eval('#clip-retime-apply',e=>e.disabled));
   }
   await setRate(start);
   assert.match(await p.$eval('#clip-retime-status',e=>e.textContent),new RegExp(start+'% → '+(200-start)+'%'));
  }
  assert.match(await p.$eval('#clip-retime-status',n=>n.textContent),/37 → 98/);
  assert.equal(await p.$eval('#clip-retime-apply',n=>n.disabled),false);
  await p.click('#clip-retime-apply');
  const curveLabel=()=>p.waitForFunction(()=>document.querySelector('.tl-clip')?.textContent.includes('속도 곡선'));
  await curveLabel();
  await p.click('#undo');await p.waitForFunction(()=>!document.querySelector('.tl-clip')?.textContent.includes('속도 곡선'));
  await p.click('#redo');await curveLabel();
  const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await saved;
  const disk=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  assert.deepEqual(disk.clips.map(c=>[c.id,c.start,c.sourceIn,c.duration,c.speedCurve]),[['clip',3/30,37/30,61/30,mode]]);
  await p.reload({waitUntil:'networkidle0'});
  if(custom){
   await p.waitForSelector('.tl-clip');await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');
   await p.click('#clip-retime');
   assert.equal(await p.$eval('#clip-retime-mode',e=>e.value),'linear-custom');
   assert.equal(await p.$eval('#clip-curve-custom-start',e=>e.valueAsNumber),start);
   await p.click('#clip-retime-close');
  }
  const edge=await p.$eval('.tl-ruler .tl-line',e=>{const r=e.getBoundingClientRect();return [r.left,r.top+r.height/2,Number(document.querySelector('#timeline-zoom').value)];});
  // Independent rational reference: integral of the selected linear
  // speed envelope. No use of the shipping planner to calculate expectations.
  const N=61, expected=Array.from({length:N},(_,j)=>37+Math.floor((start*N*j+(100-start)*j*j)/(100*N)));
  for(const i of [0,1,2,6,9,14,30,40,49,59,60]){
   const frame=i+3,want=expected[i];
   await p.mouse.click(edge[0]+frame*edge[2]/30,edge[1]);
   try{await p.waitForFunction((xs,want)=>{
    const ctx=document.querySelector('#viewer-canvas').getContext('2d');
    return xs.reduce((acc,x,i)=>acc+((ctx.getImageData(x,360,1,1).data[0]>130?1:0)<<i),0)===want;
   },{timeout:8000},xs,want);}catch(e){console.error(frame,want,await p.evaluate(xs=>xs.map(x=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(x,360,1,1).data[0]),xs));throw e;}
  }

  const result=await render(), file=result.file;
  assert.deepEqual(result.frames,expected);
  assert.notDeepEqual(result.frames,normal.frames);
  const audioPeak=file=>{
   const pcm=execFileSync(ff,['-v','error','-i',file,'-vn','-ac','1','-ar',String(rate),'-f','s16le','-']);
   let peak=0;for(let i=0;i+1<pcm.length;i+=2)peak=Math.max(peak,Math.abs(pcm.readInt16LE(i)));
   return peak;
  };
  const peaks=[audioPeak(normal.file),audioPeak(file)];
  assert.ok(peaks[0]>3000&&peaks[1]===0,JSON.stringify(peaks));
  const illegal=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
    body:JSON.stringify({...disk,clips:[{...disk.clips[0],speedCurve:'script()'}]})});
  assert.equal(illegal.status,400);
  const exchange=await post('api/exchange/preflight',{format:'fcpxml',project:disk});
  assert.equal(exchange.status,'blocked');
  assert.match(exchange.issue,/속도·정지 프레임/);
  assert.deepEqual(JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'))),disk);
  assert.deepEqual(Buffer.from(await (await fetch(c.info.replace(/\/$/,'')+asset.url)).arrayBuffer()),bytes);
  assert.deepEqual(c.errors,[]);
  console.log('MOT-09 continuous linear '+mode+':',JSON.stringify({frames:result.frames.length,sourceFirst:37,sourceOut:98,peaks,sample:[expected[0],expected[15],expected[30],expected[45],expected[60]]}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
