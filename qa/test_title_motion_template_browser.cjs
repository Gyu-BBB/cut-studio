const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch(), p=c.page,ff='/opt/homebrew/bin/ffmpeg';
 try{
   await p.goto(c.info,{waitUntil:'networkidle0'});
   const create=async name=>{
     await p.click('#project-new');await p.type('#new-project-form [name=name]',name);
     await p.select('#new-project-form [name=profile]','1280x720');await p.select('#new-project-form [name=fps]','24');
     await p.click('#new-project-form button[type=submit]');
   };
   const set=(id,val)=>p.$eval('#'+id,(e,v)=>{e.value=String(v);},val);
   const save=async name=>{
     await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
     return fs.readdirSync(path.join(c.store,'projects')).map(f=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',f)))).find(o=>o.name===name);
   };
   await create('Motion first');await p.click('#title-motion-open');await p.select('#title-motion-recipe','lower');
   assert.deepEqual(await p.$$eval('#title-motion-recipe option',v=>v.map(e=>e.value)),['title','lower','intro']);
   const font=await p.$$eval('#title-motion-font option',v=>(v[1]??v[0]).value);await p.select('#title-motion-font',font);
   await set('title-motion-text','First clip');await set('title-motion-color','#00ccff');await set('title-motion-duration',1.2);
   await set('title-motion-name','Motion shared');await p.click('#title-motion-store');
   await p.waitForFunction(()=>document.querySelector('#title-motion-library').value==='0');
   await p.click('#title-motion-add');await p.waitForSelector('.tl-clip[data-kind=text]');
   const first=await save('Motion first'), a=first.clips[0];
   assert.equal(a.text,'First clip');assert.equal(a.textAlign,'left');
   assert.equal(a.fontFamily,font);assert.ok(a.motionKeys.length===4&&a.transformKeys.opacity.length===4);
   await p.reload({waitUntil:'networkidle0'});
   await create('Motion second');await p.click('#title-motion-open');await p.select('#title-motion-library','0');await p.click('#title-motion-load');
   assert.equal(await p.$eval('#title-motion-text',e=>e.value),'First clip');assert.equal(await p.$eval('#title-motion-color',e=>e.value),'#00ccff');
   assert.equal(await p.$eval('#title-motion-font',e=>e.value),font);
   await set('title-motion-text','Changed title');await set('title-motion-color','#ff2200');
   await p.click('#title-motion-add');await p.waitForSelector('.tl-clip[data-kind=text]');
   const second=await save('Motion second'), b=second.clips[0];
   assert.equal(b.text,'Changed title');assert.equal(b.color,'#ff2200');assert.deepEqual(b.motionKeys,a.motionKeys);
   assert.notEqual(b.id,a.id);
   await p.click('#seek-start');await p.click('#playback-toggle');
   await p.waitForFunction(()=>document.querySelector('#playhead-time').textContent!=='00:00:00:00');
   await p.waitForFunction(()=>{
     const e=document.querySelector('#viewer-canvas'), d=e.getContext('2d').getImageData(190,530,400,60).data;
     for(let i=0;i<d.length;i+=4)if(d[i]>160&&d[i+1]<100)return true;return false;
   });
   await p.click('#project-export');await p.waitForSelector('#export-link:not([hidden])',{timeout:30000});
   const file=path.join(c.store,'exports',await p.$eval('#export-link',x=>x.download));
   const raw=execFileSync(ff,['-v','error','-i',file,'-vf',"select='eq(n,1)+eq(n,10)',format=rgb24",'-fps_mode','passthrough','-f','rawvideo','-'],{maxBuffer:1280*720*3*2+65536});
   const length=1280*720*3;assert.equal(raw.length,2*length);
   const bounds=[];
   for(let frame=0;frame<2;frame++){
     let minX=1280,maxX=-1,count=0;
     for(let y=480;y<620;y++)for(let x=0;x<1000;x++){
       const at=frame*length+(y*1280+x)*3;
       if(raw[at]>55&&raw[at+1]<60&&raw[at+2]<55){minX=Math.min(minX,x);maxX=Math.max(maxX,x);count++;}
     }
     bounds.push({minX,maxX,count});
   }
   assert.ok(bounds[0].count>100&&bounds[1].count>100&&bounds[1].minX-bounds[0].minX>60,JSON.stringify(bounds));
   assert.deepEqual(c.errors,[]);
   console.log('GFX-19 Mac Chrome: three recipes, named cross-project reuse/reload, changed text/color and installed font, live playback and decoded native title motion.',bounds);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
