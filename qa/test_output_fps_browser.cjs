'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const preset={kind:'cut-studio-export-preset',version:3,name:'24 fps',settings:{format:'mp4',encodeAcceleration:'auto',videoBitrateKbps:null,audioBitrateKbps:null,loudnessTarget:null,loudnessPeak:null,outputFps:24}};
const run=(bin,args)=>execFileSync(bin,args,{maxBuffer:8*1024*1024});
(async()=>{
 const c=await launch(),p=c.page,id='output-fps-test';
 try{
  const source=path.join(c.store,'fps-source.mp4');
  run(ff,['-v','error','-f','lavfi','-i',"color=red:s=320x180:r=30:d=1,drawbox=x=0:y=0:w=iw:h=ih:color=cyan:t=fill:enable='gte(t,0.4)'",
   '-f','lavfi','-i',"aevalsrc=exprs='if(gte(t,0.4),0.4*sin(2*PI*800*t),0)':s=48000:d=1",'-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-c:a','aac',source]);
  const request=(route,body,file)=>fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?body:JSON.stringify(body)});
  const uploaded=await request('api/assets',fs.readFileSync(source),'fps-source.mp4');assert.equal(uploaded.status,201);
  const {asset}=await uploaded.json(),doc={version:1,id,name:id,width:1280,height:720,fps:30,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],
   clips:[{id:'clip',assetId:asset.id,kind:'video',trackId:'v',start:0,duration:1}],exportRange:{in:.2,out:.7}};
  const saved=await request('api/save',doc);assert.equal(saved.status,200);
  const original=fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'));
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
  const open=async()=>{await p.click('#export-format-open');if(!await p.$eval('#export-presets',e=>e.open))await p.click('#export-presets summary');};
  const chosen=()=>p.$eval('#export-output-fps',e=>e.value);
  const status=(key)=>p.waitForFunction(key=>document.querySelector('#export-preset-status').textContent.includes(key),{},key);
  const apply=async()=>{await p.click('#export-format-form button[type=submit]');await p.waitForSelector('#export-format-dialog[open]',{hidden:true});};
  const load=async f=>{
   fs.writeFileSync(path.join(c.store,'input-preset.json'),JSON.stringify(f));
   await (await p.$('#export-preset-file')).uploadFile(path.join(c.store,'input-preset.json'));
  };
  await open();await load(preset);await status('적용 버튼');assert.equal(await chosen(),'24');
  await load({...preset,settings:{...preset.settings,outputFps:29.97}});await status('지원하지 않는');assert.equal(await chosen(),'24');
  const cd=await p.createCDPSession();await cd.send('Page.setDownloadBehavior',{behavior:'allow',downloadPath:c.store});
  await p.click('#export-preset-download');
  let downloaded;
  for(let i=0;i<60&&!downloaded;i++){
   try{downloaded=JSON.parse(fs.readFileSync(path.join(c.store,'cut-studio-export-preset.json'),'utf8'));}catch{await new Promise(r=>setTimeout(r,100));}
  }
  assert.deepEqual(downloaded,preset);
  await p.click('#export-preset-save');await status('저장했어요');
  await p.click('#export-format-close');await open();assert.equal(await chosen(),'');
  await p.select('#export-preset-list','0');await p.click('#export-preset-load');assert.equal(await chosen(),'24');await apply();
  async function render({fps,frames,seconds,signal,range,codec='h264'}){
   const previous=await p.$eval('#export-link',n=>n.getAttribute('href')),route=range?'/api/render-range':'/api/render';
   if(range)await p.click('#sequence-marks');
   const [response]=await Promise.all([p.waitForResponse(r=>new URL(r.url()).pathname===route&&r.request().method()==='POST'),p.click(range?'#range-export':'#project-export')]);
   assert.equal(response.status(),202,await response.text());
   const request=JSON.parse(response.request().postData());assert.equal(request.fps,30);assert.equal(request.outputFps,fps);
   await p.waitForFunction(previous=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==previous;},{timeout:30000},previous);
   const file=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
   const meta=JSON.parse(run(probe,['-v','error','-show_streams','-of','json',file])).streams;
   assert.equal(meta[0].codec_name,codec);assert.equal(meta[0].avg_frame_rate,fps+'/1');assert.equal(+meta[0].nb_frames,frames);assert.equal(+meta[0].duration,seconds);
   assert.ok(Math.abs(+meta[1].duration-seconds)<.001);
   const rgb=run(ff,['-v','error','-i',file,'-an','-vf','crop=2:2,format=rgb24','-f','rawvideo','-']);
   assert.equal(rgb.length,frames*12);
   const video=Array.from({length:frames},(_,i)=>rgb[i*12+1]).findIndex(x=>x>190)/fps;
   const pcm=run(ff,['-v','error','-i',file,'-vn','-ac','1','-ar','8000','-f','f32le','-']);
   const audio=Array.from({length:pcm.length/4},(_,i)=>Math.abs(pcm.readFloatLE(i*4))).findIndex(x=>x>.12)/8000;
   assert.ok(video>=0&&Math.abs(video-signal)<=1/fps+1e-6,{video,signal});
   assert.ok(audio>=0&&Math.abs(audio-signal)<.008,{audio,signal});
   assert.ok(Math.abs(video-audio)<=1/fps+1e-6,{video,audio});
   return {fps,frames,seconds,video,audio};
  }
  const down=await render({fps:24,frames:24,seconds:1,signal:.4});
  await open();await p.select('#export-output-fps','60');await apply();
  const up=await render({fps:60,frames:30,seconds:.5,signal:.2,range:true});
  await open();await p.click('input[name=format][value=prores422]');await p.select('#export-output-fps','24');await apply();
  const mov=await render({fps:24,frames:12,seconds:.5,signal:.2,range:true,codec:'prores'});
  assert.deepEqual(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')),original);
  const files=fs.readdirSync(path.join(c.store,'exports')).length;
  for(const [route,settings] of [['api/render-range',{outputFps:24,exportRange:{in:.2,out:.8}}],['api/render',{outputFps:29.97}],['api/render',{outputFps:true}],['api/render-range',{outputFps:24,exportFormat:'pngSequence'}]]){
   const response=await request(route,{...doc,...settings});assert.equal(response.status,400,await response.text());
  }
  assert.equal(fs.readdirSync(path.join(c.store,'exports')).length,files);
  await p.reload({waitUntil:'networkidle0'});await open();assert.equal(await chosen(),'24');assert.equal(await p.$eval('#export-preset-list',e=>e.options.length),2);
  await load({kind:preset.kind,version:2,name:'Old',settings:{format:'mp4',encodeAcceleration:'auto',videoBitrateKbps:null,audioBitrateKbps:null,loudnessTarget:null,loudnessPeak:null}});
  await status('적용 버튼');assert.equal(await chosen(),'');
  assert.deepEqual(c.errors,[]);
  console.log('PASS exact independent output FPS, unchanged project, preset v3 and v2, nonintegral range rejection and real A/V cues',JSON.stringify({down,up,mov}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
