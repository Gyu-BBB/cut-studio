'use strict';
const assert=require('node:assert/strict'), fs=require('node:fs'),path=require('node:path');
const {launch}=require('./test_audio_meter_browser.cjs'),{execFileSync}=require('node:child_process');
const ff='/opt/homebrew/bin/ffmpeg',fp='/opt/homebrew/bin/ffprobe',fps=30;
const run=(tool,args)=>execFileSync(tool,['-v','error',...(tool===ff?['-nostdin']:[]),...args],{timeout:30000,maxBuffer:12*1024*1024});
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const input=path.join(c.store,'long-events.mp4');
  run(ff,['-f','lavfi','-i',"nullsrc=s=96x54:r=4:d=301,geq=lum='if(mod(floor(N/pow(2,floor(X/12))),2),200,37)':cb=128:cr=128",
   '-f','lavfi','-i','aevalsrc=.12*sin(2*PI*(113*t+17*sin(0.9*t)))*(.55+.45*sin(2.3*t)):s=48000:d=301',
   '-vf',"select=not(eq(mod(n\\,8)\\,1)),settb=1/10000,setpts='PTS+if(eq(mod(N,3),1),17,0)'",'-fps_mode','passthrough','-enc_time_base:v','1:10000','-video_track_timescale','10000','-c:v','libx264','-preset','ultrafast','-g','10','-bf','0',
   '-threads','1','-c:a','aac','-b:a','96k','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
   '-bsf:v',"setts=duration='if(eq(N,1052),2500,DURATION)'",'-movflags','+faststart',input]);
  const raw=fs.readFileSync(input);
  const frames=JSON.parse(run(fp,['-select_streams','v:0','-show_frames','-show_entries',
    'frame=best_effort_timestamp_time','-of','json',input])).frames.map(f=>Number(f.best_effort_timestamp_time));
  const decodeIds=(file,filter)=>[...run(ff,['-i',file,'-map','0:v:0','-vf',filter,'-pix_fmt','gray',
    '-fps_mode','passthrough','-f','rawvideo','-'])].reduce((ids,pixel,i,a)=>{
      if(i%8===0)ids.push(a.slice(i,i+8).reduce((sum,b,bit)=>sum+(b>115?1<<bit:0),0));return ids;
    },[]);
  const originalIds=decodeIds(input,'scale=8:1:flags=area');
  assert.equal(originalIds.length,frames.length);
  const post=async(route,body,file)=>{
   const r=await fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local',
     'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':path.basename(file)}:{})},
     body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const {asset}=await post('assets',raw,input);assert.equal(asset.integerVfrSeek,true);
  const id='long-proxy-qa',project={id,name:id,version:1,width:1280,height:720,fps,assets:[asset],clips:[],
    tracks:[{id:'v',name:'V',type:'visual'}]};
  await post('save',project);
  await p.goto(c.info,{waitUntil:'domcontentloaded'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'domcontentloaded'});
  await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
  await p.$eval('.asset-card[data-asset-id="'+asset.id+'"] .proxy-asset',e=>e.click());
  const job=await p.waitForFunction(async id=>{
   const r=await fetch('/api/proxy/'+id).then(r=>r.json());
   return ['complete','failed'].includes(r.state)?r:false;
  },{polling:250,timeout:40000},asset.id).then(x=>x.jsonValue());
  assert.equal(job.state,'complete',JSON.stringify(job));
  const proxy=path.join(c.store,'media',asset.id+'.proxy.mp4');
  const vp=file=>JSON.parse(run(fp,['-select_streams','v:0','-show_packets','-show_entries',
    'packet=pts_time','-of','json',file])).packets.map(x=>Number(x.pts_time)).sort((a,b)=>a-b);
  assert.deepEqual(vp(proxy),vp(input));
  assert.ok(vp(proxy).some(t=>Math.abs(t*4-Math.round(t*4))>.001),'irregular native sub-grid timestamps survive');
  const ap=file=>JSON.parse(run(fp,['-select_streams','a:0','-show_packets','-show_data_hash','sha256','-show_entries',
    'packet=pts,dts,duration,data_hash:packet_side_data=side_data_type,skip_samples,discard_padding','-of','json',file])).packets;
  assert.deepEqual(ap(proxy),ap(input));
  const browser=[];
  for(const mode of ['original','proxy']){
   await p.evaluate(mode=>localStorage.setItem('cutStudioProxy',mode==='proxy'?'1':'0'),mode);
   await p.reload({waitUntil:'domcontentloaded'});
   await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
   if(mode==='proxy')await p.waitForFunction(()=>document.querySelector('.proxy-asset')?.textContent==='✓');
   assert.equal(await p.$eval('#proxy-mode',e=>e.checked),mode==='proxy');
   await p.$eval('.asset-card[data-asset-id="'+asset.id+'"] .asset-info',e=>e.click());
   await p.waitForSelector('#source-overlay[open] #source-screen video');
   const url=await p.$eval('#source-screen video',e=>e.getAttribute('src'));
   assert.equal(url,mode==='proxy'?job.proxyUrl:asset.url);
   const observed=[];
   for(const time of [1.3,150.433333,300.433333]){
    const answer=await p.$eval('#source-screen video',async(v,t)=>new Promise((resolve,reject)=>{
      const timeout=setTimeout(()=>reject(Error('source frame unavailable')),4000);
      v.requestVideoFrameCallback((_,metadata)=>{
       clearTimeout(timeout);
       const can=document.createElement('canvas');can.width=8;can.height=1;
       const ctx=can.getContext('2d');ctx.drawImage(v,0,0,8,1);
       const data=ctx.getImageData(0,0,8,1).data;
       resolve({time:metadata.mediaTime,id:Array.from({length:8},(_,i)=>data[i*4]).reduce((s,x,i)=>s+(x>115?(1<<i):0),0)});
      });
      v.currentTime=t;
    }),time);
    const ref=frames.findLastIndex(x=>x<=time+1e-8);
    assert.ok(Math.abs(answer.time-frames[ref])<=.000002,JSON.stringify({time,answer,ref:frames[ref]}));
    assert.equal(answer.id,originalIds[ref]);
    observed.push(answer);
   }
   browser.push(observed);
   await p.click('#source-close');await p.waitForFunction(()=>!document.querySelector('#source-overlay').open);
  }
  assert.deepEqual(browser[0],browser[1]);
  // Legacy generation smoke check in the same isolated instance.
  const tiny=path.join(c.store,'short-control.mp4');
  run(ff,['-i',input,'-t','2','-c','copy',tiny]);
  const {asset:short}=await post('assets',fs.readFileSync(tiny),tiny);
  assert.equal(short.integerVfrSeek,undefined);
  await post('proxy',{assetId:short.id});
  const shortJob=await p.waitForFunction(async id=>{
   const r=await fetch('/api/proxy/'+id).then(x=>x.json());
   return ['complete','failed'].includes(r.state)?r:false;
  },{timeout:12000,polling:200},short.id).then(x=>x.jsonValue());
  assert.equal(shortJob.state,'complete');
  const shortProxy=path.join(c.store,'media',short.id+'.proxy.mp4');
  assert.equal(JSON.parse(run(fp,['-select_streams','a:0','-show_entries','stream=codec_name','-of','json',shortProxy])).streams[0].codec_name,'aac');
  assert.deepEqual(fs.readFileSync(input),raw);
  assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')),[]);
  assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({actualMacChrome:true,sourceFrames:frames.length,exactAacPackets:ap(input).length,
    sourceProxyPoints:browser[0],noFullProjectRender:true}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
