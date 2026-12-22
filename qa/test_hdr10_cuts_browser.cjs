'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',fp='/opt/homebrew/bin/ffprobe',fps=30;
const withAudio=process.env.CUT_STUDIO_HDR10_CUTS_PCM==='1';
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const run=(tool,args)=>execFileSync(tool,['-v','error',...args],{timeout:25000,maxBuffer:5*1024*1024});
const probe=(file,args)=>JSON.parse(run(fp,[...args,'-of','json',file]));
function make(file,level,peak,audio){
 const md='G(13250,34500)B(7500,3000)R(34000,16000)WP(15635,16450)L('+peak*10000+',50)';
 run(ff,['-f','lavfi','-i','nullsrc=s=1280x720:r=30:d=0.5,format=yuv420p10le,geq=lum='+level+'+10*N+floor(X/320)*100:cb=512:cr=512',
  ...(audio?['-f','lavfi','-i','aevalsrc=sin(2*PI*'+(level+277)+'*t)*0.1|sin(2*PI*'+(level+491)+'*t)*0.2:s=48000:d=0.5','-c:a','aac']:[]),
  '-c:v','libx265','-threads','1','-x265-params',
  'pools=1:frame-threads=1:log-level=error:lossless=1:bframes=0:keyint=4:min-keyint=4:scenecut=0:open-gop=0:colorprim=9:transfer=16:colormatrix=9:hdr10=1:master-display='+md+':max-cll='+peak+',400',
  '-tag:v','hvc1','-color_range','tv','-color_primaries','bt2020','-color_trc','smpte2084','-colorspace','bt2020nc',
  '-movflags','+write_colr+faststart',file]);
}
const packets=file=>probe(file,['-select_streams','v:0','-show_packets','-show_entries','packet=pts,dts,duration,flags,data_hash',
 '-show_data_hash','sha256']).packets;
