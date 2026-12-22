'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const fixture={kind:'cut-studio-export-preset',version:2,name:'bitrate & loudness',settings:{format:'mp4',encodeAcceleration:'auto',videoBitrateKbps:8000,audioBitrateKbps:256,loudnessTarget:-16,loudnessPeak:-3}};
const select=key=>'#export-preset-'+key;
const waitText=(p,s,m)=>p.waitForFunction((s,m)=>document.querySelector(s)?.textContent.includes(m),{timeout:10000},s,m);
const open=async p=>{await p.click('#export-format-open');if(!await p.$eval('#export-presets',e=>e.open))await p.click('#export-presets summary');};
const state=p=>p.evaluate(()=>{const {format,videoBitrateKbps,audioBitrateKbps,loudness,truePeak}=document.querySelector('#export-format-form').elements;
 return [format.value,videoBitrateKbps.value,audioBitrateKbps.value,loudness.value,truePeak.value];});
async function apply(p){await p.click('#export-format-form button[type=submit]');await p.waitForSelector('#export-format-dialog[open]',{hidden:true});}
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const source=path.join(c.store,'br-pattern.mp4'),id='br-export-test';
  execFileSync(ff,['-v','error','-f','lavfi','-i','testsrc2=s=1280x720:r=24:d=1.5',
    '-f','lavfi','-i','anoisesrc=color=pink:amplitude=.16:sample_rate=48000:d=1.5:seed=222',
    '-c:v','libx264','-threads','2','-preset','ultrafast','-crf','18','-c:a','aac','-b:a','256k',source]);
  const request=async(route,body,file)=>fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?body:JSON.stringify(body)});
  const upload=await request('api/assets',fs.readFileSync(source),'br-pattern.mp4');assert.equal(upload.status,201);
  const {asset}=await upload.json(),doc={version:1,id,name:id,width:1280,height:720,fps:24,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],clips:[{id:'clip',kind:'video',trackId:'v',assetId:asset.id,start:0,duration:1.5}]};
  assert.equal((await request('api/save',doc)).status,200);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
  const importFile=async (f,name='rates.json')=>{
   const file=path.join(c.store,name);fs.writeFileSync(file,JSON.stringify(f));
   await (await p.$(select('file'))).uploadFile(file);
  };
  await open(p);await importFile(fixture);await waitText(p,select('status'),'적용 버튼');
  assert.deepEqual(await state(p),['mp4','8000','256','-16','-3']);
  const bad=[
    {...fixture,settings:{...fixture.settings,videoBitrateKbps:400}},
    {...fixture,settings:{...fixture.settings,audioBitrateKbps:'96k'}},
    {...fixture,settings:{...fixture.settings,format:'hevc'}},
    {...fixture,settings:{...fixture.settings,format:'prores422',videoBitrateKbps:null}},
    {...fixture,settings:{...fixture.settings,loudnessPeak:-7}},
  ];
  for(const [i,item] of bad.entries()){
   await importFile(fixture,'valid-'+i+'.json');await waitText(p,select('status'),'적용 버튼');
   await importFile(item,'bad-'+i+'.json');await p.waitForFunction(()=>document.querySelector('#export-preset-status').textContent.includes('지원하지 않는'));
   assert.deepEqual(await state(p),['mp4','8000','256','-16','-3']);
  }
  const cd=await p.createCDPSession();await cd.send('Page.setDownloadBehavior',{behavior:'allow',downloadPath:c.store});
  await p.click(select('download'));
  const downloaded=path.join(c.store,'cut-studio-export-preset.json');
  let file;
  for(let i=0;i<60&&!file;i++){
   try{file=JSON.parse(fs.readFileSync(downloaded,'utf8'));}catch{await new Promise(r=>setTimeout(r,100));}
  }
  assert.deepEqual(file,fixture);
  await p.click(select('save'));await waitText(p,select('status'),'저장했어요');
  await p.click('#export-format-close');await open(p);
  assert.deepEqual(await state(p),['mp4','','','','-1']);
  await p.select(select('list'),'0');await p.click(select('load'));
  assert.deepEqual(await state(p),['mp4','8000','256','-16','-3']);
  // First encode with custom AAC bitrate through the loudness normalization path.
  await apply(p);
  async function output(expectedVideo,expectedAudio,loudness){
   const previous=await p.$eval('#export-link',n=>n.getAttribute('href'));
   const [response]=await Promise.all([p.waitForResponse(r=>new URL(r.url()).pathname==='/api/render'&&r.request().method()==='POST'),p.click('#project-export')]);
   assert.equal(response.status(),202,await response.text());
   const payload=JSON.parse(response.request().postData());
   assert.deepEqual([payload.videoBitrateKbps,payload.audioBitrateKbps,payload.loudnessTarget],[expectedVideo,expectedAudio,loudness]);
   await p.waitForFunction(previous=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==previous;},{timeout:30000},previous);
   const file=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
   const streams=JSON.parse(execFileSync(probe,['-v','error','-show_streams','-of','json',file],{encoding:'utf8'})).streams;
   assert.deepEqual(streams.map(s=>s.codec_name),['h264','aac']);
   assert.equal(+streams[0].nb_frames,36);assert.equal(streams[0].avg_frame_rate,'24/1');
   return {v:+streams[0].bit_rate,a:+streams[1].bit_rate};
  }
  const high=await output(8000,256,-16);
  await open(p);await p.select('#export-loudness','');
  await p.$eval('#export-video-bitrate',e=>e.value='500');
  await p.select('#export-audio-bitrate','96');await apply(p);
  const low=await output(500,96,null);
  assert.ok(high.v>low.v*1.5&&high.a>low.a*1.3,{high,low});
  await p.reload({waitUntil:'networkidle0'});await open(p);
  assert.deepEqual((await state(p)).slice(0,3),['mp4','500','96']);
  await importFile({kind:fixture.kind,version:1,name:'Old',settings:{format:'prores422',encodeAcceleration:'auto'}},'legacy.json');
  await waitText(p,select('status'),'적용 버튼');
  assert.deepEqual((await state(p)).slice(0,3),['prores422','','']);
  assert.equal(await p.$eval('#export-video-bitrate',n=>n.disabled),true);
  assert.equal(await p.$eval('#export-audio-bitrate',n=>n.disabled),true);
  const exports=fs.readdirSync(path.join(c.store,'exports')).length;
  for(const opts of [{exportFormat:'hevc',videoBitrateKbps:500},{exportFormat:'prores422',audioBitrateKbps:96},{exportFormat:'mp4',videoBitrateKbps:'-i random'},{exportFormat:'mp4',audioBitrateKbps:true}]){
   const r=await request('api/render',{...doc,...opts});assert.equal(r.status,400,await r.text());
  }
  assert.equal(fs.readdirSync(path.join(c.store,'exports')).length,exports);
  assert.deepEqual(c.errors,[]);
  console.log('PASS native v2 round-trip, v1 and unsupported settings, confirmed 36-frame outputs with different encoded bitrates',JSON.stringify({high,low}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
