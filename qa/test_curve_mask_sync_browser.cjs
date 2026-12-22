'use strict';
// Opt-in isolated Mac Chrome/FFmpeg QA. Only generated colored pixels.
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const N=49, sourceIn=9, offset=3, fps=30, sw=160,sh=90,screenLeft=480,screenWidth=320,screenTop=344,screenHeight=32;
const sourceFrames=67;
const objectX=i=>.2+.6*(i-sourceIn)/N;
const mode=process.argv[2]??'linear-150-50';
assert.ok(['linear-50-150','linear-150-50'].includes(mode));
const curve=i=>Math.floor((mode==='linear-50-150'?N*i+i*i:3*N*i-i*i)/(2*N));
const keys=[{t:0,x:.2,y:.5,ease:'linear'},{t:.5,x:.5,y:.5,ease:'linear'},{t:1,x:.8,y:.5,ease:'linear'}];
const near=(a,b,max=3)=>assert.ok(Math.abs(a-b)<=max,JSON.stringify({a,b,max}));
function inspect(view,C){
 const row=view.subarray((360-screenTop)*screenWidth*C,(361-screenTop)*screenWidth*C);
 const seen=[],marker=[];
 for(let x=0;x<screenWidth;x++){
  const [r,g,b]=row.subarray(x*C,x*C+3);
  if(Math.max(r,g,b)>28)seen.push(x);
  if(r>175&&g<65&&b<65)marker.push(x);
 }
 if(!seen.length)return null;
 assert.ok(marker.length>2,'moving marker not covered');
 const mask=(seen[0]+seen.at(-1))/2,object=(marker[0]+marker.at(-1))/2;
 const id=Array.from({length:7},(_,bit)=>{
  const y=270+2*(38+2*bit)+1, pixel=view[((y-screenTop)*screenWidth+Math.round(mask)-10)*C];
  return (pixel>130?1:0)<<bit;
 }).reduce((a,b)=>a+b,0);
 return {mask,object,id,width:seen.at(-1)-seen[0]+1};
}
(async()=>{
 process.env.CUT_STUDIO_QA_LOOPBACK_ONLY='1';
 const c=await launch(),p=c.page;
 try{
  const image=Buffer.alloc(sourceFrames*sw*sh*3);
  for(let f=0;f<sourceFrames;f++){
   const middle=Math.round(objectX(f)*sw);
   for(let y=0;y<sh;y++) for(let x=0;x<sw;x++){
    const k=((f*sh+y)*sw+x)*3;
    const bit=Math.floor((y-38)/2),gray=bit>=0&&bit<7?(f&(1<<bit)?205:58):120;
    const color=Math.abs(x-middle)<=1?[245,8,8]:Array(3).fill(gray);
    image[k]=color[0];image[k+1]=color[1];image[k+2]=color[2];
   }
  }
  const original=path.join(c.store,'tracking-curve.mp4');
  execFileSync(ff,['-v','error','-f','rawvideo','-pix_fmt','rgb24','-s','160x90','-r','30','-i','-',
   '-c:v','libx264','-crf','13','-pix_fmt','yuv420p','-threads','1',original],{input:image});
  const bytes=fs.readFileSync(original);
  const post=async(route,body,file)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},
    body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const {asset}=await post('api/assets',bytes,'tracking-curve.mp4');
  assert.deepEqual(asset.reverseSource,{fps,frames:sourceFrames});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const selectClip=async()=>{
   await p.waitForSelector('.tl-clip[data-clip-id="clip"]');
   await p.$eval('.tl-clip[data-clip-id="clip"]',n=>n.focus());await p.keyboard.press('Enter');
  };
  const reload=async id=>{
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});await selectClip();
  };
  async function output(){
   const before=await p.$eval('#export-link',n=>n.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old;},{timeout:50000},before);
   const file=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
   const rows=execFileSync(ff,['-v','error','-i',file,'-vf','format=rgb24,crop=320:32:480:344','-threads','1','-f','rawvideo','-'],{maxBuffer:4*1024*1024});
   assert.equal(rows.length,(N+offset)*screenWidth*screenHeight*3);
   await p.keyboard.press('Escape');
   return Array.from({length:N+offset},(_,i)=>inspect(rows.subarray(i*screenWidth*screenHeight*3,(i+1)*screenWidth*screenHeight*3),3));
  }
  const reports=[];
  for(const maskShape of ['rectangle','ellipse']){
   const id='track-'+maskShape;
   const clip={id:'clip',kind:'video',trackId:'v',assetId:asset.id,start:offset/fps,sourceIn:sourceIn/fps,duration:N/fps,
    scale:.25,maskShape,maskX:.2,maskY:.5,maskWidth:.12,maskHeight:.20,maskKeys:keys};
   await post('api/save',{version:1,id,name:id,width:1280,height:720,fps,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],clips:[clip]});
   await reload(id);
   const guards=await p.evaluate(({clip,asset})=>{
    const plan=(patch,profile={width:1280,height:720})=>window.CutStudioRetime.plan({...clip,...patch},asset,false,30,0,'linear-150-50',[],profile).error;
    return [plan({maskFeather:5}),plan({maskInvert:true}),plan({maskShape:'polygon'}),
     plan({maskKeys:[{...clip.maskKeys[0],ease:'smooth'},...clip.maskKeys.slice(1)]}),
     plan({scale:4},{width:3840,height:2160})];
   },{clip,asset});
   assert.deepEqual(guards,['curveConflict','curveConflict','curveConflict','curveConflict','curveLimit']);
   const original=await output();
   assert.deepEqual(original.slice(0,offset),[null,null,null]);
   for(const [j,row] of original.slice(offset).entries()){
    assert.equal(row.id,j+sourceIn);near(row.mask,objectX(j+sourceIn)*screenWidth);near(row.object,row.mask);
   }
   await p.click('#clip-retime');await p.select('#clip-retime-mode',mode);
   assert.equal(await p.$eval('#clip-retime-apply',n=>n.disabled),false,await p.$eval('#clip-retime-status',e=>e.textContent));
   await p.click('#clip-retime-apply');
   await p.waitForFunction(()=>document.querySelector('.tl-clip[data-clip-id="clip"]').textContent.includes('속도 곡선'));
   const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');await saved;
   const json=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
   assert.deepEqual(json.clips[0].maskKeys,keys);assert.equal(json.clips[0].speedCurve,mode);
   await reload(id);
   const points=[0,1,5,11,17,24,31,40,47,48], screens=[];
   const edge=await p.$eval('.tl-ruler .tl-line',e=>{const r=e.getBoundingClientRect();return [r.left,r.top+r.height/2,Number(document.querySelector('#timeline-zoom').value)];});
   for(const j of points){
    const frame=offset+j,i=sourceIn+curve(j),x=objectX(i)*screenWidth;
    await p.mouse.click(edge[0]+frame*edge[2]/fps,edge[1]);
    await p.waitForFunction(({left,x,i})=>{
     const ctx=document.querySelector('#viewer-canvas').getContext('2d');
     const at=Math.round(left+x),[r,g,b]=ctx.getImageData(at,360,1,1).data;
     if(r<=165||g>=65||b>=65)return false;
     const id=Array.from({length:7},(_,bit)=>ctx.getImageData(at-10,270+2*(38+2*bit)+1,1,1).data[0]>130?1<<bit:0).reduce((a,b)=>a+b,0);
     return id===i;
    },{timeout:8000},{left:screenLeft,x,i});
    const row=await p.evaluate(({left,top,w,h})=>[...document.querySelector('#viewer-canvas').getContext('2d').getImageData(left,top,w,h).data],{left:screenLeft,top:screenTop,w:screenWidth,h:screenHeight});
    const got=inspect(Buffer.from(row),4);
    near(got.mask,x);near(got.object,got.mask);assert.equal(got.id,i);
    screens.push({j,...got});
   }
   const retimed=await output();
   assert.deepEqual(retimed.slice(0,offset),[null,null,null]);
   for(const [j,row] of retimed.slice(offset).entries()){
    const i=sourceIn+curve(j),x=objectX(i)*screenWidth;
    near(row.mask,x);near(row.object,row.mask);assert.equal(row.id,i);
   }
   const middle=retimed[offset+24].mask, stale=original[offset+24].mask;
   assert.ok((mode==='linear-50-150'?stale-middle:middle-stale)>20,JSON.stringify({middle,stale}));
   reports.push({maskShape,decoded:N,previews:points.length,mid:retimed[offset+24],stale});
  }
  assert.deepEqual(c.errors,[]);
  console.log('Source-frame mask follows original keys:',JSON.stringify(reports));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
