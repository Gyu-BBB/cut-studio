// Mac: CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_real_camera_mask_browser.cjs /path/to/original.webm
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {createHash}=require('node:crypto');
const fixture=require('./fixtures/msk05-real-camera.json');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', {width:W,height:H,fps,duration}=fixture.clip;
const frames=fixture.annotations.map(x=>x[0]),seed=fixture.annotations[0].slice(1),width=seed[2]-seed[0],height=seed[3]-seed[1];
const center=b=>[(b[0]+b[2])/2,(b[1]+b[3])/2];
function score(pred,actual){
 const d=(b,i)=>b[i+2]-b[i];
 const intersection=Math.max(0,Math.min(pred[2],actual[2])-Math.max(pred[0],actual[0]))*
                    Math.max(0,Math.min(pred[3],actual[3])-Math.max(pred[1],actual[1]));
 const c=center(pred),r=center(actual);
 return {iou:intersection/(d(pred,0)*d(pred,1)+d(actual,0)*d(actual,1)-intersection),px:Math.hypot(c[0]-r[0],c[1]-r[1])};
}
const median=vals=>{const v=vals.slice().sort((a,b)=>a-b);return (v[(v.length-1)>>1]+v[v.length>>1])/2;};
const round=n=>Math.round(n*1000)/1000;
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const original=process.argv[2], hash=createHash('sha256').update(fs.readFileSync(original)).digest('hex');
 assert.equal(hash,fixture.originalSHA256,'incorrect published source revision');
 const c=await launch(),p=c.page;
 try{
  const media=path.join(c.store,'camera.mp4'),bad=path.join(c.store,'occlusion.mp4'),turn=path.join(c.store,'head-turn.mp4');
  const crop=(start,out)=>execFileSync(ff,['-v','error','-ss',String(start),'-i',original,'-t',String(duration),'-an','-vf',
    'fps='+fps+',scale='+W+':'+H,'-c:v','libx264','-crf','15','-threads','1','-pix_fmt','yuv420p',out]);
  crop(fixture.clip.sourceIn,media);crop(fixture.headTurn.sourceIn,turn);
  execFileSync(ff,['-v','error','-i',media,'-an','-vf',"drawbox=x=0:y=0:w=iw:h=ih:color=0x808080:t=fill:enable='between(t,1.5,2.5)'",
    '-c:v','libx264','-crf','15','-threads','1','-pix_fmt','yuv420p',bad]);
  const post=async(route,body,file)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const projects=path.join(c.store,'projects');
  const setup=async(id,video,anchor=seed)=>{
   const [x,y]=center(anchor);
   const {asset}=await post('api/assets',fs.readFileSync(video),id+'.mp4');
   const clip={id:'tracked',kind:'video',trackId:'v',assetId:asset.id,start:0,duration,sourceIn:0,
     maskShape:'rectangle',maskWidth:(anchor[2]-anchor[0])/W,maskHeight:(anchor[3]-anchor[1])/H,maskX:x/W,maskY:y/H};
   await post('api/save',{version:1,id,name:id,width:1280,height:720,fps,
    tracks:[{id:'v',name:'Tracking QA',type:'visual'}],assets:[asset],clips:[clip]});
   return path.join(projects,id+'.cutstudio.json');
  };
  const goodId='real-camera-motion',badId='real-camera-occluded';
  const goodFile=await setup(goodId,media),badFile=await setup(badId,bad),initialBad=fs.readFileSync(badFile);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const open=async id=>{
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(id=>document.querySelector('#project-name').value===id&&document.querySelector('.tl-clip'),{},id);
   await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');
   await p.waitForSelector('[data-mask-translation=track]:not([hidden])');
  };
  const track=async()=>{
   const waiting=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/mask-track',{timeout:20000});
   await p.click('[data-mask-translation=track]');
   const response=await waiting;
   return {status:response.status(),data:await response.json()};
  };
  const save=async()=>{
   const waiting=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');await waiting;
  };
  await open(goodId);
  const accepted=await track();assert.equal(accepted.status,200,JSON.stringify(accepted));
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('마스크 추적을 적용'));
  await save();
  const tracked=JSON.parse(fs.readFileSync(goodFile)).clips[0];
  assert.ok(tracked.maskKeys.length>=10);
  await open(goodId);
  const sam=await p.evaluate(({keys,frames,fps,duration})=>frames.map(n=>window.CutStudioMotion.sample(keys,n/(fps*duration))),{keys:tracked.maskKeys,frames,fps,duration});
  const records=sam.map((p,i)=>{
   const actual=fixture.annotations[i].slice(1);
   const predicted=[p.x*W-width/2,p.y*H-height/2,p.x*W+width/2,p.y*H+height/2];
   return {frame:frames[i],...score(predicted,actual),static:score(seed,actual)};
  });
  const ious=records.map(r=>r.iou),errors=records.map(r=>r.px);
  const drift=records.filter(r=>r.iou<.65||r.px>10).map(r=>r.frame);
  assert.ok(records.length===10&&median(ious)>.65&&Math.max(...errors)<20,'visible-camera reference metrics');
  const downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
  const cdp=await p.createCDPSession();await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  const f=84;
  const xy=await p.$eval('.tl-ruler .tl-line',(n,t)=>{const b=n.getBoundingClientRect();return [b.left+t*Number(document.querySelector('#timeline-zoom').value),b.top+b.height/2];},f/fps);
  await p.mouse.click(...xy);await p.click('#export-frame-png');
  let png;
  for(let i=0;i<120&&!png;i++){png=fs.readdirSync(downloads).find(f=>f.endsWith('.png'));if(!png)await new Promise(r=>setTimeout(r,50));}
  assert.ok(png);
  const rgba=execFileSync(ff,['-v','error','-i',path.join(downloads,png),'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:4000000});
  const bounds=[1280,720,0,0];
  for(let y=0;y<720;y++)for(let x=0;x<1280;x++)if(rgba[(y*1280+x)*4+3]>128){
   bounds[0]=Math.min(bounds[0],x);bounds[1]=Math.min(bounds[1],y);bounds[2]=Math.max(bounds[2],x+1);bounds[3]=Math.max(bounds[3],y+1);
  }
  const rendered=score(bounds.map(x=>x/4),fixture.annotations[frames.indexOf(f)].slice(1));
  assert.ok(Math.abs(rendered.iou-records[frames.indexOf(f)].iou)<.025);
  const checkReject=async(id,file,before)=>{
   await open(id);
   const answer=await track();assert.equal(answer.status,400,JSON.stringify(answer));
   await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('추적 단서가 부족'));
   assert.equal(answer.data.keys,undefined);
   await save();
   assert.deepEqual(JSON.parse(fs.readFileSync(file)).clips,JSON.parse(before).clips);
   assert.equal(JSON.parse(fs.readFileSync(file)).clips[0].maskKeys,undefined);
  };
  await checkReject(badId,badFile,initialBad);
  const turnId='real-camera-head-turn',turnFile=await setup(turnId,turn,fixture.headTurn.annotations[0].slice(1));
  await checkReject(turnId,turnFile,fs.readFileSync(turnFile));
  assert.deepEqual(c.errors,[]);
  console.log('MSK-05 real-camera sample; '+JSON.stringify({keys:tracked.maskKeys.length,medianIoU:round(median(ious)),
   staticMedianIoU:round(median(records.map(r=>r.static.iou))),minIoU:round(Math.min(...ious)),medianCenterPx:round(median(errors)),
   staticMedianCenterPx:round(median(records.map(r=>r.static.px))),maxCenterPx:round(Math.max(...errors)),drift,
   rendered:{frame:f,box:bounds,iou:round(rendered.iou),px:round(rendered.px)},rejectedFullOcclusion:true,rejectedNaturalTurn:true,records:records.map(r=>[r.frame,round(r.iou),round(r.px)])}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
