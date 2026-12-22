const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const run=(cmd,args)=>execFileSync(cmd,args,{maxBuffer:16*1024*1024});
const probe=(file)=>JSON.parse(run(fp,['-v','error','-count_frames','-show_streams','-show_format','-of','json',file]));
const video=i=>i.streams.find(s=>s.codec_type==='video');
const audio=i=>i.streams.find(s=>s.codec_type==='audio');
const cases=[
 {name:'ProRes422.mov',encoder:'prores_ks',codec:'prores',pix:'yuv422p10le',audio:'pcm_s16le',color:'red',rgb:0,hz:421,tag:'01:02:03:04'},
 {name:'HEVCMain.mp4',encoder:'libx265',codec:'hevc',pix:'yuv420p',audio:'aac',color:'lime',rgb:1,hz:577},
 {name:'MXF422.mxf',encoder:'mpeg2video',codec:'mpeg2video',pix:'yuv422p',audio:'pcm_s16le',color:'blue',rgb:2,hz:733,tag:'10:11:12:13'},
];
function make(dir,c) {
 const file=path.join(dir,c.name), filter="color=black:s=320x180:r=24,drawbox=x=0:y=0:w=iw:h=ih:color="+c.color+":t=fill:enable='between(n,12,23)'";
 const meta=c.tag?['-timecode',c.tag]:['-tag:v','hvc1','-movflags','+faststart'];
 run(ff,['-v','error','-f','lavfi','-i',filter,'-f','lavfi','-i','sine=frequency='+c.hz+':sample_rate=48000','-t','1.5','-c:v',c.encoder,'-pix_fmt',c.pix,'-threads','2',...(
  c.codec==='hevc'?['-preset','ultrafast','-x265-params','log-level=error:pools=1']:[]),
  '-c:a',c.audio,...meta,file]);
 return file;
}
function tone(samples,hz,start,end) {
 let sum=0,quad=0;
 for(let i=start;i<end;i++){const v=samples.readFloatLE(i*4),phase=(2*Math.PI*hz*i)/8000;sum+=v*Math.sin(phase);quad+=v*Math.cos(phase);}
 return Math.hypot(sum,quad)*2/(end-start);
}
(async()=>{
 const c=await launch(),p=c.page;
 try {
  const paths=cases.map(x=>make(c.store,x));
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');
  await p.$eval('#new-project-form [name=name]',e=>e.value='Original codec matrix');
  await p.select('#new-project-form [name=profile]','1280x720');await p.select('#new-project-form [name=fps]','24');
  await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(...paths);
  await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===3,{timeout:60000});
  const ids=[];
  for(const [index,row] of cases.entries()){
   const id=await p.$$eval('.asset-card',(cards,name)=>cards.find(card=>card.querySelector('.asset-name')?.textContent===name)?.dataset.assetId,row.name);
   assert.ok(id);ids.push(id);
   const stored=JSON.parse(fs.readFileSync(path.join(c.store,'media',id+'.json')));
   const file=path.join(c.store,'media',stored.filename), i=probe(file);
   assert.ok(fs.readFileSync(file).equals(fs.readFileSync(paths[index])));
   assert.deepEqual([video(i).codec_name,video(i).pix_fmt,video(i).width,video(i).height,video(i).avg_frame_rate,+video(i).nb_read_frames,audio(i).codec_name],[row.codec,row.pix,320,180,'24/1',36,row.audio]);
   assert.equal(stored.sourceMetadata.audio[0].channels,1);
   if(row.tag)assert.equal(stored.sourceMetadata.timecode,row.tag);
   await p.click('.asset-card[data-asset-id="'+id+'"] .asset-info');
   await p.waitForFunction(()=>document.querySelector('#source-screen video')?.readyState>=2);
   const pixel=await p.$eval('#source-screen video',async v=>{
    await new Promise((resolve,reject)=>{
     const watchdog=setTimeout(()=>reject(Error('preview seek timeout')),6000);
     v.addEventListener('seeked',()=>{clearTimeout(watchdog);resolve();},{once:true});
     v.currentTime=.75;
    });
    const canvas=document.createElement('canvas');canvas.width=canvas.height=1;
    const ctx=canvas.getContext('2d');ctx.drawImage(v,0,0,1,1);
    return [...ctx.getImageData(0,0,1,1).data];
   });
   assert.ok(pixel[row.rgb]>200&&pixel.slice(0,3).filter((_,i)=>i!==row.rgb).every(x=>x<24),JSON.stringify({row:row.name,pixel}));
   await p.click('#source-metadata summary');
   const visible=await p.$eval('#source-metadata-values',e=>e.innerText);
   assert.ok(visible.includes(row.audio));if(row.tag)assert.ok(visible.includes(row.tag));
   const frame=(key,v)=>p.$eval('#three-'+key,(e,v)=>{e.value=String(v);e.dispatchEvent(new Event('input',{bubbles:true}));},v);
   await p.click('#three-point-edit summary');
   await p.select('#three-target','v1');
   await frame('srcIn',12);await frame('srcOut',24);await frame('seqIn',index*12);
   await p.click('#three-insert');
   await p.waitForSelector('#source-overlay[open]',{hidden:true});
  }
  await p.click('#project-save');
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  const id=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
  const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  assert.deepEqual(saved.clips.filter(x=>x.kind==='video').sort((a,b)=>a.start-b.start).map(x=>[x.assetId,x.start,x.duration,x.sourceIn]),ids.map((asset,j)=>[asset,j*.5,.5,.5]));
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind=video]').length===3);
  await p.click('#project-export');
  await p.waitForSelector('#export-link:not([hidden])',{timeout:45000});
  const output=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download)), results=probe(output);
  assert.deepEqual([video(results).codec_name,video(results).avg_frame_rate,+video(results).nb_read_frames,audio(results).codec_name],['h264','24/1',36,'aac']);
  const decoded=run(ff,['-v','error','-i',output,'-an','-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','-']);
  assert.equal(decoded.length,36*12);
  for(let frame=0;frame<36;frame++){
   const row=cases[Math.floor(frame/12)],px=[...decoded.subarray(frame*12,frame*12+3)];
   assert.ok(px[row.rgb]>200&&px.filter((_,i)=>i!==row.rgb).every(x=>x<24),JSON.stringify({frame,row:row.name,px}));
  }
  const pcm=run(ff,['-v','error','-i',output,'-vn','-ac','1','-ar','8000','-f','f32le','-']);
  for(const [i,row] of cases.entries()){
   const band=cases.map(x=>tone(pcm,x.hz,i*4000+800,i*4000+3200));
   assert.ok(band[i]>.035&&band.filter((_,j)=>i!==j).every(x=>x<.005),JSON.stringify({row:row.name,band}));
  }
  assert.deepEqual(c.errors,[]);
  console.log('PASS original codec matrix: Chrome import and preview metadata for ProRes MOV, HEVC MP4, MPEG-2 MXF; all 36 cut/export frames and three tones verified.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
