'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',fp='/opt/homebrew/bin/ffprobe';
const mode='pq-hdr10-retain-with-sdr-v1',preset='hdr10SourceTrim',n=15,start=4,count=7;
const withAudio=process.env.CUT_STUDIO_HDR10_TRIM_PCM==='1';
const stereo=process.env.CUT_STUDIO_HDR10_TRIM_STEREO==='1';
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const run=(tool,args)=>execFileSync(tool,['-v','error',...args],{timeout:30000,maxBuffer:5*1024*1024});
const probe=(file,args)=>JSON.parse(run(fp,[...args,'-of','json',file]));
function source(file,bframes=0,audio=false){
 const names='G(13250,34500)B(7500,3000)R(34000,16000)WP(15635,16450)L(10000000,50)';
 run(ff,['-f','lavfi','-i','nullsrc=s=1280x720:r=30:d=0.5,format=yuv420p10le,geq=lum=150+30*N+floor(X/320)*120:cb=512:cr=512',
  ...(audio?['-f','lavfi','-i',(stereo?'aevalsrc=sin(2*PI*413*t)*0.1|sin(2*PI*669*t)*0.2:s=48000:d=0.5':'sine=frequency=413:sample_rate=48000:d=0.5'),'-c:a','aac']:[]),
  '-t','0.5','-c:v','libx265','-threads','1','-x265-params',
  'pools=1:frame-threads=1:log-level=error:lossless=1:bframes='+bframes+':keyint=4:min-keyint=4:scenecut=0:open-gop=0:colorprim=9:transfer=16:colormatrix=9:hdr10=1:master-display='+names+':max-cll=1000,400',
  '-tag:v','hvc1','-color_range','tv','-color_primaries','bt2020','-color_trc','smpte2084','-colorspace','bt2020nc',
  '-movflags','+write_colr+faststart',file]);
}
const packets=file=>probe(file,['-select_streams','v:0','-show_packets','-show_entries',
 'packet=pts,dts,duration,flags,data_hash','-show_data_hash','sha256']).packets;
