const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {performance}=require('node:perf_hooks');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const round=n=>Math.round(n),sleep=ms=>new Promise(r=>setTimeout(r,ms));
const count=Number(process.env.CUT_BENCH_REPEATS||3);
assert.ok(Number.isInteger(count)&&count>=1&&count<=7);
function ffmpeg(args){return execFileSync(ff,['-v','error',...args],{maxBuffer:8*1024*1024});}
function fixture(dir,name,c,hz){
 const file=path.join(dir,name+'.mp4');
 ffmpeg(['-f','lavfi','-i','color=c='+c+':s=1280x720:r=30','-f','lavfi','-i','sine=frequency='+hz+':sample_rate=48000',
  '-t','1','-c:v','libx264','-threads','2','-preset','ultrafast','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',file]);
 return file;
}
function amplitude(pcm,freq,begin,end){
 let a=0,b=0;
 for(let i=begin;i<end;i++){const x=pcm.readFloatLE(i*4),theta=2*Math.PI*freq*i/8000;a+=x*Math.sin(theta);b+=x*Math.cos(theta);}
 return Math.hypot(a,b)*2/(end-begin);
}
async function trial(){
 const c=await launch(),p=c.page,start=performance.now();
 const a=fixture(c.store,'tone-gray','0x606060',421),b=fixture(c.store,'tone-blue','blue',733);
 const m={},steps=[],responses=[];
 const phase=async(k,task)=>{const t=performance.now();const result=await task(t);m[k]=round(performance.now()-t);return result;};
 const click=async(sel,label)=>{steps.push(label);await p.click(sel);};
 const clipId=async name=>p.$$eval('.asset-card',(cards,label)=>cards.find(x=>x.querySelector('.asset-name')?.textContent===label)?.dataset.assetId,name);
 const waitClips=n=>p.waitForFunction(n=>document.querySelectorAll('.tl-clip[data-kind=video]').length===n,{},n);
 const seek=async(time,label)=>{
  const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{const r=e.getBoundingClientRect(),zoom=Number(document.querySelector('#timeline-zoom').value);return [r.left+t*zoom,r.top+5];},time);
  steps.push(label);await p.mouse.click(...xy);
 };
 const assetAdd=async(name,label)=>{
  const id=await clipId(name);assert.ok(id);steps.push(label);
  await p.$eval('.asset-card[data-asset-id="'+id+'"] .asset-add',e=>e.click());
 };
 try{
  await phase('open_app_usable',async()=>{await p.goto(c.info,{waitUntil:'domcontentloaded'});await p.waitForSelector(c.emptyStart?'.tl-ruler .tl-line':'.tl-clip');});
  const browser=await p.browser().version();
  await phase('new_project',async()=>{
   await click('#project-new','New project');
   steps.push('Choose 720p');await p.select('#new-project-form [name=profile]','1280x720');
   await click('#new-project-form button[type=submit]','Create project');await waitClips(0);
  });
  let importStart;
  p.on('response',r=>{if(new URL(r.url()).pathname==='/api/assets'&&r.request().method()==='POST')responses.push([r.status(),round(performance.now()-importStart)]);});
  await phase('import_two_clips',async t=>{
   importStart=t;steps.push('Select both MP4 originals');await (await p.$('#media-input')).uploadFile(a,b);
   await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===2,{timeout:20000});
  });
  assert.deepEqual(responses.map(x=>x[0]),[201,201]);
  await phase('add_split_and_place',async()=>{
   await assetAdd('tone-gray.mp4','Add gray clip');await waitClips(1);
   await seek(.5,'Seek ruler to frame 15');await click('#split-clip','Split at playhead');await waitClips(2);
   await seek(1,'Seek ruler to frame 30');await assetAdd('tone-blue.mp4','Add blue clip');await waitClips(3);
  });
  await phase('adjust_brightness_visible',async()=>{
   await click('.tl-clip[data-kind=video]:nth-of-type(2)','Select right half of gray clip');
   await seek(.7,'Seek inside affected half');
   const sample=()=>p.$eval('#viewer-canvas',e=>[...e.getContext('2d').getImageData(e.width/2,e.height/2,1,1).data]);
   await p.waitForFunction(()=>{const c=document.querySelector('#viewer-canvas');const rgb=c.getContext('2d').getImageData(c.width/2,c.height/2,1,1).data;return rgb[0]>=85&&rgb[0]<=108&&Math.abs(rgb[0]-rgb[1])<7;});
   const baseline=await sample();
   if(c.emptyStart){
    steps.push('Import and apply local native visual preset (+25% brightness)');
    const preset=path.join(c.store,'offline-bright.cutpreset.json');
    fs.writeFileSync(preset,JSON.stringify({schema:'cut-studio.visual-preset',version:1,name:'Offline brightness',settings:{brightness:.25}}));
    const apply=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/preset/apply',{timeout:8000});
    await (await p.$('#preset-file')).uploadFile(preset);
    assert.equal((await apply).status(),200);
   }else{
    steps.push('Change Brightness to +25%');
    await p.$eval('[data-clip-field=brightness]',e=>{e.value='25';e.dispatchEvent(new Event('change',{bubbles:true}));});
   }
   await p.waitForFunction(b=>{const c=document.querySelector('#viewer-canvas');const rgb=c.getContext('2d').getImageData(c.width/2,c.height/2,1,1).data;return rgb[0]>b+17&&Math.abs(rgb[0]-rgb[1])<7;},{timeout:8000},baseline[0]);
  });
  const saved=await phase('save_project',async()=>{
   await click('#project-save','Save project');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
   const id=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
   const savePath=path.join(c.store,'projects',id+'.cutstudio.json');
   return JSON.parse(fs.readFileSync(savePath));
  });
  assert.deepEqual(saved.clips.sort((x,y)=>x.start-y.start).map(k=>[k.start,k.duration,k.sourceIn,k.brightness]),[[0,.5,0,0],[.5,.5,.5,.25],[1,1,0,0]]);
  await phase('reload_and_reopen',async()=>{steps.push('Reload app to reopen last saved project');await p.reload({waitUntil:'domcontentloaded'});await waitClips(3);});
  let queued,terminal;
  await phase('export_link_visible',async t=>{
   const submission=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/render'&&r.request().method()==='POST',{timeout:10000});
   await click('#project-export','Export MP4');
   const r=await submission;assert.equal(r.status(),202);const {id}=await r.json();
   queued=performance.now()-t;
   const stateCheck=(async()=>{
    for(let i=0;i<450;i++){
     const task=await (await fetch(c.info+'api/render/'+id)).json();
     if(task.state==='complete')return performance.now()-t;
     assert.notEqual(task.state,'failed',JSON.stringify(task));await sleep(50);
    }
    throw new Error('Render polling timed out');
   })();
   [terminal]=await Promise.all([stateCheck,p.waitForSelector('#export-link:not([hidden])',{timeout:30000})]);
  });
  m.export_request_accepted=round(queued);m.export_server_complete_observed=round(terminal);
  m.export_ready_to_link_delta=round(m.export_link_visible-terminal);
  const output=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  const s=JSON.parse(execFileSync(fp,['-v','error','-count_frames','-show_streams','-of','json',output])).streams;
  const v=s.find(s=>s.codec_type==='video'),aInfo=s.find(s=>s.codec_type==='audio');
  assert.deepEqual([v.codec_name,v.width,v.height,v.avg_frame_rate,v.nb_read_frames,aInfo.codec_name],['h264',1280,720,'30/1','60','aac']);
  const rgb=ffmpeg(['-i',output,'-an','-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','-']);
  assert.equal(rgb.length,60*12);
  const sampled=[...Array(60)].map((_,i)=>[...rgb.subarray(i*12,i*12+3)]);
  assert.ok(sampled.slice(0,15).every(([r,g,b])=>r>=86&&r<=105&&Math.abs(r-g)+Math.abs(r-b)<9));
  assert.ok(sampled.slice(15,30).every(([r,g,b])=>r>=111&&r<=132&&Math.abs(r-g)+Math.abs(r-b)<9));
  assert.ok(sampled.slice(30).every(([r,g,b])=>b>220&&r<20&&g<20));
  const pcm=ffmpeg(['-i',output,'-vn','-ac','1','-ar','8000','-f','f32le','-']);
  const tones=[amplitude(pcm,421,800,6800),amplitude(pcm,733,8800,14800)];
  assert.ok(tones.every(x=>x>.035)&&amplitude(pcm,733,800,6800)<.005&&amplitude(pcm,421,8800,14800)<.005,JSON.stringify(tones));
  assert.deepEqual(c.errors,[]);
  return {browser,steps,ms:m,import_asset_responses_ms:responses.map(x=>x[1]),end_to_end_including_fixture_and_checks_ms:round(performance.now()-start),sample_rgb:[sampled[0],sampled[15],sampled[30]]};
 }finally{await c.cleanup();}
}
(async()=>{
 const runs=[];
 for(let i=0;i<count;i++){runs.push(await trial());console.log(JSON.stringify({run:i+1,...runs.at(-1)}));}
 const keys=Object.keys(runs[0].ms), statistics={};
 for(const key of keys){
  const values=runs.map(r=>r.ms[key]).sort((a,b)=>a-b),center=Math.floor(values.length/2);
  statistics[key]={min:values[0],median:values.length%2?values[center]:round((values[center-1]+values[center])/2),max:values.at(-1)};
 }
 console.log(JSON.stringify({summary:'milliseconds; observed by local browser and benchmark',interaction_count:runs[0].steps.length,statistics}));
})().catch(e=>{console.error(e);process.exitCode=1;});
