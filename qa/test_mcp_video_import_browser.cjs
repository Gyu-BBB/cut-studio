'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const media=(args)=>execFileSync(ff,['-v','error','-nostdin','-threads','1',...args],{timeout:25000});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  for(const n of ['projects','media'])fs.chmodSync(path.join(c.store,n),0o700);
  const staging=path.join(c.store,'mcp-media-import');fs.mkdirSync(staging,{mode:0o700});
  const fixtures=[];
  for(const [n,color,w,h,freq] of [[1,'red',160,90,440],[2,'blue',192,108,659]]){
   const token=String(n).repeat(32), file=path.join(staging,token+'.mp4');
   media(['-f','lavfi','-i','color='+color+':s='+w+'x'+h+':r=30:d=0.4',
    '-f','lavfi','-i','sine=frequency='+freq+':sample_rate=48000:duration=0.4',
    '-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-c:a','aac','-ac','2',file]);
   fs.chmodSync(file,0o600);
   const orig=fs.readFileSync(file);
   const reply=JSON.parse(execFileSync(py,['-B','qa/test_mcp_video_import.py',c.store,token],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:45000}));
   assert.deepEqual([reply.width,reply.height,reply.duration],[w,h,0.4]);
   assert.deepEqual(fs.readFileSync(file),orig);
   const registered=path.join(c.store,'media',reply.id+'.mp4');
   assert.equal(fs.statSync(registered).mode&0o777,0o600);
   assert.deepEqual(fs.readFileSync(registered),orig);
   assert.equal(fs.statSync(path.join(c.store,'media',reply.id+'.json')).mode&0o777,0o600);
   assert.ok(!fs.readdirSync(path.join(c.store,'media')).some(n=>n.endsWith('.pending')));
   fixtures.push({file,reply,orig});
  }
  async function project(name){
   await p.goto(c.info,{waitUntil:'networkidle0'});
   await p.click('#project-new');
   await p.type('#new-project-form [name=name]',name);
   await p.select('#new-project-form [name=profile]','1280x720');
   await p.click('#new-project-form button[type=submit]');
   await p.waitForFunction(name=>document.title.includes(name),{},name);
  }
  const decode=file=>[
   media(['-i',file,'-vf','scale=4:4,format=rgb24','-an','-f','rawvideo','-']),
   media(['-i',file,'-vn','-f','s16le','-'])
  ];
  async function placeSaveRender(card,reopen){
   await p.waitForSelector(card);
   await p.$eval(card+' .asset-add',e=>e.click());
   await p.waitForSelector('.tl-clip[data-kind=video]');
   const save=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');assert.equal((await save).status(),200);
   if(reopen){await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-kind=video]');}
   const prior=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==old;},{timeout:30000},prior);
   return decode(path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download)));
  }
  for(const [i,{file,reply}] of fixtures.entries()){
   await project('MCP Import Fixture '+i);
   await p.click('#attach-approved-video');
   await p.waitForSelector('#attach-approved-dialog[open]');
   await p.type('#attach-approved-id',reply.id);
   await p.click('#attach-approved-submit');
   const a=await placeSaveRender('[data-asset-id="'+reply.id+'"]',true);
   await project('GUI Import Control '+i);
   await (await p.$('#media-input')).uploadFile(file);
   const b=await placeSaveRender('.asset-card',false);
   assert.deepEqual(a,b);
   assert.equal(a[0].length,12*4*4*3);
   assert.ok(a[1].some(Boolean));
  }
  assert.deepEqual(c.errors,[]);
  console.log('MED-01: two approved synthetic videos preserved original bytes; actual Chrome attach/place/save/reopen and decoded MP4 A/V matched ordinary UI import exactly.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
