'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',fp='/opt/homebrew/bin/ffprobe',w=1280,h=720,fps=30;
const joined=process.env.CUT_STUDIO_REC709_JOIN==='1';
const start=3,firstCount=joined?4:6,secondStart=5,secondCount=joined?4:0,count=firstCount+secondCount,step=1600,frameSize=w*h*1.5;
function chart(file,bias,frequency){
 run(ff,['-f','lavfi','-i',`nullsrc=s=1280x720:r=30:d=0.4,geq=lum='${35+bias}+floor(X/320)*44+N*3':cb='${82+bias}+floor(X/160)*21':cr='177-floor(X/160)*25'`,
   '-f','lavfi','-i',`aevalsrc=0.13*sin(2*PI*(${frequency}*t+47*t*t))|0.1*cos(2*PI*(${frequency+80}*t+29*t*t)):s=48000:d=0.4`,
   '-c:v','libx264','-qp','0','-threads','1','-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
   '-color_range','tv','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-movflags','+write_colr+faststart',file]);
}
const run=(tool,args)=>execFileSync(tool,['-v','error',...args],{timeout:25000,maxBuffer:20*1024*1024});
const read=(file,lo,hi)=>run(ff,['-i',file,'-map','0:v:0','-vf','trim=start_frame='+lo+':end_frame='+hi,
  '-pix_fmt','yuv420p','-fps_mode','passthrough','-f','rawvideo','-']);
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const file=path.join(c.store,'native-709.mp4');
  chart(file,0,200);
  const second=path.join(c.store,'second-709.mp4');
  if(joined)chart(second,33,523);
  const original=fs.readFileSync(file);
  const post=(route,body,name)=>fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
   body:name?body:JSON.stringify(body)});
  const saved=await post('assets',original,path.basename(file));assert.equal(saved.status,201,await saved.clone().text());
  const {asset}=await saved.json();
  const id='crop-rec709',name='709 crop QA',spec={id,name,version:1,width:w,height:h,fps,assets:[asset],
   tracks:[{id:'v',type:'visual',name:'V'}],clips:[{id:'v1',trackId:'v',kind:'video',assetId:asset.id,start:0,
     sourceIn:start/fps,duration:firstCount/fps,cropLeft:80/w,cropRight:80/w,cropTop:60/h,cropBottom:60/h}]};
  let secondBytes=null;
  if(joined){
   secondBytes=fs.readFileSync(second);
   const r=await post('assets',secondBytes,path.basename(second));assert.equal(r.status,201,await r.clone().text());
   const {asset:b}=await r.json();spec.assets.push(b);
   spec.clips.push({id:'v2',trackId:'v',kind:'video',assetId:b.id,start:firstCount/fps,sourceIn:secondStart/fps,
      duration:secondCount/fps,cropLeft:160/w,cropBottom:120/h});
  }
  assert.ok((await post('save',spec)).ok);
  await p.goto(c.info,{waitUntil:'domcontentloaded'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'domcontentloaded'});
  await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},name);
  const sent=p.waitForResponse(r=>r.url().endsWith('/api/render')&&r.request().method()==='POST');
  await p.click('#export-format-open');await p.$eval('#export-rec709-trim-crop',e=>e.click());
  const response=await sent;assert.equal(response.status(),202,await response.text());
  const done=await p.waitForFunction(async id=>{
   const r=await fetch('/api/render/'+id).then(x=>x.json());
   return ['complete','failed'].includes(r.state)?r:false;
  },{polling:100,timeout:27000},(await response.json()).id).then(x=>x.jsonValue());
  assert.equal(done.state,'complete',JSON.stringify(done));
  const out=path.join(c.store,'exports',done.filename);
  const decoded=read(out,0,count),first=read(file,start,start+firstCount);
  const ref=joined?Buffer.concat([first,read(second,secondStart,secondStart+secondCount)]):first;
  assert.equal(decoded.length,count*frameSize);assert.equal(ref.length,count*frameSize);
  function code(raw,f,x,y){
   const offset=f*frameSize;
   return [raw[offset+y*w+x],raw[offset+w*h+(y>>1)*(w>>1)+(x>>1)],raw[offset+w*h*1.25+(y>>1)*(w>>1)+(x>>1)]];
  }
  assert.notDeepEqual(code(ref,0,470,400),code(ref,count-1,470,400));
  let delta=0;
  for(let f=0;f<count;f++){
   for(const [x,y] of [[260,200],[470,400],[810,180],[1110,520]]){
    const want=code(ref,f,x,y);
    const got=code(decoded,f,x,y);
    delta=Math.max(delta,...got.map((v,k)=>Math.abs(v-want[k])));
   }
   const edges=f<firstCount?[[24,300],[1260,300],[500,10],[500,696]]:[[24,300],[137,300],[500,650],[500,696]];
   for(const [x,y] of edges){
    for(const [k,v] of code(decoded,f,x,y).entries())assert.ok(Math.abs(v-[16,128,128][k])<=1);
   }
  }
  assert.ok(delta<=2,delta);
  const streams=JSON.parse(run(fp,['-show_streams','-of','json',out])).streams;
  assert.deepEqual(['color_space','color_transfer','color_primaries','color_range','pix_fmt'].map(k=>streams[0][k]),
    ['bt709','bt709','bt709','tv','yuv420p']);
  const audio=(f,filter=[])=>run(ff,['-i',f,'-map','0:a:0',...filter,'-c:a','pcm_f32le','-f','f32le','-']);
  const actual=audio(out), cutAudio=(src,s,n)=>audio(src,['-af','atrim=start_sample='+(s*step)+':end_sample='+((s+n)*step)]);
  const a1=cutAudio(file,start,firstCount),wanted=joined?Buffer.concat([a1,cutAudio(second,secondStart,secondCount)]):a1;
  function alignment(lo,hi){
   let best=[Infinity,0];
   for(let off=-12;off<=12;off++){
    let sum=0;
    for(let i=lo;i<hi;i++)for(let ch=0;ch<2;ch++)
      sum+=(actual.readFloatLE((i+off)*8+ch*4)-wanted.readFloatLE(i*8+ch*4))**2;
    if(sum<best[0])best=[sum,off];
   }
   assert.ok(Math.abs(best[1])<=1&&best[0]/((hi-lo)*2)<.00001,JSON.stringify({lo,hi,best}));
   return best[1];
  }
  const aacLag=joined?[alignment(1200,firstCount*step-220),alignment(firstCount*step+220,(count-1)*step)]:
    [alignment(1200,(count-1)*step)];
  const dir=path.join(c.store,'download');fs.mkdirSync(dir);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
  await p.waitForSelector('#export-link:not([hidden])');await p.$eval('#export-link',e=>e.click());
  const copy=path.join(dir,done.filename);
  for(let i=0;i<100&&!fs.existsSync(copy);i++)await new Promise(r=>setTimeout(r,25));
  assert.deepEqual(fs.readFileSync(copy),fs.readFileSync(out));
  const before=fs.readdirSync(path.join(c.store,'exports'));
  for(const patch of [{cropLeft:81/w},{brightness:.1}]){
   const deny=await post('render',{...spec,exportFormat:'rec709TrimCrop',clips:[{...spec.clips[0],...patch}]});
   assert.equal(deny.status,400);
  }
  if(joined){
   const gap=await post('render',{...spec,exportFormat:'rec709TrimCrop',clips:[spec.clips[0],{...spec.clips[1],start:(firstCount+1)/fps}]});
   assert.equal(gap.status,400);
   const silent=path.join(c.store,'silent.mp4');run(ff,['-i',second,'-an','-c:v','copy',silent]);
   const res=await post('assets',fs.readFileSync(silent),path.basename(silent));assert.equal(res.status,201);
   const {asset:s}=await res.json();
   const mixed=await post('render',{...spec,exportFormat:'rec709TrimCrop',assets:[...spec.assets,s],
     clips:[spec.clips[0],{...spec.clips[1],assetId:s.id}]});
   assert.equal(mixed.status,202);
   const task=await p.waitForFunction(async id=>{
    const x=await fetch('/api/render/'+id).then(r=>r.json());return x.state==='failed'?x:false;
   },{polling:100,timeout:18000},(await mixed.json()).id).then(x=>x.jsonValue());
   assert.match(task.error,/AAC/);
   assert.deepEqual(fs.readFileSync(second),secondBytes);
  }
  assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')),before);
  assert.deepEqual(fs.readFileSync(file),original);
  console.log(JSON.stringify({actualMacDownload:true,cuts:joined?2:1,profile:'TV/BT.709',frames:count,chartYuvMaxDelta:delta,
    edgesLimitedBlack:true,aacBestLag:aacLag,oddCropAndEffectsRefused:true}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
