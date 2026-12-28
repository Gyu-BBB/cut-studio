'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const run=(bin,args)=>execFileSync(bin,['-v','error',...args],{maxBuffer:2*1024*1024,timeout:45000});
(async()=>{
 const c=await launch(),p=c.page,id='source-target-edit';
 try{
  const source=path.join(c.store,'hour-source.mp4');
  run(ff,['-f','lavfi','-i','color=red:s=64x64:r=30000/1001',
    '-vf',"drawbox=x=0:y=0:w=iw:h=ih:color=lime:t=fill:enable='between(n,2,5)',drawbox=x=0:y=0:w=iw:h=ih:color=blue:t=fill:enable='gte(n,6)'",
    '-frames:v','30','-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-bf','2','-video_track_timescale','30000','-timecode','00:59:59;28',source]);
  const original=fs.readFileSync(source);
  const post=(route,data,file)=>fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?data:JSON.stringify(data)});
  const upload=await post('api/assets',original,'hour-source.mp4');assert.equal(upload.status,201,await upload.clone().text());
  const {asset}=await upload.json();
  const doc={version:1,id,name:id,width:1280,height:720,fps:30,tracks:[{id:'v',name:'Visual',type:'visual'},{id:'v2',name:'Target',type:'visual'},{id:'locked',name:'Locked',type:'visual',locked:true},{id:'a',name:'Audio',type:'audio'}],assets:[asset],clips:[]};
  const store=path.join(c.store,'projects',id+'.cutstudio.json');
  assert.equal((await post('api/save',doc)).status,200);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
  await p.click('.tl-track[data-track-id=v] .tl-track-name');
  await p.$eval('.asset-info',e=>e.click());
  assert.equal(await p.$eval('#source-target',e=>e.value),'v');
  assert.deepEqual(await p.$$eval('#source-target option',a=>a.map(e=>e.value)),['','v','v2']);
  await p.select('#source-target','');assert.equal(await p.$eval('#source-insert',e=>e.disabled),true);
  await p.select('#source-target','v2');
  assert.equal(await p.$eval('.tl-track.is-active',e=>e.dataset.trackId),'v');
  assert.equal(await p.$eval('#source-insert',e=>e.disabled),false);
  try{await p.waitForFunction(()=>document.querySelector('#source-screen video')?.readyState>=2,{timeout:6000});}
  catch(e){throw Error(JSON.stringify(await p.evaluate(()=>{const n=document.querySelector('#source-screen video');
    return {ready:n?.readyState,error:n?.error?.message,src:n?.getAttribute('src'),status:document.querySelector('#source-error').textContent,open:document.querySelector('#source-overlay').open};})),{cause:e});}
  await p.click('#source-df-enable');
  const label=(stamp,n)=>p.waitForFunction((stamp,n)=>{
    const s=document.querySelector('#source-df-result').textContent;
    return s.startsWith(stamp)&&s.endsWith(' '+n);
  },{timeout:6000},stamp,n);
  await label('00:59:59;28',0);
  const advance=async(stamp,n)=>{await p.click('#source-df-next');await label(stamp,n);};
  await advance('00:59:59;29',1);
  await advance('01:00:00;00',2);
  await p.click('#source-df-mark-in');assert.equal(await p.$eval('#source-in-frame',e=>e.value),'3');
  for(let n=3;n<=6;n++)await advance('01:00:00;0'+(n-2),n);
  await p.click('#source-df-mark-out');assert.equal(await p.$eval('#source-out-frame',e=>e.value),'7');
  await p.click('#source-insert');await p.waitForSelector('#source-overlay[open]',{hidden:true});
  await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요')&&!document.querySelector('#project-save').disabled);
  const read=()=>JSON.parse(fs.readFileSync(store)).clips.map(x=>[x.trackId,...[x.start,x.sourceIn,x.duration].map(t=>Math.round(t*30))]);
  assert.deepEqual(read(),[['v2',0,3,4]]);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-export');await p.waitForFunction(()=>!document.querySelector('#export-link').hidden,{timeout:30000});
  const file=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  const meta=JSON.parse(run(probe,['-select_streams','v:0','-show_streams','-of','json',file])).streams[0];
  assert.equal(meta.nb_frames,'4');assert.equal(meta.avg_frame_rate,'30/1');
  const rgb=run(ff,['-i',file,'-an','-vf','crop=2:2:(iw-2)/2:(ih-2)/2,format=rgb24','-f','rawvideo','-']);
  assert.equal(rgb.length,48);
  for(let i=0;i<rgb.length;i+=3)assert.ok(rgb[i]<12&&rgb[i+1]>240&&rgb[i+2]<12,[i/3,...rgb.subarray(i,i+3)]);
  assert.deepEqual(fs.readFileSync(source),original);assert.deepEqual(c.errors,[]);
  console.log('Independent ordinary target v2 with v still active before edit; locked/audio excluded, save/reopen and four output frames checked.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
