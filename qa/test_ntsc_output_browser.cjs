'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const run=(bin,args)=>execFileSync(bin,['-v','error',...args],{maxBuffer:8*1024*1024,timeout:90000});
(async()=>{
 const rate=process.argv[2]??'30000/1001',num=Number(rate.split('/')[0]);
 const count=({'24000/1001':400,'30000/1001':500,'60000/1001':1000})[rate];assert.ok(count);
 const c=await launch(),p=c.page,id='native-ntsc-output';
 try{
  const source=path.join(c.store,'marker.mp4');
  run(ff,['-f','lavfi','-i',"color=red:s=320x180:r=60:d=17,drawbox=x=0:y=0:w=iw:h=ih:color=cyan:t=fill:enable='gte(t,0.5)'",
   '-f','lavfi','-i',"aevalsrc=exprs='if(gte(t,0.5),0.4*sin(2*PI*800*t),0)':s=48000:d=17",'-c:v','libx264','-threads','1','-preset','ultrafast','-pix_fmt','yuv420p','-c:a','aac',source]);
  const post=(route,data,file)=>fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?data:JSON.stringify(data)});
  const response=await post('api/assets',fs.readFileSync(source),'marker.mp4');assert.equal(response.status,201,await response.clone().text());
  const {asset}=await response.json();
  const doc={version:1,id,name:id,width:1280,height:720,fps:60,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],
    clips:[{id:'clip',assetId:asset.id,kind:'video',trackId:'v',start:0,duration:17}],exportRange:{in:6/60,out:1007/60}};
  assert.equal((await post('api/save',doc)).status,200);
  const saved=path.join(c.store,'projects',id+'.cutstudio.json'),original=fs.readFileSync(saved);
  const invalid=await post('api/render-range',{...doc,exportFormat:'mp4',outputFps:rate,exportRange:{in:6/60,out:1006/60}});
  assert.equal(invalid.status,400);assert.match(await invalid.text(),/정확한 길이/);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
  await p.click('#export-format-open');await p.select('#export-output-fps',rate);
  await p.click('#export-presets summary');await p.type('#export-preset-name','Exact NTSC');
  await p.click('#export-preset-save');
  const preset=await p.evaluate(()=>JSON.parse(localStorage.getItem('cut-studio-export-presets-v1'))[0]);
  assert.equal(preset.settings.outputFps,rate);
  await p.select('#export-output-fps','');
  await p.select('#export-preset-list','0');await p.click('#export-preset-load');
  assert.equal(await p.$eval('#export-output-fps',e=>e.value),rate);
  await p.click('#export-format-form button[type=submit]');
  await p.waitForSelector('#export-format-dialog[open]',{hidden:true});
  await p.click('#sequence-marks');
  const [accepted]=await Promise.all([p.waitForResponse(r=>new URL(r.url()).pathname==='/api/render-range'&&r.request().method()==='POST'),p.click('#range-export')]);
  assert.equal(accepted.status(),202,await accepted.text());
  const sent=JSON.parse(accepted.request().postData());assert.equal(sent.fps,60);assert.equal(sent.outputFps,rate);
  await p.waitForFunction(()=>!document.querySelector('#export-link').hidden,{timeout:120000});
  const file=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
  const [v,a]=JSON.parse(run(probe,['-show_streams','-of','json',file])).streams;
  assert.equal(v.avg_frame_rate,rate); assert.equal(v.nb_frames,String(count));
  assert.equal(v.start_pts,0);assert.equal(BigInt(v.duration_ts)*60n*BigInt(v.time_base.split('/')[0]),1001n*BigInt(v.time_base.split('/')[1]));
  assert.equal(a.start_pts,0);assert.equal(a.sample_rate,'48000');assert.equal(a.time_base,'1/48000');assert.equal(a.duration_ts,800800);
  const rgb=run(ff,['-i',file,'-an','-vf','crop=2:2,format=rgb24','-f','rawvideo','-']);assert.equal(rgb.length,count*12);
  const video=Array.from({length:count},(_,i)=>rgb[i*12+1]).findIndex(x=>x>190)*1001/num;
  const pcm=run(ff,['-i',file,'-vn','-ac','1','-ar','8000','-f','f32le','-']);
  const audio=Array.from({length:pcm.length/4},(_,i)=>Math.abs(pcm.readFloatLE(i*4))).findIndex(x=>x>.12)/8000;
  assert.ok(video>=.4&&video-.4<=1001/num,{video});assert.ok(Math.abs(audio-.4)<.008,{audio});
  assert.ok(Math.abs(video-audio)<=1001/num,{video,audio});
  assert.deepEqual(fs.readFileSync(saved),original);assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({fps:v.avg_frame_rate,frames:v.nb_frames,durationTicks:v.duration_ts,videoTimeBase:v.time_base,audioSamples:a.duration_ts,videoMarker:video,audioMarker:audio}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
