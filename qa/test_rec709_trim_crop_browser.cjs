'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',fp='/opt/homebrew/bin/ffprobe',w=1280,h=720,fps=30;
const n=12,start=3,count=6,step=1600,frameSize=w*h*1.5;
const run=(tool,args)=>execFileSync(tool,['-v','error',...args],{timeout:25000,maxBuffer:20*1024*1024});
const read=(file,lo,hi)=>run(ff,['-i',file,'-map','0:v:0','-vf','trim=start_frame='+lo+':end_frame='+hi,
  '-pix_fmt','yuv420p','-fps_mode','passthrough','-f','rawvideo','-']);
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const file=path.join(c.store,'native-709.mp4');
  run(ff,['-f','lavfi','-i',"nullsrc=s=1280x720:r=30:d=0.4,geq=lum='35+floor(X/320)*50+N*3':cb='82+floor(X/160)*24':cr='177-floor(X/160)*25'",
   '-f','lavfi','-i','aevalsrc=0.13*sin(2*PI*(200*t+47*t*t))|0.1*cos(2*PI*(280*t+29*t*t)):s=48000:d=0.4',
   '-c:v','libx264','-qp','0','-threads','1','-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
   '-color_range','tv','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-movflags','+write_colr+faststart',file]);
  const original=fs.readFileSync(file);
  const post=(route,body,name)=>fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
   body:name?body:JSON.stringify(body)});
  const saved=await post('assets',original,path.basename(file));assert.equal(saved.status,201,await saved.clone().text());
  const {asset}=await saved.json();
  const id='crop-rec709',name='709 crop QA',spec={id,name,version:1,width:w,height:h,fps,assets:[asset],
   tracks:[{id:'v',type:'visual',name:'V'}],clips:[{id:'v1',trackId:'v',kind:'video',assetId:asset.id,start:0,
     sourceIn:start/fps,duration:count/fps,cropLeft:80/w,cropRight:80/w,cropTop:60/h,cropBottom:60/h}]};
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
  const decoded=read(out,0,count),ref=read(file,start,start+count);
  assert.equal(decoded.length,count*frameSize);assert.equal(ref.length,count*frameSize);
  function code(raw,f,x,y){
   const offset=f*frameSize;
   return [raw[offset+y*w+x],raw[offset+w*h+(y>>1)*(w>>1)+(x>>1)],raw[offset+w*h*1.25+(y>>1)*(w>>1)+(x>>1)]];
  }
  assert.notDeepEqual(code(ref,0,470,400),code(ref,count-1,470,400));
  let delta=0;
  for(let f=0;f<count;f++){
   for(const [x,y] of [[160,200],[470,400],[810,180],[1110,520]]){
    const want=code(ref,f,x,y);
    const got=code(decoded,f,x,y);
    delta=Math.max(delta,...got.map((v,k)=>Math.abs(v-want[k])));
   }
   for(const [x,y] of [[24,300],[1260,300],[500,10],[500,696]]){
    for(const [k,v] of code(decoded,f,x,y).entries())assert.ok(Math.abs(v-[16,128,128][k])<=1);
   }
  }
  assert.ok(delta<=2,delta);
  const streams=JSON.parse(run(fp,['-show_streams','-of','json',out])).streams;
  assert.deepEqual(['color_space','color_transfer','color_primaries','color_range','pix_fmt'].map(k=>streams[0][k]),
    ['bt709','bt709','bt709','tv','yuv420p']);
  const audio=(f,filter=[])=>run(ff,['-i',f,'-map','0:a:0',...filter,'-c:a','pcm_f32le','-f','f32le','-']);
  const actual=audio(out),wanted=audio(file,['-af','atrim=start_sample='+(start*step)+':end_sample='+((start+count)*step)]);
  let best=[Infinity,0];
  for(let off=-12;off<=12;off++){
   let sum=0;
   for(let i=1200;i<(count-1)*step;i++)for(let ch=0;ch<2;ch++)
     sum+=(actual.readFloatLE((i+off)*8+ch*4)-wanted.readFloatLE(i*8+ch*4))**2;
   if(sum<best[0])best=[sum,off];
  }
  assert.ok(Math.abs(best[1])<=1&&best[0]/(count*step*2)<.00001,JSON.stringify(best));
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
  assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')),before);
  assert.deepEqual(fs.readFileSync(file),original);
  console.log(JSON.stringify({actualMacDownload:true,profile:'TV/BT.709',frames:count,chartYuvMaxDelta:delta,
    edgesLimitedBlack:true,aacBestLag:best[1],oddCropAndEffectsRefused:true}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
