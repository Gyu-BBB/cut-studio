'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const prores=process.argv.includes('--prores');
const fmt=prores?'prores422':'mp4', audioMode=prores?'s24le':'s16le';
function validateStreamFile(file,expectedFrames){
 const [video,audio]=JSON.parse(execFileSync(ff.replace(/ffmpeg$/,'ffprobe'),['-v','error','-show_streams','-of','json',file])).streams;
 assert.equal(video.avg_frame_rate,'30/1');assert.equal(+video.nb_frames,expectedFrames);
 assert.equal(video.codec_name,prores?'prores':'h264');assert.equal(audio.codec_name,prores?'pcm_s24le':'aac');
 if(prores){assert.equal(video.pix_fmt,'yuv422p10le');assert.equal(video.profile,'Standard');assert.equal(audio.channels,2);}
 assert.ok(Math.abs(+audio.duration-expectedFrames/fps)<.002,[audio.duration,expectedFrames].join(':'));
}
function readAudio(file){
 const args=prores?[]:['-ac','1','-ar','48000'];
 return execFileSync(ff,['-v','error','-i',file,'-vn',...args,'-f',audioMode,'-']);
}
const w=160,h=90,fps=30,src=37,sourceSpan=20,cut=12,n=40,at=3;
const near=(a,b,t=2)=>assert.ok(Math.abs(a-b)<=t,JSON.stringify({a,b,t}));
function rgbClose(a,b,t=5){for(let i=0;i<3;i++)near(a[i],b[i],t);}
function position(row){
 const hits=[];
 for(let i=0;i<w;i++)if(row[i*3]>82&&row[i*3+1]>82&&row[i*3+2]>82)hits.push(i);
 return hits.length>8?(hits[0]+hits.at(-1))/2:null;
}
(async()=>{
 process.env.CUT_STUDIO_QA_LOOPBACK_ONLY='1';
 const c=await launch(),p=c.page;
 try{
  const file=path.join(c.store,'moving-edges.mp4'),frames=66;
  const input=Buffer.alloc(frames*w*h*3);
  for(let i=0;i<frames;i++)for(let y=0;y<h;y++)for(let x=0;x<w;x++){
   const f=i-src, j=x-(12+f*6);
   const marker=j>=0&&j<28&&30<=y&&y<58;
   const pix=f<0?[5,20,220]:f>=sourceSpan?[235,5,235]:
    f>=cut?[20,130+10*(f-cut),50]:Array(3).fill(marker?((j/4|0)+(y/4|0))%2?240:125:25);
   const off=((i*h+y)*w+x)*3;
   input[off]=pix[0];input[off+1]=pix[1];input[off+2]=pix[2];
  }
  execFileSync(ff,['-v','error','-f','rawvideo','-pix_fmt','rgb24','-s','160x90','-r','30','-i','-',
   '-f','lavfi','-i','sine=f=431:sample_rate=48000','-shortest','-c:a','aac','-c:v','libx264','-preset','ultrafast','-crf','13','-pix_fmt','yuv420p','-threads','1',file],{input});
  const bytes=fs.readFileSync(file);
  const post=async(route,body,filename)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},
    body:filename?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const {asset}=await post('api/assets',bytes,'moving-edges.mp4');
  assert.deepEqual(asset.reverseSource,{fps,frames});
  const id='half-motion',clip={id:'clip',kind:'video',trackId:'v',assetId:asset.id,start:at/fps,sourceIn:src/fps,duration:n/fps,scale:.125,ratePercent:50};
  await post('api/save',{version:1,id,name:id,width:1280,height:720,fps,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],clips:[clip]});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const selectClip=async()=>{
   await p.$eval('.tl-clip[data-clip-id="clip"]',el=>el.focus());
   await p.keyboard.press('Enter');
  };
  async function reload(){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});await selectClip();
  }
  await reload();
  await p.click('#export-format-open');
  await p.click('#export-format-form [value='+fmt+']');
  await p.click('#export-format-form button[type=submit]');
  const guards=await p.evaluate(({c,a})=>{
   const plan=(clip,asset,mode)=>window.CutStudioRetime.plan(clip,asset,false,30,0,mode);
   return [plan({...c,duration:39/30},a,'half-motion').error,
    plan(c,{...a,reverseSource:{fps:25,frames:66}},'half-motion').error,
    plan({...c,maskShape:'rectangle'},a,'half-motion').error,
    plan({...c,frameInterpolation:'motion'},a,'reverse').error,
    plan({...c,frameInterpolation:'motion'},a,'linear-150-50').error,
    plan({...c,frameInterpolation:'motion'},a,'50').percent,
    plan({...c,frameInterpolation:'motion'},{...a,duration:a.reverseSource.frames/30},'100').error,
    plan({...c,sourceIn:6/30,frameInterpolation:'motion'},a,'100').percent];
  },{c:clip,a:asset});
  assert.deepEqual(guards,['halfMotionLimit','halfMotionLimit','halfMotionLimit','halfMotionConflict','halfMotionConflict',50,'available',100]);
  const exportRows=async()=>{
   const before=await p.$eval('#export-link',el=>el.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const el=document.querySelector('#export-link');return !el.hidden&&el.getAttribute('href')!==old;},{timeout:45000},before);
   const out=path.join(c.store,'exports',await p.$eval('#export-link',el=>el.download));
   validateStreamFile(out,n+at);
   const pixels=execFileSync(ff,['-v','error','-i',out,'-vf','format=rgb24,crop=160:1:560:360','-threads','1','-f','rawvideo','-']);
   assert.equal(pixels.length,(n+at)*w*3);
   const rows=Array.from({length:n+at},(_,i)=>pixels.subarray(i*w*3,(i+1)*w*3));
   for(const row of rows.slice(0,at))rgbClose([...row.subarray(0,3)],[0,0,0]);
   const pcm=readAudio(out);
   await p.keyboard.press('Escape');
   return {rows:rows.slice(at),pcm};
  };
  const plain=await exportRows();
  await p.click('#clip-retime');await p.select('#clip-retime-mode','half-motion');
  await p.waitForFunction(()=>!document.querySelector('#clip-retime-apply').disabled);
  assert.match(await p.$eval('#clip-retime-dialog p:nth-of-type(2)',n=>n.textContent),/미리보기.*H\.264 MP4.*ProRes 422 MOV/);
  await p.click('#clip-retime-apply');
  const shown=()=>p.waitForFunction(()=>document.querySelector('.tl-clip')?.textContent.includes('모션 보간'));
  await shown();
  await p.click('#undo');await p.waitForFunction(()=>!document.querySelector('.tl-clip')?.textContent.includes('모션 보간'));
  await p.click('#redo');await shown();
  const saving=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await saving;
  const json=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  assert.deepEqual(json.clips.map(x=>[x.start,x.sourceIn,x.duration,x.ratePercent,x.frameInterpolation]),[[at/fps,src/fps,n/fps,50,'motion']]);
  await reload();await shown();
  const ruler=await p.$eval('.tl-ruler .tl-line',e=>{const r=e.getBoundingClientRect();return [r.left,r.top+r.height/2,Number(document.querySelector('#timeline-zoom').value)];});
  await p.mouse.click(ruler[0]+(at+7)*ruler[2]/fps,ruler[1]); // anchored at source local frame 3 in nearest preview
  const row=await p.waitForFunction(()=>{
   const data=document.querySelector('#viewer-canvas').getContext('2d').getImageData(560,360,160,1).data,hits=[];
   for(let i=0;i<160;i++)if(data[4*i]>82&&data[4*i+1]>82&&data[4*i+2]>82)hits.push(i);
   const center=hits.length?(hits[0]+hits.at(-1))/2:0;
   return Math.abs(center-43.5)<=1?center:false;
  });
  const previewOdd=await row.jsonValue();near(previewOdd,43.5,1);
  const out=await exportRows();
  assert.deepEqual(out.pcm,plain.pcm);
  assert.ok(out.pcm.some(x=>x));
  if(prores)assert.equal(out.pcm.length,(n+at)*1600*6);
  const atColor=row=>[...row.subarray(5*3,6*3)];
  for(let j=0;j<cut;j++){
   const frame=j*2;
   near(position(out.rows[frame]),12+j*6+13.5);
   near(position(out.rows[frame]),position(plain.rows[frame]));
   if(j<cut-2){
    const a=position(plain.rows[frame+1]),b=position(out.rows[frame+1]);
    near(a,12+j*6+13.5);
    near(b,15+j*6+13.5,1);
    assert.ok(b-a>=2,JSON.stringify({j,a,b}));
   }
  }
  for(let j=cut;j<sourceSpan;j++)rgbClose(atColor(out.rows[j*2]),atColor(plain.rows[j*2]));
  const lastBefore=atColor(out.rows[2*cut-2]),cutMid=atColor(out.rows[2*cut-1]),firstAfter=atColor(out.rows[2*cut]);
  rgbClose(cutMid,lastBefore);assert.ok(firstAfter[1]-cutMid[1]>60);
  rgbClose(atColor(out.rows[0]),atColor(plain.rows[0]));
  rgbClose(atColor(out.rows[n-1]),atColor(plain.rows[n-1]));
  rgbClose(atColor(out.rows[n-1]),atColor(out.rows[n-2]));
  assert.ok(atColor(out.rows[0])[2]<60&&atColor(out.rows[n-1])[2]<100); // neither adjacent out-of-range blue or magenta
  async function exportSpan(inFrame,outFrame,motion){
   const span=outFrame-inFrame;
   const snapshot={...json,clips:json.clips.map(c=>{
     const cloned={...c};if(!motion)delete cloned.frameInterpolation;return cloned;
   }),exportRange:{in:inFrame/fps,out:outFrame/fps}};
   await post('api/save',snapshot);await reload();
   const before=await p.$eval('#export-link',el=>el.getAttribute('href'));
   await p.click('#sequence-marks');
   const [response]=await Promise.all([
    p.waitForResponse(r=>new URL(r.url()).pathname==='/api/render-range'&&r.request().method()==='POST'),
    p.click('#range-export')
   ]);
   assert.equal(response.status(),202,await response.text());
   await p.waitForFunction(old=>{const el=document.querySelector('#export-link');return !el.hidden&&el.getAttribute('href')!==old;},{timeout:45000},before);
   const file=path.join(c.store,'exports',await p.$eval('#export-link',el=>el.download));
   validateStreamFile(file,span);
   const pixels=execFileSync(ff,['-v','error','-i',file,'-vf','format=rgb24,crop=160:1:560:360','-threads','1','-f','rawvideo','-']);
   assert.equal(pixels.length,span*w*3);
   const rows=Array.from({length:span},(_,i)=>pixels.subarray(i*w*3,(i+1)*w*3));
   const pcm=readAudio(file);
   await p.keyboard.press('Escape');
   return {rows,pcm};
  }
  for(const [first,last] of [[7,15],[2*cut-1,n]]){
   const baseline=await exportSpan(at+first,at+last,false);
   const range=await exportSpan(at+first,at+last,true);
   assert.deepEqual(range.pcm,baseline.pcm);
   assert.ok(range.pcm.some(x=>x));
   if(prores)assert.deepEqual(range.pcm,out.pcm.subarray((at+first)*1600*6,(at+last)*1600*6));
   for(const [ix,row] of range.rows.entries()){
    const full=out.rows[first+ix];
    rgbClose(atColor(row),atColor(full),5);
    if(position(full)!==null)near(position(row),position(full),1);
   }
   if(first===7){
    assert.ok(position(range.rows[0])-position(baseline.rows[0])>=2);
    near(position(range.rows[0]),46.5,1);
   }else{
    rgbClose(atColor(range.rows[0]),lastBefore);
    rgbClose(atColor(range.rows[1]),firstAfter);
    rgbClose(atColor(range.rows.at(-1)),atColor(out.rows[n-1]));
   }
  }
  for(const extra of [{exportFormat:'prores4444Alpha'},{exportFormat:'hevc'},{exportFormat:fmt,outputFps:60}]){
   const wrong=await fetch(c.info+'api/render-range',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
    body:JSON.stringify({...json,exportRange:{in:(at+7)/fps,out:(at+15)/fps},...extra})});
   assert.equal(wrong.status,400,await wrong.clone().text());assert.match(await wrong.text(),/모션 보간/);
  }
  const denied=await fetch(c.info+'api/render',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
   body:JSON.stringify({...json,exportFormat:'prores4444Alpha'})});
  assert.equal(denied.status,400);
  assert.match(await denied.text(),/모션 보간/);
  assert.deepEqual(Buffer.from(await (await fetch(c.info.replace(/\/$/,'')+asset.url)).arrayBuffer()),bytes);
  assert.deepEqual(c.errors,[]);
  console.log('0.5× actual full and In/Out motion interpolation (8 and 17 frames; plain-range audio match):',JSON.stringify({format:fmt,frames:out.rows.length,anchor:position(out.rows[0]),mid:position(out.rows[1]),next:position(out.rows[2]),previewOdd,cut:[lastBefore,cutMid,firstAfter],last:atColor(out.rows[n-1]),pcmBytes:out.pcm.length}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
