// Mac: CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_real_object_mask_browser.cjs /path/to/original.webm [ball|dive|pivot|caterpillar|snail|rabbit|butterfly|pendula|squirrels]
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {createHash}=require('node:crypto');
const caseId=process.argv[3]||'ball';
const fixtures={duck:'./fixtures/msk05-real-camera.json',ball:'./fixtures/msk05-camera-ball.json',dive:'./fixtures/msk05-camera-dive.json',pivot:'./fixtures/msk05-camera-pivot.json',caterpillar:'./fixtures/msk05-camera-caterpillar.json',snail:'./fixtures/msk05-camera-snail.json',rabbit:'./fixtures/msk05-camera-rabbit.json',butterfly:'./fixtures/msk05-camera-butterfly.json',pendula:'./fixtures/msk05-camera-pendula.json',squirrels:'./fixtures/msk05-camera-squirrels.json'};
assert.ok(Object.hasOwn(fixtures,caseId),'unknown camera case');
const fixture=require(fixtures[caseId]);
const visible=fixture.annotations.filter(([,x])=>x!==null);
const occluded=fixture.annotations.filter(([,x])=>x===null).map(([frame])=>frame);
const {fps,width,height,sourceIn,duration}=fixture.clip,seed=fixture.trackerSeed||fixture.annotations[0].slice(1);
const [mx,my]=[(seed[0]+seed[2])/2,(seed[1]+seed[3])/2],bw=seed[2]-seed[0],bh=seed[3]-seed[1];
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', round=n=>Math.round(n*1000)/1000;
const med=values=>{const arr=values.slice().sort((a,b)=>a-b);return (arr[(arr.length-1)>>1]+arr[arr.length>>1])/2;};
function measure(box,ref){
 const area=b=>(b[2]-b[0])*(b[3]-b[1]);
 const overlap=Math.max(0,Math.min(box[2],ref[2])-Math.max(box[0],ref[0]))*Math.max(0,Math.min(box[3],ref[3])-Math.max(box[1],ref[1]));
 const err=Math.hypot((box[0]+box[2]-ref[0]-ref[2])/2,(box[1]+box[3]-ref[1]-ref[3])/2);
 return [overlap/(area(box)+area(ref)-overlap),err];
}
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 assert.ok(visible.length>=5);
 for(const [i,[frame,...box]] of fixture.annotations.entries()){
  assert.ok(Number.isInteger(frame)&&frame>=0&&frame<fps*duration&&(!i||frame>fixture.annotations[i-1][0]));
  if(box[0]!==null)assert.ok(box.length===4&&box[0]>=0&&box[1]>=0&&box[2]>box[0]&&box[3]>box[1]&&box[2]<=width&&box[3]<=height);
 }
 const source=process.argv[2];
 assert.ok(fs.statSync(source).size<=32*1024*1024);
 assert.equal(createHash('sha256').update(fs.readFileSync(source)).digest('hex'),fixture.originalSHA256);
 const c=await launch(),p=c.page;
 try{
  const file=path.join(c.store,caseId+'.mp4');
  execFileSync(ff,['-v','error','-ss',String(sourceIn),'-i',source,'-t',String(duration),'-an','-vf',
   'fps='+fps+',scale='+width+':'+height,'-c:v','libx264','-crf','15','-threads','1','-pix_fmt','yuv420p',file]);
  const post=async(route,body,name)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const {asset}=await post('api/assets',fs.readFileSync(file),caseId+'.mp4');
  const clip={id:'clip',kind:'video',trackId:'v',assetId:asset.id,start:0,duration,sourceIn:0,
              maskShape:'rectangle',maskWidth:bw/width,maskHeight:bh/height,maskX:mx/width,maskY:my/height};
  const modes=['translation','similarity'];
  for(const id of modes)await post('api/save',{id,name:id,version:1,width:1280,height:720,fps,
     tracks:[{id:'v',name:'Camera test',type:'visual'}],assets:[asset],clips:[clip]});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const results=[];
  for(const mode of modes){
   const file=path.join(c.store,'projects',mode+'.cutstudio.json');
   const before=JSON.parse(fs.readFileSync(file)).clips[0];
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),mode);await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},mode);
   await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');
   const answer=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/mask-track',{timeout:20000});
   await p.click('[data-mask-'+mode+'=track]');
   const response=await answer,data=await response.json();
   if(response.ok()){
    await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('마스크 추적을 적용'));
   }else{
    assert.equal(response.status(),400,JSON.stringify(data));
    assert.match(data.error,/추적 단서가 부족|회전·크기를 안정적으로 추적하지 못해/);
    await p.waitForFunction(message=>document.querySelector('#project-status').textContent.includes(message),{},data.error);
   }
   const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');await save;
   const after=JSON.parse(fs.readFileSync(file)).clips[0];
   if(!response.ok()){
    assert.equal(data.keys,undefined);assert.deepEqual(after,before);
    const f=data.trackingFailure;
    if(f?.phase==='preflight'){
     assert.equal(f.sample,null);assert.equal(await p.$('#mask-seek-failed'),null);
    }else if(f){
     assert.equal(f.sampleRate,6);
     assert.ok(Number.isInteger(f.sample)&&f.sample>=0&&f.sample/f.sampleRate<duration);
     await p.click('#mask-seek-failed');
     const now=fps*Math.floor(f.sample/f.sampleRate)+Math.round((f.sample/f.sampleRate%1)*fps);
     const tc=[Math.floor(now/(fps*60)),Math.floor(now/fps)%60,now%fps].map(x=>String(x).padStart(2,'0')).join(':');
     assert.equal(await p.$eval('#playhead-time',e=>e.textContent),tc);
    }else assert.equal(await p.$('#mask-seek-failed'),null);
    results.push({mode,outcome:'rejected-no-keys',status:response.status(),reason:data.error,
                  firstFailedTimelineFrame:Number.isInteger(f?.sample)?Math.round(f.sample*fps/f.sampleRate):null,sampleFailure:f?.reason??null});
    continue;
   }
   assert.ok(after.maskKeys?.length);
   const sampled=await p.evaluate(({k,s,annotations,fps,duration})=>annotations.map(([n])=>{
    const t=n/(fps*duration),p=window.CutStudioMotion.sample(k,t),pose=window.CutStudioMask.pose(s,t);
    return [p.x,p.y,pose.angle,pose.scale];
   }),{k:after.maskKeys,s:after.maskSimilarity,annotations:visible,fps,duration});
   const points=sampled.map(([x,y,angle,scale],i)=>{
    x*=width;y*=height;const r=angle;
    const rw=scale*(bw*Math.abs(Math.cos(r))+bh*Math.abs(Math.sin(r)))/2;
    const rh=scale*(bw*Math.abs(Math.sin(r))+bh*Math.abs(Math.cos(r)))/2;
    const [iou,err]=measure([x-rw,y-rh,x+rw,y+rh],visible[i].slice(1));
    return {frame:visible[i][0],iou,err};
   });
   results.push({mode,outcome:'accepted',medianIoU:round(med(points.map(x=>x.iou))),
                 minIoU:round(Math.min(...points.map(x=>x.iou))),medianCenterPx:round(med(points.map(x=>x.err))),maxCenterPx:round(Math.max(...points.map(x=>x.err))),
                 missFrames:points.filter(x=>x.err>10||x.iou<0.65).map(x=>x.frame),
                 unsuppressedOccludedFrames:occluded});
  }
  if(process.argv.includes('--compact-rabbit-regression')){
   assert.equal(caseId,'rabbit');
   const tracked=results.find(r=>r.mode==='similarity');
   assert.equal(tracked.outcome,'accepted',JSON.stringify(tracked));
   assert.ok(tracked.medianIoU>=.85&&tracked.maxCenterPx<=8&&tracked.missFrames.length<=1,
     JSON.stringify(tracked));
  }
  const fixed=visible.map(([, ...box])=>measure(seed,box));
  assert.deepEqual(c.errors,[]);
  console.log('MSK-05 independently annotated camera case; '+JSON.stringify({caseId,frames:fixture.annotations.length,visible:visible.length,occluded,
    firstWidth:visible[0][3]-visible[0][1],lastVisibleWidth:visible.at(-1)[3]-visible.at(-1)[1],
    fixedMedianCenterPx:round(med(fixed.map(x=>x[1]))),fixedMaxCenterPx:round(Math.max(...fixed.map(x=>x[1]))),results}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
