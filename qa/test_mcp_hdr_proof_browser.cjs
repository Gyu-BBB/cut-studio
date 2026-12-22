'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',fp='/opt/homebrew/bin/ffprobe',py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const w=1280,h=720,n=6;
const run=(tool,args,input)=>execFileSync(tool,['-v','error',...args],{input,timeout:25000,maxBuffer:8*1024*1024});
const probe=(file,args)=>JSON.parse(run(fp,[...args,'-of','json',file]));
function source(file){
 const names='G(13250,34500)B(7500,3000)R(34000,16000)WP(15635,16450)L(10000000,50)';
 run(ff,['-f','lavfi','-i','nullsrc=s=1280x720:r=30:d=0.2,format=yuv420p10le,geq=lum=200+25*N+floor(X/320)*120:cb=512:cr=512',
  '-f','lavfi','-i','sine=frequency=413:sample_rate=48000:d=0.2','-t','0.2','-c:v','libx265','-threads','1','-x265-params',
  'pools=1:frame-threads=1:log-level=error:lossless=1:bframes=2:colorprim=9:transfer=16:colormatrix=9'+':hdr10=1:master-display='+names+':max-cll=1000,400',
  '-tag:v','hvc1','-color_range','tv','-color_primaries','bt2020','-color_trc','smpte2084','-colorspace','bt2020nc',
  '-c:a','aac','-ac','2','-movflags','+write_colr+faststart',file]);
}
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page,id='hdr-proof-fixture';
 try{
  const original=path.join(c.store,'private-hdr-recording.mp4');source(original);
  const post=(route,data)=>fetch(c.info+'api/'+route,{method:'POST',
   headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(data)});
  assert.ok((await post('save',{version:1,id,name:id,width:w,height:h,fps:30,assets:[],
   tracks:[{id:'v',type:'visual',name:'V1'}],clips:[]})).ok);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
  const receipt=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/assets'&&r.request().method()==='POST');
  await (await p.$('#media-hdr10-input')).uploadFile(original);
  assert.equal((await receipt).status(),201);
  await p.waitForSelector('.asset-card');const aid=await p.$eval('.asset-card',el=>el.dataset.assetId);
  await p.$eval('.asset-card .asset-add',e=>e.click());await p.waitForSelector('.tl-clip[data-kind="video"]');
  const saving=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.request().method()==='POST');
  await p.click('#project-save');assert.ok((await saving).ok());
  const name=id+'.cutstudio.json',saved=path.join(c.store,'projects',name),
   master=path.join(c.store,'hdr10-originals',aid+'.mp4'),edit=path.join(c.store,'media',aid+'.mp4');
  for(const dir of ['projects','media','hdr10-originals'])fs.chmodSync(path.join(c.store,dir),0o700);
  const originals=[saved,master,edit].map(f=>fs.readFileSync(f));
  assert.deepEqual(originals[1],fs.readFileSync(original));
  const sdk=(root,...failure)=>JSON.parse(execFileSync(py,['-B','qa/test_mcp_hdr_proof_bridge.py',root,id,aid,...failure],{
   env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:45000}));
  const reported=sdk(c.store);
  assert.deepEqual(reported,{kind:'approved_native_hdr_proof',width:w,height:h,fps:30,frameCount:n,
   sourceProfile:'BT.2020 PQ HDR10 Main10',copyProfile:'Rec.709 SDR 8-bit',masteringPeakNits:1000,maxContentNits:1000,
   maxAverageNits:400,referencePeakNits:1000,hasAudio:true,nativeCopyByteMatch:true});
  const fake=path.join(c.store,'altered-edit-proof');
  fs.mkdirSync(fake,{mode:0o700});for(const d of ['projects','media','hdr10-originals'])fs.mkdirSync(path.join(fake,d),{mode:0o700});
  fs.copyFileSync(saved,path.join(fake,'projects',name));fs.copyFileSync(master,path.join(fake,'hdr10-originals',aid+'.mp4'));
  fs.copyFileSync(path.join(c.store,'media',aid+'.json'),path.join(fake,'media',aid+'.json'));
  run(ff,['-i',edit,'-map','0','-c','copy','-metadata','comment=qa alternate copy bytes',path.join(fake,'media',aid+'.mp4')]);
  assert.equal(sdk(fake,'HDR_PROOF_COPY_NOT_EQUIVALENT'),null);
  const streams=f=>probe(f,['-select_streams','v:0','-show_frames']).frames;
  const hdrFrames=streams(master),sdrFrames=streams(edit);
  assert.equal(hdrFrames.length,6);assert.equal(sdrFrames.length,6);
  for(const frame of hdrFrames){
   assert.deepEqual([frame.color_primaries,frame.color_transfer,frame.color_space,frame.pix_fmt],
    ['bt2020','smpte2084','bt2020nc','yuv420p10le']);
   assert.ok(frame.side_data_list.some(x=>x.side_data_type==='Content light level metadata'&&x.max_average===400));
  }
  for(const frame of sdrFrames){
   assert.deepEqual([frame.color_primaries,frame.color_transfer,frame.color_space,frame.pix_fmt],
    ['bt709','bt709','bt709','yuv420p']);
   assert.ok(!(frame.side_data_list||[]).some(x=>/mastering|light level/i.test(x.side_data_type)));
  }
  function pixels(file,hdr,x){
   const result=run(ff,['-i',file,'-map','0:v:0','-an','-vf','crop=2:2:'+x+':360','-pix_fmt',hdr?'yuv420p10le':'yuv420p','-f','rawvideo','pipe:1']);
   const bytes=hdr?12:6,count=result.length/bytes;
   return Array.from({length:count},(_,i)=>hdr?result.readUInt16LE(i*bytes):result[i*bytes]);
  }
  const pq=pixels(master,true,480);assert.deepEqual(pq,[320,345,370,395,420,445]);
  const sdr=pixels(edit,false,480);
  assert.equal(sdr.length,6);assert.ok(sdr.every((y,i)=>y>=16&&y<=235&&(i===0||y>sdr[i-1])),JSON.stringify(sdr));
  const audio=asset=>run(ff,['-i',asset,'-map','0:a:0','-c:a','pcm_s24le','-f','s24le','pipe:1']);
  assert.deepEqual(audio(master),audio(edit));
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-kind="video"]');
  await p.$eval('.asset-card .asset-info',e=>e.click());
  await p.waitForSelector('#source-overlay[open]');
  assert.deepEqual([saved,master,edit].map(f=>fs.readFileSync(f)),originals);
  assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')),[]);
  assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({reported,pqPatch:pq,sdrPatch:sdr,copyAudioExact:true}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
