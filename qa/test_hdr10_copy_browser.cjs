'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',fp='/opt/homebrew/bin/ffprobe';
const w=1280,h=720,n=6;
const mode='pq-hdr10-retain-with-sdr-v1';
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const run=(tool,args,input)=>execFileSync(tool,['-v','error',...args],{input,timeout:25000,maxBuffer:8*1024*1024});
const probe=(file,args)=>JSON.parse(run(fp,[...args,'-of','json',file]));
function source(file,hdr=true){
 const names='G(13250,34500)B(7500,3000)R(34000,16000)WP(15635,16450)L(10000000,50)';
 run(ff,['-f','lavfi','-i','nullsrc=s=1280x720:r=30:d=0.2,format=yuv420p10le,geq=lum=200+25*N+floor(X/320)*120:cb=512:cr=512',
  '-f','lavfi','-i','sine=frequency=413:sample_rate=48000:d=0.2','-t','0.2','-c:v','libx265','-threads','1','-x265-params',
  'pools=1:frame-threads=1:log-level=error:lossless=1:bframes=2:colorprim=9:transfer=16:colormatrix=9'+(hdr?':hdr10=1:master-display='+names+':max-cll=1000,400':''),
  '-tag:v','hvc1','-color_range','tv','-color_primaries','bt2020','-color_trc','smpte2084','-colorspace','bt2020nc',
  '-c:a','aac','-ac','2','-movflags','+write_colr+faststart',file]);
}
const fingerprint=file=>{const result=probe(file,['-show_streams','-show_packets','-show_entries',
 'stream=codec_name,codec_tag_string,width,height,time_base,start_pts,duration_ts,color_primaries,color_transfer,color_space,color_range,pix_fmt,extradata_hash:packet=stream_index,pts,dts,duration,data_hash,flags:packet_side_data=side_data_type,skip_samples,discard_padding','-show_data_hash','sha256']);
 for(const stream of result.streams)delete stream.tags;
 return result;
};
const vid=file=>run(ff,['-i',file,'-map','0:v:0','-pix_fmt','yuv420p10le','-fps_mode','passthrough','-f','framemd5','-']).toString().split('\n').filter(x=>/^\s*0,/.test(x));
const pcm=file=>run(ff,['-i',file,'-map','0:a:0','-c:a','pcm_s24le','-f','s24le','-']);
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const input=path.join(c.store,'hdr10-master.mp4'),flat=path.join(c.store,'plain-pq.mp4');
  source(input);source(flat,false);
  const bytes=fs.readFileSync(input);
  const send=(route,data,file)=>fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':path.basename(file),'X-Color-Conversion':mode}:{})},body:file?data:JSON.stringify(data)});
  const no=await send('assets',fs.readFileSync(flat),flat);
  assert.equal(no.status,400);
  const name='HDR untouched',id='hdr-safe-sample',media=path.join(c.store,'media');
  assert.ok((await send('save',{version:1,id,name,width:w,height:h,fps:30,assets:[],tracks:[{id:'v',type:'visual',name:'V1'}],clips:[]})).ok);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},name);
  const uploaded=p.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/assets'));
  await (await p.$('#media-hdr10-input')).uploadFile(input);
  const response=await uploaded;
  assert.equal(response.status(),201,await p.$eval('#project-status',e=>e.textContent));
  await p.waitForSelector('.asset-card');
  const assetId=await p.$eval('.asset-card',e=>e.dataset.assetId);
  const asset=JSON.parse(fs.readFileSync(path.join(media,assetId+'.json')));
  assert.equal(asset.nativeHdr10.frameCount,n);
  assert.equal(asset.sourceColor.color_primaries,'bt709');
  assert.deepEqual(fs.readFileSync(path.join(c.store,'hdr10-originals',asset.id+'.mp4')),bytes);
  assert.equal(probe(path.join(media,asset.id+'.mp4'),['-show_streams']).streams[0].codec_name,'h264');
  await p.waitForSelector('.asset-card[data-asset-id="'+asset.id+'"] .asset-add');
  await p.$eval('.asset-card[data-asset-id="'+asset.id+'"] .asset-add',e=>e.click());
  const sel='.tl-clip[data-kind=video]';await p.waitForSelector(sel);
  await p.$eval(sel,e=>e.focus());await p.keyboard.press('Enter');
  // Canonical full original source length (asset insertion may choose a default range).
  const save=p.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/save'));
  await p.click('#project-save');assert.equal((await save).status(),200);
  const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  assert.equal(saved.clips[0].duration,n/30);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector(sel);
  const render=p.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/render'));
  await p.click('#export-format-open');await p.$eval('#export-hdr10-source',e=>e.click());
  const request=await render;assert.equal(request.status(),202);
  const jobId=(await request.json()).id;
  const finished=await p.waitForFunction(async id=>{
   const job=await fetch('/api/render/'+id).then(x=>x.json());
   return ['complete','failed'].includes(job.state)?job:false;
  },{timeout:20000,polling:100},jobId).then(x=>x.jsonValue());
  assert.equal(finished.state,'complete',JSON.stringify(finished));
  const out=path.join(c.store,'exports',finished.filename);
  assert.deepEqual(fingerprint(out),fingerprint(input));
  assert.equal(vid(out).length,n);assert.deepEqual(vid(out),vid(input));
  assert.deepEqual(pcm(out),pcm(input));
  const frames=probe(out,['-select_streams','v:0','-show_frames']).frames;
  for(const f of frames){
   assert.equal(f.color_transfer,'smpte2084');assert.equal(f.pix_fmt,'yuv420p10le');
   assert.ok(f.side_data_list?.some(row=>row.side_data_type==='Mastering display metadata'&&row.max_luminance==='10000000/10000'));
   assert.ok(f.side_data_list?.some(row=>row.side_data_type==='Content light level metadata'&&row.max_content===1000&&row.max_average===400));
  }
  const dl=path.join(c.store,'download');fs.mkdirSync(dl);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dl});
  await p.waitForSelector('#export-link:not([hidden])');await p.$eval('#export-link',e=>e.click());
  for(let i=0;i<100&&!fs.existsSync(path.join(dl,finished.filename));i++)await sleep(25);
  assert.deepEqual(fs.readFileSync(path.join(dl,finished.filename)),fs.readFileSync(out));
  const exportFormat='hdr10SourceCopy';
  assert.equal((await send('render-range',{...saved,exportFormat,exportRange:{in:0,out:n/30}})).status,400);
  for(const changed of [
   {clips:[{...saved.clips[0],duration:(n-1)/30}]},
   {clips:[{...saved.clips[0],opacity:.5}]},
   {outputFps:25},{audioBitrateKbps:128}
  ])assert.equal((await send('render',{...saved,...changed,exportFormat})).status,400);
  const ordinary=await send('render',{...saved,exportFormat:'mp4'});
  assert.equal(ordinary.status,202,await ordinary.clone().text());
  const sdr=await p.waitForFunction(async id=>{
   const job=await fetch('/api/render/'+id).then(x=>x.json());
   return ['complete','failed'].includes(job.state)?job:false;
  },{timeout:20000,polling:100},(await ordinary.json()).id).then(x=>x.jsonValue());
  assert.equal(sdr.state,'complete',JSON.stringify(sdr));
  const sdrVideo=probe(path.join(c.store,'exports',sdr.filename),['-show_streams']).streams[0];
  assert.equal(sdrVideo.codec_name,'h264');assert.equal(sdrVideo.pix_fmt,'yuv420p');
  assert.ok(!['smpte2084','arib-std-b67'].includes(sdrVideo.color_transfer));
  assert.ok(!sdrVideo.side_data_list?.some(row=>/mastering|light level/i.test(row.side_data_type)));
  assert.deepEqual(fs.readFileSync(input),bytes);
  assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome 720p30 HDR10 export: six Main10 frames, AAC payload/timestamps/decoded PCM exact, static SEI exact, true download; edited and range rejected; regular MP4 remains ordinary 8-bit SDR.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
