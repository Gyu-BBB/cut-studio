'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
// ffmpeg prints analysis to stderr.
function levels(file){
 const {spawnSync}=require('node:child_process'),r=spawnSync(ff,['-hide_banner','-i',file,'-map','0:a:0','-af','loudnorm=print_format=json','-f','null','-'],{encoding:'utf8'});
 assert.equal(r.status,0,r.stderr);
 const d=JSON.parse(r.stderr.match(/\{[^{}]*"input_i"[^{}]*\}/s)[0]);
 return [Number(d.input_i),Number(d.input_tp)];
}
function firstPixel(file){
 return execFileSync(ff,['-v','error','-i',file,'-map','0:v:0','-frames:v','1','-vf','scale=1:1,format=rgb24','-f','rawvideo','-']).toString('hex');
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const samples=[
    ['voice','0.06*(0.6+0.4*sin(2*PI*3*t))*(sin(2*PI*190*t)+0.3*sin(2*PI*570*t))','-16'],
    ['music','0.22*sin(2*PI*310*t)+0.09*sin(2*PI*465*t)+0.025*sin(2*PI*775*t)','-23']
  ];
  const change=async (value,apply=true)=>{
   await p.click('#export-format-open');await p.select('#export-loudness',value);
   assert.equal(await p.$eval('#export-loudness-peak',e=>e.disabled),!value);
   if(value)await p.select('#export-loudness-peak','-3');
   await p.click(apply?'#export-format-form button[type=submit]':'#export-format-close');
  };
  const encode=async ()=>{
   const prior=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(v=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==v;},{timeout:45000},prior);
   const out=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   return out;
  };
  for(const [name,tone,goal] of samples){
   const asset=path.join(c.store,name+'.mp4');
   execFileSync(ff,['-v','error','-f','lavfi','-i','color=0x615a96:s=160x90:r=24:d=4','-f','lavfi','-i','aevalsrc='+tone+':s=48000:d=4',
     '-shortest','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',asset]);
   await p.click('#project-new');
   await p.select('#new-project-form [name=profile]','1280x720');
   await p.click('#new-project-form button[type=submit]');
   await (await p.$('#media-input')).uploadFile(asset);
   await p.waitForFunction(name=>document.querySelector('.asset-name')?.textContent===name+'.mp4',{},name);
   await p.click('.asset-add');
   await p.waitForSelector('.tl-clip[data-kind=video]');
   await p.click('#project-save');
   await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
   const before=fs.readdirSync(path.join(c.store,'projects')).sort().map(x=>fs.readFileSync(path.join(c.store,'projects',x)));
   await change('',true);await change(goal,false);
   const original=await encode();
   await change(goal,true);
   const normal=await encode();
   assert.ok(Math.abs(levels(original)[0]-Number(goal))>3,JSON.stringify(levels(original)));
   const decoded=levels(normal);
   assert.ok(Math.abs(decoded[0]-Number(goal))<=1&&decoded[1]<=-3,JSON.stringify(decoded));
   assert.equal(firstPixel(normal),firstPixel(original));
   assert.deepEqual(fs.readdirSync(path.join(c.store,'projects')).sort().map(x=>fs.readFileSync(path.join(c.store,'projects',x))),before);
   console.log(name,'unmodified',levels(original),'normalized',decoded);
  }
  const project=await p.evaluate(async()=> (await fetch('/api/project/'+localStorage.getItem('cutStudioLast')).then(r=>r.json())).project);
  for(const bad of ['-14',-17,{},true]){
   const response=await fetch(c.info+'api/render',{method:'POST',headers:{'Content-Type':'application/json','X-Cut-Studio':'local'},body:JSON.stringify({...project,loudnessTarget:bad})});
   assert.equal(response.status,400);
  }
  const previous=fs.readdirSync(path.join(c.store,'exports'));
  const silent={...project,clips:project.clips.map(c=>({...c,volume:0})),loudnessTarget:-16};
  const r=await fetch(c.info+'api/render',{method:'POST',headers:{'Content-Type':'application/json','X-Cut-Studio':'local'},body:JSON.stringify(silent)});
  assert.equal(r.status,202);
  const {id}=await r.json();let job;
  for(let i=0;i<100;i++){await new Promise(resolve=>setTimeout(resolve,300));job=await fetch(c.info+'api/render/'+id).then(r=>r.json());if(job.state==='failed'||job.state==='complete')break;}
  assert.equal(job.state,'failed');assert.match(job.error,/무음/);
  assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')),previous);
  assert.deepEqual(c.errors,[]);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
