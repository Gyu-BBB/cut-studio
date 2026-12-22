const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const run=args=>execFileSync(ff,['-v','error','-nostdin',...args],{timeout:12000});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  async function post(endpoint,body,file){
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},
    body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const assets=[];
  for(const color of ['red','lime']){
   const file=path.join(c.store,'private-synthetic-'+color+'.mp4');
   run(['-f','lavfi','-i','color='+color+':s=160x90:r=30:d=0.5','-an','-c:v','libx264','-threads','1',
    '-pix_fmt','yuv420p',file]);
   assets.push((await post('assets',fs.readFileSync(file),path.basename(file))).asset);
  }
  const wav=Buffer.alloc(44+48000*4);wav.write('RIFF',0);wav.writeUInt32LE(36+48000*4,4);
  wav.write('WAVEfmt ',8);wav.writeUInt32LE(16,16);wav.writeUInt16LE(1,20);wav.writeUInt16LE(2,22);
  wav.writeUInt32LE(48000,24);wav.writeUInt32LE(48000*4,28);wav.writeUInt16LE(4,32);
  wav.writeUInt16LE(16,34);wav.write('data',36);wav.writeUInt32LE(48000*4,40);
  for(let i=0;i<48000;i++){
   // Planned visual cut: timeline sample 19,200; exact corresponding source
   // sample is 17,600. Switch both channels' profiles at that one sample.
   const after=i>=17600,f=after?1200:550,origin=after?17600:3200;
   wav.writeInt16LE(Math.round(4500*Math.sin((i-origin)*2*Math.PI*f/48000+.4)),44+i*4);
   wav.writeInt16LE(Math.round(2800*Math.sin((i-origin)*2*Math.PI*(after?800:450)/48000-.7)),46+i*4);
  }
  assets.push((await post('assets',wav,'private-synthetic-sync-source.wav')).asset);
  assert.deepEqual([assets[0].reverseSource.frames,assets[1].reverseSource.frames,assets[2].nativeWavSamples],[15,15,48000]);
  const project={id:'av-assembly-qa',version:1,name:'MCP A/V Assembly QA',width:1280,height:720,fps:30,clips:[],
   assets,tracks:[{id:'v1',name:'Picture',type:'visual'},{id:'a1',name:'Sound',type:'audio'}]};
  await post('save',project);
  const projects=path.join(c.store,'projects'),file=path.join(projects,project.id+'.cutstudio.json');
  fs.chmodSync(projects,0o700);const before=fs.readFileSync(file);
  const assembly={video_track_id:'v1',audio_track_id:'a1',destination_start_frame:3,
   shots:[{source_slot:1,source_in_frame:2,source_out_frame_exclusive:11},
          {source_slot:2,source_in_frame:3,source_out_frame_exclusive:12}],
   pcm_source_slot:3,pcm_source_in_sample:3200,pcm_source_out_sample_exclusive:32000};
  const wire=execFileSync(py,['-B','qa/test_mcp_av_assembly.py','--browser-bridge',c.store,project.id,JSON.stringify(assembly)],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf-8'});
  for(const forbidden of [...assets.map(a=>a.id),c.store,'private-synthetic']){
   assert.ok(!wire.includes(forbidden),forbidden);
  }
  const result=JSON.parse(wire);
  assert.equal(result.timelineOutFrameExclusive,21);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),result.projectId);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===3);
  const output=async(click,ext)=>{
   const prior=await p.$eval('#export-link',e=>e.download);
   await click();
   await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return !e.hidden&&e.download!==old;},{timeout:24000},prior);
   const name=await p.$eval('#export-link',e=>e.download);
   assert.ok(name.endsWith(ext),name);return path.join(c.store,'exports',name);
  };
  const movie=await output(()=>p.click('#project-export'),'.mp4');
  const audio=await output(async()=>{await p.click('#export-format-open');await p.click('#export-wav');},'.wav');
  const expected=[[0,0,0],[255,0,0],[0,255,0]],colors=run(['-i',movie,'-map','0:v:0','-vf','scale=1:1','-pix_fmt','rgb24','-f','rawvideo','pipe:1']);
  assert.equal(colors.length,21*3);
  for(const [at,color] of [[0,0],[2,0],[3,1],[11,1],[12,2],[20,2]]){
   const rgb=colors.subarray(at*3,at*3+3);
   assert.ok(rgb.every((x,i)=>Math.abs(x-expected[color][i])<14),[at,...rgb]);
  }
  const pcm=run(['-i',audio,'-map','0:a:0','-f','s24le','pipe:1']);
  assert.equal(pcm.length,33600*6);
  assert.deepEqual(pcm.subarray(0,4800*6),Buffer.alloc(4800*6));
  for(let i=4800;i<33600;i++){
   const src=3200+i-4800;
   for(let channel=0;channel<2;channel++){
    const input=wav.readInt16LE(44+src*4+channel*2),output=pcm.readIntLE(i*6+channel*3,3);
    assert.ok(Math.abs(output-input*256/.97)<6,[i,channel,output,input]);
   }
  }
  const aac=run(['-i',movie,'-map','0:a:0','-f','s16le','pipe:1']);
  // Compare the AAC-decoded signal against the exact native WAV near the visual
  // cut, rather than assuming AAC has exact PCM samples or no codec delay.
  let best={offset:0,error:Infinity};
  for(let offset=-80;offset<=80;offset++){
   let error=0;
   for(let i=16800;i<21500;i+=5){
    const expected=pcm.readIntLE(i*6,3)/256, actual=aac.readInt16LE((i+offset)*4);
    error+=(actual-expected)**2;
   }
   if(error<best.error)best={offset,error};
  }
  assert.ok(Math.abs(best.offset)<=12,best);
  assert.deepEqual(fs.readFileSync(file),before);assert.deepEqual(c.errors,[]);
  console.log('PASS actual Mac Chrome synchronized approved MP4: visual edit at frame 12, native PCM change at sample 19200; decoded AAC matched near-cut waveform at lag '+best.offset+' samples. Original unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
