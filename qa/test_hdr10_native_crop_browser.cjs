'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',fp='/opt/homebrew/bin/ffprobe',w=1280,h=720,n=12,lo=3,count=5,plane=w*h;
const run=(tool,args)=>execFileSync(tool,['-v','error',...args],{timeout:25000,maxBuffer:20*1024*1024});
const raw=(file,start,count)=>run(ff,['-i',file,'-map','0:v:0','-vf',`trim=start_frame=${start}:end_frame=${start+count}`,
 '-fps_mode:v','passthrough','-pix_fmt','yuv420p10le','-f','rawvideo','-']);
const probe=(file,args)=>JSON.parse(run(fp,[...args,'-of','json',file]));
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const source=path.join(c.store,'code-chart-pq.mp4');
  const md='G(13250,34500)B(7500,3000)R(34000,16000)WP(15635,16450)L(10000000,50)';
  run(ff,['-f','lavfi','-i',"nullsrc=s=1280x720:r=30:d=0.4,format=yuv420p10le,geq=lum='if(lt(X,320),72+N,if(lt(X,640),465+N,if(lt(X,960),712+N,920+N)))':cb='310+floor(X/160)*66+N':cr='720-floor(X/160)*55-N'",
   '-c:v','libx265','-threads','1','-x265-params','pools=1:frame-threads=1:log-level=error:lossless=1:bframes=0:keyint=4:min-keyint=4:scenecut=0:open-gop=0:colorprim=9:transfer=16:colormatrix=9:chromaloc=0:hdr10=1:master-display='+md+':max-cll=1000,400',
   '-tag:v','hvc1','-color_range','tv','-color_primaries','bt2020','-color_trc','smpte2084','-colorspace','bt2020nc','-movflags','+write_colr+faststart',source]);
  const original=fs.readFileSync(source);
  const post=(route,body,file)=>fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local',
     'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':path.basename(file),'X-Color-Conversion':'pq-hdr10-retain-with-sdr-v1'}:{})},body:file?body:JSON.stringify(body)});
  const load=await post('assets',original,source);assert.equal(load.status,201,await load.clone().text());
  const {asset}=await load.json();
  const project={id:'native-hdr-crop',name:'Native HDR crop',version:1,width:w,height:h,fps:30,assets:[asset],
    tracks:[{id:'v',type:'visual',name:'V'}],clips:[{id:'first',trackId:'v',kind:'video',assetId:asset.id,
    start:0,sourceIn:lo/30,duration:count/30,cropLeft:80/w,cropRight:96/w,cropTop:60/h,cropBottom:76/h}]};
  assert.ok((await post('save',project)).ok);
  await p.goto(c.info,{waitUntil:'domcontentloaded'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),project.id);
  await p.reload({waitUntil:'domcontentloaded'});await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},project.name);
  const rendered=p.waitForResponse(r=>r.url().endsWith('/api/render')&&r.request().method()==='POST');
  await p.click('#export-format-open');await p.$eval('#export-hdr10-native-crop',e=>e.click());
  const request=await rendered;assert.equal(request.status(),202,await request.text());
  const job=await p.waitForFunction(async id=>{
   const j=await fetch('/api/render/'+id).then(r=>r.json());return ['complete','failed'].includes(j.state)?j:false;
  },{polling:100,timeout:27000},(await request.json()).id).then(x=>x.jsonValue());
  assert.equal(job.state,'complete',JSON.stringify(job));
  const out=path.join(c.store,'exports',job.filename);
  const output=probe(out,['-show_streams','-show_frames']),v=output.streams[0];
  assert.equal(output.streams.length,1);
  assert.deepEqual([v.profile,v.pix_fmt,v.color_primaries,v.color_transfer,v.color_space,v.color_range,v.chroma_location],
    ['Main 10','yuv420p10le','bt2020','smpte2084','bt2020nc','tv','left']);
  assert.equal(output.frames.length,count);
  for(const [i,f] of output.frames.entries()){
   assert.equal(f.best_effort_timestamp,i*1000);
   const mastering=f.side_data_list.find(m=>m.side_data_type==='Mastering display metadata');
   assert.deepEqual([mastering.red_x,mastering.green_y,mastering.white_point_x,mastering.max_luminance,mastering.min_luminance],
    ['34000/50000','34500/50000','15635/50000','10000000/10000','50/10000']);
   const cll=f.side_data_list.find(m=>m.side_data_type==='Content light level metadata');
   assert.deepEqual([cll.max_content,cll.max_average],[0,0]);
  }
  const originalRaw=raw(source,lo,count),actual=raw(out,0,count);
  assert.equal(originalRaw.length,count*plane*3);assert.equal(actual.length,originalRaw.length);
  const wanted=Buffer.alloc(actual.length),sample=Buffer.from([64,0]),neutral=Buffer.from([0,2]);
  for(let f=0;f<count;f++){
   const first=f*plane*3;
   wanted.fill(sample,first,first+plane*2);wanted.fill(neutral,first+plane*2,first+plane*3);
   const geometry=[[0,1280,80,60,1184,644],[plane*2,640,40,30,592,322],[plane*2+plane/2,640,40,30,592,322]];
   for(const [offset,width,left,top,right,bottom] of geometry)
    for(let y=top;y<bottom;y++){
     const begin=first+offset+2*(y*width+left);originalRaw.copy(wanted,begin,begin,begin+2*(right-left));
    }
  }
  assert.ok(actual.equals(wanted),'all independent native 10-bit luma/chroma words must match');
  const nearPeak=actual.readUInt16LE(2*(200*w+1050));assert.ok(nearPeak>900&&nearPeak<940&&nearPeak%4!==0,nearPeak);
  const dir=path.join(c.store,'download');fs.mkdirSync(dir);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
  await p.waitForSelector('#export-link:not([hidden])');await p.$eval('#export-link',e=>e.click());
  const downloaded=path.join(dir,job.filename);
  for(let i=0;i<100&&!fs.existsSync(downloaded);i++)await new Promise(r=>setTimeout(r,25));
  assert.deepEqual(fs.readFileSync(downloaded),fs.readFileSync(out));
  for(const patch of [{cropLeft:81/w},{opacity:.8}]){
   const denied=await post('render',{...project,exportFormat:'hdr10NativeCrop',clips:[{...project.clips[0],...patch}]});assert.equal(denied.status,400);
  }
  assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')),[job.filename]);
  assert.deepEqual(fs.readFileSync(source),original);
  assert.equal(lo%4!==0,true,'non-keyframe source in');
  console.log(JSON.stringify({actualMacDownload:true,frames:count,exactSampleWords:actual.length/2,
   nativeMain10:true,masteringDisplayExact:true,contentLightUnknown:true,nearPeak,nonKeyframeSourceIn:lo}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
