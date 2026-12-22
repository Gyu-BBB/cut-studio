'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const $=x=>'#export-preset-'+x;
const fields=['format','encodeAcceleration','outputSize','outputFps','videoBitrateKbps','audioBitrateKbps','loudness','truePeak'];
const opts=[
 ['mp4','off','720x1280','25','1200','128','','-1'],
 ['mp4','auto','1280x720','24','3100','192','-16','-2'],
 ['mp4','preferHardware','1920x1080','60','8000','320','-23','-1'],
 ['mp4','auto','3840x2160','50','21000','256','-24','-3'],
 ['hevc','off','720x720','24','','96','','-1'],
 ['hevc','auto','1080x1920','30','','192','-14','-1'],
 ['hevc','preferHardware','2160x3840','60','','320','-16','-3'],
 ['prores422','off','1080x1080','25','','','-23','-2'],
 ['prores4444Alpha','auto','720x720','30','','','','-1'],
 ['prores4444Alpha','preferHardware','2160x3840','','','','-14','-2'],
];
const json=(row,name)=>({
 kind:'cut-studio-export-preset',version:4,name,settings:{
  format:row[0],encodeAcceleration:row[1],outputSize:row[2],outputFps:+row[3]||null,
  videoBitrateKbps:+row[4]||null,audioBitrateKbps:+row[5]||null,
  loudnessTarget:row[6]?+row[6]:null,loudnessPeak:row[6]?+row[7]:null,
 },
});
const read=(p)=>p.evaluate(fields=>fields.map(k=>document.forms['export-format-form'].elements[k].value),fields);
async function open(p){
 await p.click('#export-format-open');
 if(!await p.$eval('#export-presets',e=>e.open))await p.click('#export-presets summary');
}
const status=(p,txt)=>p.waitForFunction((sel,t)=>document.querySelector(sel).textContent.includes(t),{},$('status'),txt);
async function input(p,row){
 await p.click('input[name=format][value="'+row[0]+'"]');
 for(const [i,key] of fields.entries())if(i!==0){
  const selector=`[name="${key}"]`;
  if(i===4){await p.$eval(selector,(el,value)=>{el.value=value;el.dispatchEvent(new Event('change',{bubbles:true}));},row[i]);continue;}
  if(i===7&&!row[6])continue;
  await p.select(selector,row[i]);
 }
}
function probe(file){
 return JSON.parse(execFileSync(fp,['-v','error','-show_streams','-show_format','-of','json',file],{encoding:'utf8'}));
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await open(p);
  for(const [i,row] of opts.entries()){
   await input(p,row);
   await p.$eval($('name'),(e,n)=>e.value=n,'V4 '+i);
   await p.click($('save')); await status(p,'저장했어요');
  }
  await p.reload({waitUntil:'networkidle0'});await open(p);
  assert.equal(await p.$eval($('list'),e=>e.options.length),11);
  for(const [i,row] of opts.entries()){
   await p.select($('list'),String(i));await p.click($('load'));
   assert.deepEqual(await read(p),row,'preset '+i);
  }
  const dir=path.join(c.store,'files');fs.mkdirSync(dir);
  const session=await p.createCDPSession();await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
  await p.click($('download'));
  const downloaded=path.join(dir,'cut-studio-export-preset.json');
  for(let i=0;i<50&&!fs.existsSync(downloaded);i++)await new Promise(r=>setTimeout(r,100));
  assert.deepEqual(JSON.parse(fs.readFileSync(downloaded)),json(opts[9],'V4 9'));
  async function upload(name,data,warning){
   const f=path.join(dir,name);fs.writeFileSync(f,typeof data==='string'?data:JSON.stringify(data));
   await (await p.$($('file'))).uploadFile(f);
   await status(p,warning);
  }
  for(const [f,fields] of [
   ['dimensions.json',{outputSize:'1920x1200'}],['cadence.json',{outputFps:29.97}],
   ['rate.json',{videoBitrateKbps:1200}],['audio.json',{audioBitrateKbps:96}],
   ['lufs.json',{loudnessTarget:-13}],['unknown.json',{unexpected:true}],
  ]){
   const unsupported=json(opts[9],'unsupported');Object.assign(unsupported.settings,fields);
   await upload(f,unsupported,'지원하지 않는');
   assert.deepEqual(await read(p),opts[9]);
  }
  await upload('safe.epr','<?xml version="1.0"?><Preset/>','Adobe .epr');
  assert.deepEqual(await read(p),opts[9]);
  await upload('legacy.json',{kind:'cut-studio-export-preset',version:1,name:'Legacy plain',
    settings:{format:'mp4',encodeAcceleration:'off'}},'적용 버튼');
  assert.deepEqual(await read(p),['mp4','off','','','','','','-1'],'v1 must reset omitted options including loudness');
  await upload('portable.json',json(opts[0],'Native vertical'),'적용 버튼');
  assert.deepEqual(await read(p),opts[0]);
  await p.click('#export-format-close');
  await open(p);
  assert.deepEqual(await read(p),['mp4','auto','','','','','','-1'],'closing without Apply preserves prior options');
  await p.click('#export-format-close');

  const video=path.join(dir,'fixture.mp4');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=0x305ab6:s=320x180:r=30',
    '-f','lavfi','-i','sine=f=420:sample_rate=48000','-t','0.8','-pix_fmt','yuv420p',
    '-c:v','libx264','-threads','1','-c:a','aac',video]);
  await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(video);
  await p.waitForSelector('.asset-add');await p.click('.asset-add');
  await p.waitForSelector('.tl-clip[data-kind=video]');
  await open(p);
  await upload('portable.json',json(opts[0],'Native vertical'),'적용 버튼');
  await p.click('#export-format-form button[type=submit]');
  await p.waitForSelector('#export-format-dialog[open]',{hidden:true});
  const [request]=await Promise.all([p.waitForRequest(r=>r.method()==='POST'&&new URL(r.url()).pathname==='/api/render'),p.click('#project-export')]);
  const body=JSON.parse(request.postData());
  assert.deepEqual([body.width,body.height,body.fps],[1280,720,30],'the project settings stay intact');
  assert.deepEqual([body.exportFormat,body.encodeAcceleration,body.outputSize,body.outputFps,body.videoBitrateKbps,body.audioBitrateKbps,body.loudnessTarget,body.loudnessPeak],
    ['mp4','off','720x1280',25,1200,128,null,null]);
  await p.waitForSelector('#export-link:not([hidden])',{timeout:45000});
  const output=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download)),{streams}=probe(output);
  assert.deepEqual(streams.map(x=>x.codec_name),['h264','aac']);
  assert.deepEqual([streams[0].width,streams[0].height,streams[0].avg_frame_rate,Number(streams[0].nb_frames)],[720,1280,'25/1',20]);
  assert.ok(+streams[1].bit_rate>=45000&&+streams[1].bit_rate<=150000,streams[1].bit_rate);
  execFileSync(ff,['-v','error','-xerror','-i',output,'-f','null','-']);
  assert.deepEqual(c.errors,[]);
  console.log('10 full v4 presets round-trip + rejects, v1 resets advanced settings, and actual native vertical H.264/AAC 20 frames @ 25fps.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
