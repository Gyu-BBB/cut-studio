'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const preset={kind:'cut-studio-export-preset',version:4,name:'Portrait fit',settings:{format:'mp4',encodeAcceleration:'auto',videoBitrateKbps:null,audioBitrateKbps:null,loudnessTarget:null,loudnessPeak:null,outputFps:null,outputSize:'720x1280'}};
const run=(bin,args,extra={})=>execFileSync(bin,args,{maxBuffer:8*1024*1024,...extra});
(async()=>{
 const c=await launch(),p=c.page,id='output-size-test';
 try{
  const png=path.join(c.store,'alpha-reference.png'),tone=path.join(c.store,'tone.wav'),bytes=Buffer.alloc(320*180*4);
  for(let i=0;i<320*180;i++){const left=i%320<160;bytes.set(left?[240,20,30,128]:[0,225,240,0],i*4);}
  run(ff,['-v','error','-f','rawvideo','-pix_fmt','rgba','-s','320x180','-i','-','-frames:v','1','-threads','1',png],{input:bytes});
  run(ff,['-v','error','-f','lavfi','-i','sine=frequency=740:duration=0.25:sample_rate=48000','-c:a','pcm_s16le',tone]);
  const request=(route,body,file)=>fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?body:JSON.stringify(body)});
  const assets=[];
  for(const file of [png,tone]){
   const uploaded=await request('api/assets',fs.readFileSync(file),path.basename(file));assert.equal(uploaded.status,201);
   assets.push((await uploaded.json()).asset);
  }
  const doc={version:1,id,name:id,width:1280,height:720,fps:24,tracks:[{id:'v',name:'Visual',type:'visual'},{id:'a',name:'Audio',type:'audio'}],assets,
   clips:[{id:'clip',assetId:assets[0].id,kind:'image',trackId:'v',start:0,duration:.25},{id:'tone',assetId:assets[1].id,kind:'audio',trackId:'a',start:0,duration:.25}],
   exportRange:{in:0,out:.25}};
  const saved=await request('api/save',doc);assert.equal(saved.status,200,await saved.text());
  const original=fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'));
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
  const open=async()=>{await p.click('#export-format-open');if(!await p.$eval('#export-presets',e=>e.open))await p.click('#export-presets summary');};
  const chosen=()=>p.$eval('#export-output-size',e=>e.value);
  const status=(key)=>p.waitForFunction(key=>document.querySelector('#export-preset-status').textContent.includes(key),{},key);
  const apply=async()=>{await p.click('#export-format-form button[type=submit]');await p.waitForSelector('#export-format-dialog[open]',{hidden:true});};
  const load=async f=>{
   fs.writeFileSync(path.join(c.store,'input-size-preset.json'),JSON.stringify(f));
   await (await p.$('#export-preset-file')).uploadFile(path.join(c.store,'input-size-preset.json'));
  };
  await open();await load(preset);await status('적용 버튼');assert.equal(await chosen(),'720x1280');
  await load({...preset,settings:{...preset.settings,outputSize:'721x1280'}});await status('지원하지 않는');assert.equal(await chosen(),'720x1280');
  const cd=await p.createCDPSession();await cd.send('Page.setDownloadBehavior',{behavior:'allow',downloadPath:c.store});
  await p.click('#export-preset-download');
  let downloaded;
  for(let i=0;i<60&&!downloaded;i++){
   try{downloaded=JSON.parse(fs.readFileSync(path.join(c.store,'cut-studio-export-preset.json'),'utf8'));}catch{await new Promise(r=>setTimeout(r,100));}
  }
  assert.deepEqual(downloaded,preset);
  await p.click('#export-preset-save');await status('저장했어요');
  await p.click('#export-format-close');await open();assert.equal(await chosen(),'');
  await p.select('#export-preset-list','0');await p.click('#export-preset-load');assert.equal(await chosen(),'720x1280');await apply();
  async function render({w,h,codec,range}){
   const previous=await p.$eval('#export-link',n=>n.getAttribute('href')),route=range?'/api/render-range':'/api/render';
   if(range)await p.click('#sequence-marks');
   const [response]=await Promise.all([p.waitForResponse(r=>new URL(r.url()).pathname===route&&r.request().method()==='POST'),p.click(range?'#range-export':'#project-export')]);
   assert.equal(response.status(),202,await response.text());
   const sent=JSON.parse(response.request().postData());assert.deepEqual([sent.width,sent.height,sent.outputSize],[1280,720,w+'x'+h]);
   await p.waitForFunction(previous=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==previous;},{timeout:30000},previous);
   const file=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
   const {streams}=JSON.parse(run(probe,['-v','error','-show_streams','-of','json',file]));
   assert.deepEqual([streams[0].width,streams[0].height,streams[0].sample_aspect_ratio,streams[0].codec_name,streams[0].avg_frame_rate,+streams[0].nb_frames,+streams[0].duration],
    [w,h,'1:1',codec,'24/1',6,.25]);
   assert.ok(Math.abs(+streams[1].duration-.25)<.001);
   const rgba=run(ff,['-v','error','-i',file,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-']);
   const px=(x,y)=>[...rgba.subarray((y*w+x)*4,(y*w+x)*4+4)];
   const pcm=run(ff,['-v','error','-i',file,'-vn','-ac','1','-ar','8000','-f','f32le','-']);
   const samples=Array.from({length:pcm.length/4},(_,i)=>pcm.readFloatLE(i*4)).slice(100,1800),mag=hz=>{
    let a=0,b=0;for(const [i,s] of samples.entries()){const t=i*2*Math.PI*hz/8000;a+=s*Math.sin(t);b+=s*Math.cos(t);}return 2*Math.hypot(a,b)/samples.length;
   };
   assert.ok(mag(740)>.04&&mag(350)<.015);
   return px;
  }
  const mp4=await render({w:720,h:1280,codec:'h264',range:false});
  assert.ok(mp4(180,437)[0]<15&&mp4(180,441)[0]>70&&mp4(180,838)[0]>70&&mp4(180,843)[0]<15);
  assert.ok(mp4(180,640)[0]>70&&mp4(540,640)[0]<15,'full-surface side preserved');
  await open();await p.click('input[name=format][value=prores4444Alpha]');await p.select('#export-output-size','720x720');await apply();
  const mov=await render({w:720,h:720,codec:'prores',range:true});
  assert.ok(mov(180,150)[3]<3&&mov(180,160)[3]>110&&mov(180,559)[3]>110&&mov(180,565)[3]<3);
  assert.ok(mov(180,360)[0]>210&&mov(180,360)[3]>=120&&mov(180,360)[3]<=137&&mov(540,360)[3]<3);
  assert.deepEqual(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')),original);
  const files=fs.readdirSync(path.join(c.store,'exports')).length;
  for(const val of ['same', '721x720','720x720:invalid', [720,720], true]){
   const response=await request('api/render',{...doc,outputSize:val});assert.equal(response.status,400,await response.text());
  }
  const invalidFormat=await request('api/render-range',{...doc,outputSize:'720x720',exportFormat:'pngSequence'});
  assert.equal(invalidFormat.status,400,await invalidFormat.text());
  assert.equal(fs.readdirSync(path.join(c.store,'exports')).length,files);
  await p.reload({waitUntil:'networkidle0'});await open();assert.equal(await chosen(),'720x720');
  await load({kind:preset.kind,version:3,name:'Only FPS',settings:{format:'mp4',encodeAcceleration:'auto',videoBitrateKbps:null,audioBitrateKbps:null,loudnessTarget:null,loudnessPeak:null,outputFps:24}});
  await status('적용 버튼');assert.equal(await chosen(),'');
  assert.deepEqual(c.errors,[]);
  console.log('PASS independent output raster fit, opaque/alpha padding, unchanged audio/project, bounded preset versions and invalid requests',JSON.stringify({mp4:{center:mp4(180,640),bar:mp4(180,400)},mov:{center:mov(180,360),bar:mov(180,100)}}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