const decoded=file=>run(ff,['-i',file,'-map','0:v:0','-pix_fmt','yuv420p10le','-f','framemd5','-'])
 .toString().split('\n').filter(x=>/^\s*0,/.test(x)).map(line=>line.split(',').at(-1).trim());
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const sources=['first.mp4','second.mp4','different-hdr.mp4',...(withAudio?['silent.mp4']:[])].map(x=>path.join(c.store,x));
  make(sources[0],100,1000,withAudio);make(sources[1],500,1000,withAudio);make(sources[2],300,4000,withAudio);
  if(withAudio)make(sources[3],100,1000,false);
  const original=sources.map(f=>fs.readFileSync(f));
  const send=(route,body,file)=>fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':file?'application/octet-stream':'application/json',
    ...(file?{'X-Filename':path.basename(file),'X-Color-Conversion':'pq-hdr10-retain-with-sdr-v1'}:{})},body:file?body:JSON.stringify(body)});
  const assets=[];
  for(let i=0;i<sources.length;i++){
   const r=await send('assets',original[i],sources[i]);assert.equal(r.status,201,await r.clone().text());
   assets.push((await r.json()).asset);
  }
  const bounds=[[4,4],[8,5]],id='hdr10-hard-cut',name='HDR hard cuts',project={version:1,id,name,width:1280,height:720,fps,
   assets:assets.slice(0,2),tracks:[{id:'v',type:'visual',name:'V'}],
   clips:bounds.map(([s,n],i)=>({id:'clip-'+i,kind:'video',assetId:assets[i].id,trackId:'v',
    start:i===0?0:bounds[0][1]/fps,sourceIn:s/fps,duration:n/fps}))};
  assert.ok((await send('save',project)).ok);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(name=>document.querySelector('#project-name').value===name&&document.querySelectorAll('.tl-clip').length===2,{},name);
  const wrapped=p.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/render'));
  await p.click('#export-format-open');await p.$eval('#export-hdr10-cuts',e=>e.click());
  const receipt=await wrapped;assert.equal(receipt.status(),202);
  const jobFor=async id=>p.waitForFunction(async token=>{
   const job=await fetch('/api/render/'+token).then(r=>r.json());
   return ['complete','failed'].includes(job.state)?job:false;
  },{timeout:26000,polling:100},id).then(x=>x.jsonValue());
  const job=await jobFor((await receipt.json()).id);
  assert.equal(job.state,'complete',JSON.stringify(job));
  const out=path.join(c.store,'exports',job.filename);
  const streams=probe(out,['-show_streams']).streams;
  assert.equal(streams.length,withAudio?2:1);assert.equal(streams[0].pix_fmt,'yuv420p10le');
  assert.equal(streams[0].codec_tag_string,'hvc1');assert.equal(streams[0].color_transfer,'smpte2084');
  const reference=bounds.flatMap(([s,n],i)=>packets(sources[i]).slice(s,s+n));
  const ticks=reference[0].duration;
  assert.deepEqual(packets(out),reference.map((row,i)=>({...row,pts:i*ticks,dts:i*ticks})));
  const gotFrames=decoded(out);
  const chosen=bounds.flatMap(([s,n],i)=>decoded(sources[i]).slice(s,s+n));
  assert.equal(new Set(chosen).size,9);
  assert.deepEqual(gotFrames,chosen);
  const frames=probe(out,['-select_streams','v:0','-show_frames']).frames;
  for(const t of frames){
   assert.ok(t.side_data_list?.some(s=>s.side_data_type==='Mastering display metadata'&&s.max_luminance==='10000000/10000'));
   assert.ok(t.side_data_list?.some(s=>s.side_data_type==='Content light level metadata'&&s.max_content===1000&&s.max_average===400));
  }
  const pcm=file=>run(ff,['-i',file,'-map','0:a:0','-c:a','pcm_f32le','-f','f32le','-']);
  const stride=1600*2*4, sampleSlice=(source,s,n)=>pcm(source).subarray(s*stride,(s+n)*stride);
  const refAudio=withAudio?Buffer.concat(bounds.map(([s,n],i)=>sampleSlice(sources[i],s,n))):null;
  if(withAudio){
   assert.ok(out.endsWith('.mov'));
   assert.deepEqual(pcm(out),refAudio);
   assert.equal(streams[1].codec_name,'pcm_f32le');
   assert.equal(streams[1].start_pts,0);assert.equal(streams[1].duration_ts,14400);
   assert.equal(streams[1].channel_layout,'stereo');
  }else assert.ok(out.endsWith('.mp4'));
  const dir=path.join(c.store,'dl');fs.mkdirSync(dir);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
  await p.waitForSelector('#export-link:not([hidden])');await p.$eval('#export-link',e=>e.click());
  for(let i=0;i<100&&!fs.existsSync(path.join(dir,job.filename));i++)await sleep(25);
  assert.deepEqual(fs.readFileSync(path.join(dir,job.filename)),fs.readFileSync(out));
  const before=fs.readdirSync(path.join(c.store,'exports')).sort();
  const exportFormat='hdr10HardCuts';
  const mixed=await send('render',{...project,exportFormat,assets:[assets[0],assets[2]],clips:project.clips.map((x,i)=>i?{...x,assetId:assets[2].id}:x)});
  assert.equal(mixed.status,202);
  const mismatch=await jobFor((await mixed.json()).id);
  assert.equal(mismatch.state,'failed');assert.match(mismatch.error,/표시 정보/);
  if(withAudio){
   const mismatchedAudio=await send('render',{...project,exportFormat,assets:[assets[0],assets[3]],
     clips:project.clips.map((x,i)=>i?{...x,assetId:assets[3].id}:x)});
   assert.equal(mismatchedAudio.status,202);
   const rejectedAudio=await jobFor((await mismatchedAudio.json()).id);
   assert.equal(rejectedAudio.state,'failed');assert.match(rejectedAudio.error,/채널 구성/);
  }
  const gap=await send('render',{...project,exportFormat,clips:project.clips.map((x,i)=>i?{...x,start:5/fps}:x)});
  assert.equal(gap.status,400);
  assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')).sort(),before);
  const third={id:'clip-2',kind:'video',assetId:assets[0].id,trackId:'v',start:9/fps,sourceIn:12/fps,duration:2/fps};
  const triplet=await send('render',{...project,exportFormat,clips:[...project.clips,third]});
  assert.equal(triplet.status,202);
  const triJob=await jobFor((await triplet.json()).id);
  assert.equal(triJob.state,'complete',JSON.stringify(triJob));
  assert.deepEqual(decoded(path.join(c.store,'exports',triJob.filename)),chosen.concat(decoded(sources[0]).slice(12,14)));
  if(withAudio)assert.deepEqual(pcm(path.join(c.store,'exports',triJob.filename)),
    Buffer.concat([refAudio,sampleSlice(sources[0],12,2)]));
  assert.deepEqual(sources.map(f=>fs.readFileSync(f)),original);
  assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome HDR10 hard cuts: two distinct originals; two and three cuts, nine primary native 10-bit frames and identical HEVC packets; exact zero-based PTS/DTS, original mastering/CLL, mismatch or gap refused.'+(withAudio?' Exact stereo PCM 14,400/17,600 samples per channel.':''));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
