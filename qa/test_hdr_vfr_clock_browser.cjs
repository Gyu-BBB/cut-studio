'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',fp='/opt/homebrew/bin/ffprobe';
const w=128,h=64,ticks=[0,3,11,24,29,45,52,60,64],nits=[18,60,100,300,1000,600,25,100,40],fps=120;
const codes=['color_primaries','color_transfer','color_space','color_range','pix_fmt'];
const run=(tool,args,opts={})=>execFileSync(tool,args,{maxBuffer:8*1024*1024,timeout:40000,...opts});
function pq(nits){
 const y=(nits/10000)**(2610/16384);
 return ((3424/4096+2413/128*y)/(1+2392/128*y))**(2523/32);
}
function hlg(nits){
 const l=(nits/1000)**(1/1.2);
 return l<=1/12?Math.sqrt(3*l):.17883277*Math.log(12*l-.28466892)+.55991073;
}
function expected(nits){
 const x=nits/100,j=.3,p=10,a=-j*j*(p-1)/(j*j-2*j+p),b=(j*j-2*j*p+p)/(p-1);
 const y=x<=j?x:(b+j)**2/(b-a)*(x+a)/(x+b);
 return Math.round(16+219*Math.max(0,Math.min(1,y))**(1/2.4));
}
function chart(file,mode,shift=0){
 const pic=(v)=>{
  const buf=Buffer.alloc(w*h*3);
  for(let i=0;i<w*h;i++)buf.writeUInt16LE(Math.round(64+876*v),i*2);
  for(let i=w*h;i<w*h*1.5;i++)buf.writeUInt16LE(512,i*2);
  return buf;
 };
 const selected=nits.map(mode==='pq'?pq:hlg),frames=[];
 for(let k=0;k<=ticks.at(-1)+7;k++)frames.push(pic(selected[ticks.indexOf(k)]??0));
 const transfer=mode==='pq'?'smpte2084':'arib-std-b67';
 run(ff,['-v','error','-f','rawvideo','-pixel_format','yuv420p10le','-video_size',w+'x'+h,'-framerate',String(fps),'-i','pipe:0',
  '-f','lavfi','-i','aevalsrc=0.15*sin(2*PI*730*t)|0.12*sin(2*PI*250*t):s=48000:d=0.55',
  '-vf',"select='"+ticks.map(i=>'eq(n,'+i+')').join('+')+"',setpts=PTS+"+shift+"/TB",
  '-c:v','libx265','-threads','1','-x265-params','log-level=error:pools=1:frame-threads=1:lossless=1:bframes=0:colorprim=9:transfer='+(mode==='pq'?16:18)+':colormatrix=9',
  '-color_range','tv','-color_primaries','bt2020','-color_trc',transfer,'-colorspace','bt2020nc',
  '-fps_mode','passthrough','-enc_time_base:v','1:120000','-video_track_timescale','120000','-tag:v','hvc1',
  '-c:a','aac','-bsf:v',"setts=duration='if(eq(N,8),1000,DURATION)'",'-movflags','+faststart+write_colr','-movie_timescale','120000',file],{input:Buffer.concat(frames)});
}
function video(f){
 const json=JSON.parse(run(fp,['-v','error','-select_streams','v:0','-show_streams','-show_frames','-show_entries',
  'stream=time_base,start_pts,duration_ts,color_primaries,color_transfer,color_space,color_range,pix_fmt:frame=best_effort_timestamp,color_primaries,color_transfer,color_space,color_range,pix_fmt',
  '-of','json',f]));
 return {stream:json.streams[0],frames:json.frames};
}
function packets(f){
 const json=JSON.parse(run(fp,['-v','error','-select_streams','a:0','-show_packets','-show_entries',
   'packet=pts,dts,duration,data_hash:packet_side_data=side_data_type,skip_samples,discard_padding','-show_data_hash','sha256','-of','json',f]));
 return json.packets;
}
const pcm=f=>run(ff,['-v','error','-i',f,'-map','0:a:0','-f','s16le','-']);
const clock=info=>info.frames.map(f=>f.best_effort_timestamp);
(async()=>{
 const c=await launch(),p=c.page;
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.click('#project-new');
  await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
  const dl=path.join(c.store,'download');fs.mkdirSync(dl);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dl});
  const upload=async(mode,file,status)=>{
   const posted=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/assets');
   await (await p.$('#media-'+mode+'-input')).uploadFile(file);
   const res=await posted;assert.equal(res.status(),status,await p.$eval('#project-status',e=>e.textContent));
  };
  for(const mode of ['pq','hlg']){
   const source=path.join(c.store,mode+'-VFR.mov');chart(source,mode);
   const original=fs.readFileSync(source),orig=video(source);


   assert.equal(orig.stream.time_base,'1/120000');
   assert.deepEqual(clock(orig),ticks.map(n=>n*1000),'independent sparse presentation times');
   await upload(mode,source,201);
   const label=mode+'-VFR [SDR].mp4', selector='.asset-card[data-asset-id]';
   await p.waitForFunction((sel,n)=>[...document.querySelectorAll(sel)].some(e=>e.querySelector('.asset-name').textContent===n),{},selector,label);
   const id=await p.$$eval(selector,(es,n)=>es.find(e=>e.querySelector('.asset-name').textContent===n).dataset.assetId,label);
   const destination=path.join(c.store,'media',id+'.mp4'),copy=video(destination),want=['bt709','bt709','bt709','tv','yuv420p'];
   assert.deepEqual(clock(copy),clock(orig));
   assert.equal(copy.stream.duration_ts,orig.stream.duration_ts);
   assert.equal(copy.stream.time_base,orig.stream.time_base);
   assert.deepEqual(codes.map(k=>copy.stream[k]),want);
   for(const frame of copy.frames)assert.deepEqual(codes.map(k=>frame[k]),want);
   assert.deepEqual(packets(source),packets(destination));
   assert.deepEqual(pcm(source),pcm(destination));
   const out=run(ff,['-v','error','-i',destination,'-an','-fps_mode','passthrough','-pix_fmt','yuv420p','-f','rawvideo','-']);
   assert.equal(out.length,w*h*1.5*ticks.length);
   const seen=nits.map((_,i)=>out[i*w*h*1.5+32*w+64]);
   const deviation=Math.max(...nits.map((n,i)=>Math.abs(expected(n)-seen[i])));
   assert.ok(deviation<=4,JSON.stringify({mode,seen,expected:nits.map(expected),deviation}));
   await p.$eval('[data-asset-id="'+id+'"] .asset-info',e=>e.click());
   await p.click('#source-metadata summary');
   await p.click('.source-download-'+mode+'-sdr');
   const downloaded=path.join(dl,label);
   for(let i=0;i<80&&!fs.existsSync(downloaded);i++)await new Promise(r=>setTimeout(r,60));
   assert.ok(fs.readFileSync(downloaded).equals(fs.readFileSync(destination)));
   await p.click('#source-close');
   assert.ok(fs.readFileSync(source).equals(original));
   console.log(mode,JSON.stringify({pts:clock(copy),duration:copy.stream.duration_ts,audioPackets:packets(destination).length,seen,deviation}));
  }
  const shifted=path.join(c.store,'nonzero.mov');chart(shifted,'pq',0.02);
  const before=fs.readdirSync(path.join(c.store,'media')).sort();
  await upload('pq',shifted,400);
  assert.deepEqual(fs.readdirSync(path.join(c.store,'media')).sort(),before);
  assert.deepEqual(c.errors,[]);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
