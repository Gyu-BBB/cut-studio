const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),child=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const run=args=>child.execFileSync(ff,['-v','error','-nostdin','-xerror',...args],{timeout:45000});

(async()=>{
 const c=await launch(),p=c.page;
 try{
   const files=['red','blue'].map((color,i)=>{
     const file=path.join(c.store,color+'.mp4');
     run(['-f','lavfi','-i','color=c='+color+':s=320x180:r=30',
       '-f','lavfi','-i','sine=f='+[420,810][i]+':sample_rate=48000','-af','volume=4',
       '-t','1','-c:v','libx264','-threads','1','-c:a','aac',file]);
     return file;
   });
   await p.goto(c.info,{waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip');
   await p.click('#project-new');
   await p.select('#new-project-form [name=profile]','1280x720');
   await p.select('#new-project-form [name=fps]','30');
   await p.click('#new-project-form button[type=submit]');
   await (await p.$('#media-input')).uploadFile(...files);
   await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===2);
   for(const [name,start,source,len] of [['red',2,0,2],['blue',4,2,3]]){
     const id=await p.$$eval('.asset-card',(cards,name)=>cards.find(x=>x.querySelector('.asset-name').textContent===name+'.mp4')?.dataset.assetId,name);
     await p.click('.asset-card[data-asset-id="'+id+'"] .asset-info');
     await p.waitForFunction(()=>document.querySelector('#source-screen video')?.readyState>=2);
     const frame=(key,value)=>p.$eval('#three-'+key,(el,v)=>{el.value=String(v);el.dispatchEvent(new Event('input',{bubbles:true}));},value);
     await p.click('#three-point-edit summary'); await p.select('#three-target','v1');
     await frame('srcIn',source);await frame('srcOut',source+len);await frame('seqIn',start);await p.click('#three-insert');
     await p.waitForSelector('#source-overlay[open]',{hidden:true});
   }
   await p.click('#project-save');
   await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind=video]').length===2);
   const id=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
   const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
   assert.deepEqual(saved.clips.map(x=>[x.start,x.duration,x.sourceIn].map(t=>Math.round(t*30))),[[2,2,0],[4,3,2]]);
   await p.click('#project-export');
   await p.waitForSelector('#export-link:not([hidden])',{timeout:45000});
   const output=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   const rgb=run(['-i',output,'-an','-vf','scale=1:1','-pix_fmt','rgb24','-f','rawvideo','-']);
   assert.equal(rgb.length,21);
   let colors='';
   for(let i=0;i<rgb.length;i+=3)colors+=rgb[i]>200?'r':rgb[i+2]>200?'b':Math.max(...rgb.subarray(i,i+3))<20?'_':'?';
   assert.equal(colors,'__rrbbb');
   const pcm=run(['-i',output,'-vn','-ac','1','-f','s16le','-']);
   const rms=(frame)=>{
     const begin=1600*frame+500,end=1600*frame+1100;
     let sum=0;for(let i=begin;i<end;i++)sum+=pcm.readInt16LE(i*2)**2;
     return Math.sqrt(sum/(end-begin));
   };
   assert.ok(rms(0)<90&&rms(2)>250&&rms(6)>250);
   assert.deepEqual(c.errors,[]);
   console.log('Chrome: real source edit, save/reopen, and exact 30fps MP4 first/last video + audio.');
 }finally{await c.cleanup();}
})().catch(err=>{console.error(err);process.exitCode=1;});
