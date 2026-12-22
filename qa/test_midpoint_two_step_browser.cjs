// Mac: CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_midpoint_two_step_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const source=path.join(c.store,'midpoint-speed.mp4'),audio=path.join(c.store,'tones.raw');
  const rate=48000,a=431,b=719,length=72;
  const samples=Buffer.alloc(length*1600*2);
  for(let i=0;i<samples.length/2;i++)samples.writeInt16LE(Math.round(11000*Math.sin(2*Math.PI*(i<51*1600?a:b)*i/rate)),i*2);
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
  const {asset}=await post('api/assets',bytes,'midpoint-speed.mp4');
  assert.deepEqual(asset.reverseSource,{fps:30,frames:72});
  const id='midpoint-speed', clip={id:'clip',kind:'video',trackId:'v',assetId:asset.id,start:3/30,sourceIn:6/30,duration:60/30,scale:.125};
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
   assert.equal(rows.length,63*160*3);
   const readFrame=f=>xs.reduce((acc,x,j)=>acc+((rows[(f*160+x-560)*3]>130?1:0)<<j),0);
   assert.deepEqual([readFrame(0),readFrame(1),readFrame(2)],[0,0,0]);
   return {file,frames:Array.from({length:60},(_,i)=>readFrame(i+3))};
  };
  const normal=await render();
  assert.deepEqual(normal.frames,Array.from({length:60},(_,i)=>i+6));
  await p.keyboard.press('Escape');
  const blocked=await p.evaluate(({clip,asset})=>{
   const plan=(c,a,neighbors=[])=>window.CutStudioRetime.plan(c,a,false,30,0,'two-step-midpoint',neighbors);
   return [plan({...clip,duration:58/30},asset).error,
    plan(clip,{...asset,reverseSource:{fps:25,frames:72}}).error,
    plan({...clip,motionKeys:[{}]},asset).error,
    plan({...clip,multicamGroup:{id:'other'}},asset).error,
    plan(clip,asset,[{start:1,duration:1}]).error];
  },{clip,asset});
  assert.deepEqual(blocked,['twoStepMidpointRange','twoStepMidpointRange','twoStepPlain','twoStepPlain','twoStepPlain']);
  await p.click('#clip-retime');await p.select('#clip-retime-mode','two-step-midpoint');
  assert.match(await p.$eval('#clip-retime-status',n=>n.textContent),/1\.5× \+ 0\.5×.*30 \+ 30.*6 → 51 → 66/);
  assert.equal(await p.$eval('#clip-retime-apply',n=>n.disabled),false);
  await p.click('#clip-retime-apply');await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
  await p.click('#undo');await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===1);
  await p.click('#redo');await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
  const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await saved;
  const disk=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  assert.deepEqual(disk.clips.map(c=>[c.start,c.sourceIn,c.duration,c.ratePercent]),[[3/30,6/30,30/30,150],[33/30,51/30,30/30,50]]);
  await p.reload({waitUntil:'networkidle0'});
  const edge=await p.$eval('.tl-ruler .tl-line',e=>{const r=e.getBoundingClientRect();return [r.left,r.top+r.height/2,Number(document.querySelector('#timeline-zoom').value)];});
  for(const [frame,want] of [[3,6],[4,7],[5,9],[14,22],[32,49],[33,51],[34,51],[35,52],[62,65]]){
   await p.mouse.click(edge[0]+frame*edge[2]/30,edge[1]);
   try{await p.waitForFunction((xs,want)=>{
    const ctx=document.querySelector('#viewer-canvas').getContext('2d');
    return xs.reduce((acc,x,i)=>acc+((ctx.getImageData(x,360,1,1).data[0]>130?1:0)<<i),0)===want;
   },{timeout:8000},xs,want);}catch(e){console.error(frame,want,await p.evaluate(xs=>xs.map(x=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(x,360,1,1).data[0]),xs));throw e;}
  }
  const result=await render(), file=result.file;
  const expected=Array.from({length:60},(_,i)=>i<30?6+Math.floor(1.5*i):51+Math.floor((i-30)/2));
  assert.deepEqual(result.frames,expected);
  assert.notDeepEqual(result.frames,normal.frames);
  const pcm=execFileSync(ff,['-v','error','-i',file,'-vn','-ac','1','-ar',String(rate),'-f','s16le','-']);
  const power=(t,f)=>{let x=0,y=0;for(let k=0;k<1000;k++){const s=pcm.readInt16LE((Math.round(t*rate)+k)*2),a=2*Math.PI*f*k/rate;x+=s*Math.cos(a);y+=s*Math.sin(a);}return Math.hypot(x,y);};
  const cut=33/30, toneBefore=[power(cut-.11,a),power(cut-.11,b)],toneAfter=[power(cut+.04,a),power(cut+.04,b)];
  assert.ok(toneBefore[0]>20*toneBefore[1]&&toneBefore[0]>100000);
  assert.ok(toneAfter[1]>20*toneAfter[0]&&toneAfter[1]>100000);
  const nearCut=Array.from({length:9},(_,i)=>{
   const offsetMs=(i-4)*10,start=cut+offsetMs/1000-.01;
   return [offsetMs,Math.round(power(start,a)),Math.round(power(start,b))];
  });
  assert.ok(nearCut[1][1]>8*nearCut[1][2]&&nearCut[7][2]>8*nearCut[7][1],JSON.stringify(nearCut));
  const nearEnd=[power(62/30-.030,a),power(62/30-.030,b)];
  assert.ok(nearEnd[1]>8*nearEnd[0]&&nearEnd[1]>100000);
  assert.deepEqual(Buffer.from(await (await fetch(c.info.replace(/\/$/,'')+asset.url)).arrayBuffer()),bytes);
  assert.deepEqual(c.errors,[]);
  console.log('MOT-09 midpoint 1.5× → 0.5×: all 60 decoded frame identities, tone boundary/pitch and source bytes; '+JSON.stringify({pivotSourceFrame:51,cut,toneBefore,toneAfter,nearCut,nearEnd}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