const decoded=file=>run(ff,['-i',file,'-map','0:v:0','-pix_fmt','yuv420p10le','-f','framemd5','-'])
 .toString().split('\n').filter(x=>/^\s*0,/.test(x)).map(line=>line.split(',').at(-1).trim());
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const input=path.join(c.store,'silent-hdr.mp4');source(input,0,withAudio);
  const original=fs.readFileSync(input);
  const post=(route,data,file)=>fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':path.basename(file),'X-Color-Conversion':mode}:{})},body:file?data:JSON.stringify(data)});
  const res=await post('assets',original,input);assert.equal(res.status,201,await res.clone().text());
  const {asset}=await res.json();
  assert.deepEqual(asset.nativeHdr10.trimStartFrames,[0,4,8,12]);
  const project={version:1,id:'hdr-trim',name:'HDR10 cut',width:1280,height:720,fps:30,
   assets:[asset],tracks:[{id:'v',type:'visual',name:'V'}],
   clips:[{id:'cut',trackId:'v',kind:'video',assetId:asset.id,start:0,sourceIn:start/30,duration:count/30}]};
  assert.ok((await post('save',project)).ok);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),project.id);await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(name=>document.querySelector('#project-name').value===name&&document.querySelectorAll('.tl-clip').length===1,{},project.name);
  await p.waitForSelector('.asset-card[data-asset-id="'+asset.id+'"] .asset-info');
  await p.$eval('.asset-card[data-asset-id="'+asset.id+'"] .asset-info',e=>e.click());
  await p.waitForSelector('#source-overlay[open]');
  assert.match(await p.$eval('#source-metadata-values',e=>e.textContent),/HDR10 시작 가능 프레임.*0, 4, 8, 12/);
  await p.click('#source-close');await p.waitForFunction(()=>!document.querySelector('#source-overlay').open);
  const rendered=p.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/render'));
  await p.click('#export-format-open');await p.$eval('#export-hdr10-trim',e=>e.click());
  const r=await rendered;
  assert.equal(r.status(),202);
  const get=async id=>p.waitForFunction(async id=>{
    const j=await fetch('/api/render/'+id).then(x=>x.json());
    return ['complete','failed'].includes(j.state)?j:false;
   },{timeout:25000,polling:100},id).then(x=>x.jsonValue());
  const job=await get((await r.json()).id);
  assert.equal(job.state,'complete',JSON.stringify(job));
  const result=path.join(c.store,'exports',job.filename);
  const inPackets=packets(input),offset=inPackets[start].pts;
  assert.equal(inPackets.length,n);assert.ok(inPackets[start].flags.startsWith('K'));
  assert.deepEqual(packets(result),inPackets.slice(start,start+count).map(q=>({...q,pts:q.pts-offset,dts:q.dts-offset})));
  assert.deepEqual(decoded(result),decoded(input).slice(start,start+count));
  const f=probe(result,['-show_streams','-show_frames']);
  assert.equal(f.streams.length,withAudio?2:1);assert.equal(f.streams[0].codec_name,'hevc');
  assert.equal(f.frames.filter(x=>x.media_type==='video').length,count);
  for(const frame of f.frames.filter(x=>x.media_type==='video')){
   assert.equal(frame.pix_fmt,'yuv420p10le');assert.equal(frame.color_transfer,'smpte2084');
   assert.ok(frame.side_data_list?.some(row=>row.side_data_type==='Mastering display metadata'&&row.max_luminance==='10000000/10000'));
   assert.ok(frame.side_data_list?.some(row=>row.side_data_type==='Content light level metadata'&&row.max_content===1000&&row.max_average===400));
  }
  if(withAudio){
   assert.ok(result.endsWith('.mov'));
   const a=f.streams[1];
   assert.equal(a.codec_name,'pcm_f32le');assert.equal(a.sample_rate,'48000');
   assert.equal(a.channels,stereo?2:1);assert.equal(a.start_pts,0);assert.equal(a.duration_ts,count*1600);
   const pcm=file=>run(ff,['-i',file,'-map','0:a:0','-c:a','pcm_f32le','-f','f32le','-']);
   const stride=1600*4*(stereo?2:1);
   assert.deepEqual(pcm(result),pcm(input).subarray(start*stride,(start+count)*stride));
   assert.equal(pcm(result).length,count*stride);
  }else assert.ok(result.endsWith('.mp4'));
  const dir=path.join(c.store,'download');fs.mkdirSync(dir);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
  await p.waitForSelector('#export-link:not([hidden])');await p.$eval('#export-link',e=>e.click());
  for(let i=0;i<100&&!fs.existsSync(path.join(dir,job.filename));i++)await sleep(25);
  assert.deepEqual(fs.readFileSync(path.join(dir,job.filename)),fs.readFileSync(result));
  const before=fs.readdirSync(path.join(c.store,'exports')).sort();
  const slow=await post('render',{...project,exportFormat:preset,clips:[{...project.clips[0],sourceIn:(start+1)/30}]});
  assert.equal(slow.status,202);assert.equal((await get((await slow.json()).id)).state,'failed');
  assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')).sort(),before);
  for(const [label,bframes,audio] of [['B-frames',2,false]]){
   const file=path.join(c.store,label+'.mp4');source(file,bframes,audio);
   const retained=await post('assets',fs.readFileSync(file),file);assert.equal(retained.status,201,await retained.clone().text());
   const {asset}=await retained.json();
   const denied=await post('render',{...project,assets:[asset],clips:[{...project.clips[0],assetId:asset.id}],exportFormat:preset});
   if(audio)assert.equal(denied.status,400);
   else{
    assert.equal(denied.status,202);
    assert.equal((await get((await denied.json()).id)).state,'failed');
   }
   assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')).sort(),before);
  }
  assert.deepEqual(original,fs.readFileSync(input));
  assert.deepEqual(c.errors,[]);
  console.log('Actual HDR10 720p30 keyframe trim: source frames 4–10 exact 10-bit pixels and HEVC payload, PTS/DTS rebased to zero, static metadata retained; non-key/B refused. '+(withAudio?'11,200 exact native decoded AAC samples in float PCM MOV.':'Silent MP4 baseline.'));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
