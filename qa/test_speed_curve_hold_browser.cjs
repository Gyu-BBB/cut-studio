// Mac: CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_speed_curve_hold_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const mode=process.argv[2]??'linear-150-50';
assert.ok(['linear-50-150','linear-150-50'].includes(mode));
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const source=path.join(c.store,'curve-hold.mp4'),audio=path.join(c.store,'tones.raw');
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
  const {asset}=await post('api/assets',bytes,'curve-hold.mp4');
  assert.deepEqual(asset.reverseSource,{fps:30,frames:112});
  const id='curve-hold', clip={id:'clip',kind:'video',trackId:'v',assetId:asset.id,start:3/30,sourceIn:37/30,duration:61/30,scale:.125};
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
  await p.click('#clip-retime');await p.select('#clip-retime-mode',mode);
  await p.click('#clip-retime-apply');
  const label=text=>p.waitForFunction(text=>document.querySelector('.tl-clip')?.textContent.includes(text),{},text);
  await label('속도 곡선');
  const withoutHold=await render();await p.keyboard.press('Escape');
  const p0=19,H=5,N=61;
  const ruler=async()=>p.$eval('.tl-ruler .tl-line',e=>{const r=e.getBoundingClientRect();return [r.left,r.top+r.height/2,Number(document.querySelector('#timeline-zoom').value)];});
  const seek=async i=>{const edge=await ruler();await p.mouse.click(edge[0]+(i+3)*edge[2]/30,edge[1]);};
  await seek(p0);
  const blocked=await p.evaluate(({clip,asset})=>{
   const plan=(c,h)=>window.CutStudioRetime.plan(c,asset,false,30,0,'curve-hold',[],null,h).error;
   return [plan(clip,{frame:0,frames:5}),plan(clip,{frame:50,frames:5}),plan(clip,{frame:19,frames:13}),
    plan({...clip,frameInterpolation:'motion',ratePercent:50},{frame:19,frames:5}),
    plan({...clip,maskShape:'ellipse',maskKeys:[{t:0,x:.5,y:.5},{t:1,x:.6,y:.5}]},{frame:19,frames:5})];
  },{clip,asset});
  assert.deepEqual(blocked,['curveHoldLimit','curveHoldLimit','curveHoldLimit','halfMotionConflict','curveHoldMask']);
  await p.click('#clip-retime');await p.select('#clip-retime-mode','curve-hold');
  assert.equal(await p.$eval('#clip-curve-hold-position',n=>n.value),'19');
  const set=async(id,n)=>p.$eval(id,(el,n)=>{el.value=String(n);el.dispatchEvent(new Event('input',{bubbles:true}));},n);
  await set('#clip-curve-hold-frames',13);
  assert.equal(await p.$eval('#clip-retime-apply',n=>n.disabled),true);
  await set('#clip-curve-hold-frames',H);
  assert.equal(await p.$eval('#clip-retime-apply',n=>n.disabled),false);
  assert.match(await p.$eval('#clip-retime-status',n=>n.textContent),new RegExp((mode==='linear-50-150'?49:62)+'.*5.*37 → 98'));
  await p.click('#clip-retime-apply');await label('속도 곡선 + 정지');
  await p.click('#undo');await p.waitForFunction(()=>!document.querySelector('.tl-clip')?.textContent.includes('속도 곡선 + 정지'));
  await p.click('#redo');await label('속도 곡선 + 정지');
  const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await saved;
  const disk=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  assert.deepEqual(disk.clips.map(c=>[c.id,c.start,c.sourceIn,c.duration,c.speedCurve,c.curveHold]),[['clip',3/30,37/30,61/30,mode,{frame:p0,frames:H}]]);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForSelector('.tl-clip[data-clip-id="clip"]');
  await p.$eval('.tl-clip[data-clip-id="clip"]',el=>el.focus());await p.keyboard.press('Enter');
  await p.click('#clip-retime');
  assert.equal(await p.$eval('#clip-retime-mode',n=>n.value),'curve-hold');
  assert.equal(await p.$eval('#clip-curve-hold-position',n=>n.value),'19');
  assert.equal(await p.$eval('#clip-curve-hold-frames',n=>n.value),'5');
  await p.click('#clip-retime-close');
  const F=j=>mode==='linear-50-150'?.5*j+j*j/(2*N):1.5*j-j*j/(2*N);
  const expected=Array.from({length:N},(_,j)=>{
   const u=j<=p0?j:p0+Math.max(0,j-p0-H)*(N-p0)/(N-p0-H);
   return 37+Math.floor(F(u)+1e-8);
  });
  for(const i of [0,1,10,18,19,20,21,22,23,24,25,26,40,59,60]){
   const frame=i+3,want=expected[i];
   await seek(i);
   try{await p.waitForFunction((xs,want)=>{
    const ctx=document.querySelector('#viewer-canvas').getContext('2d');
    return xs.reduce((acc,x,i)=>acc+((ctx.getImageData(x,360,1,1).data[0]>130?1:0)<<i),0)===want;
   },{timeout:8000},xs,want);}catch(e){console.error(frame,want,await p.evaluate(xs=>xs.map(x=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(x,360,1,1).data[0]),xs));throw e;}
  }

  const result=await render(), file=result.file;
  assert.deepEqual(result.frames,expected);
  assert.deepEqual(result.frames.slice(0,p0+1),withoutHold.frames.slice(0,p0+1));
  assert.deepEqual(result.frames.slice(p0,p0+H+1),Array(H+1).fill(37+Math.floor(F(p0))));
  assert.equal(result.frames[p0+H+1],expected[p0+H+1]);
  assert.equal(result.frames[0],37);assert.equal(result.frames.at(-1),expected.at(-1));
  assert.notDeepEqual(result.frames,withoutHold.frames);
  const pcm=execFileSync(ff,['-v','error','-i',file,'-vn','-ac','1','-ar',String(rate),'-f','s16le','-']);
  assert.equal(pcm.some(x=>x),false);
  const illegal=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
    body:JSON.stringify({...disk,clips:[{...disk.clips[0],curveHold:{frame:60,frames:12}}]})});
  assert.equal(illegal.status,400);
  const exchange=await post('api/exchange/preflight',{format:'fcpxml',project:disk});
  assert.equal(exchange.status,'blocked');
  assert.match(exchange.issue,/속도·정지 프레임/);
  assert.deepEqual(JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'))),disk);
  assert.deepEqual(Buffer.from(await (await fetch(c.info.replace(/\/$/,'')+asset.url)).arrayBuffer()),bytes);
  await p.keyboard.press('Escape');
  await p.click('#clip-retime');await p.select('#clip-retime-mode',mode);
  assert.equal(await p.$eval('#clip-retime-apply',n=>n.disabled),false);
  await p.click('#clip-retime-apply');
  await p.waitForFunction(()=>!document.querySelector('.tl-clip')?.textContent.includes('속도 곡선 + 정지'));
  const cleared=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await cleared;
  const removed=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  assert.equal(removed.clips[0].speedCurve,mode);
  assert.equal(removed.clips[0].curveHold,undefined);
  assert.deepEqual(c.errors,[]);
  console.log('MOT-09 native held section:',JSON.stringify({frames:N,hold:result.frames.slice(18,27),first:result.frames[0],last:result.frames.at(-1),silentPcmBytes:pcm.length}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
