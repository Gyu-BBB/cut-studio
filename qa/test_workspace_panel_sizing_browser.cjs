'use strict';
const assert=require('node:assert/strict');
const {launch}=require('./test_audio_meter_browser.cjs');

(async()=>{
 const c=await launch(),p=c.page,dims=()=>p.evaluate(()=>Object.fromEntries([
   ['media','.media-panel','width'],['properties','.properties-panel','width'],['timeline','.timeline-panel','height'],
   ['viewer','.viewer-panel','width']].map(([key,id,axis])=>[key,Math.round(document.querySelector(id).getBoundingClientRect()[axis])])));
 const s=k=>'[data-workspace-sizer="'+k+'"]';
 const near=(a,b)=>assert.ok(Math.abs(a-b)<=1,a+' ≠ '+b);
 const stored=()=>p.evaluate(()=>JSON.parse(localStorage.getItem('cutStudioWorkspaceSizingV1')||'null'));
 const hidden=()=>p.$$eval('.workspace-splitter',xs=>xs.map(x=>x.hidden));
 async function drag(key,dx,dy){
   const point=await p.$eval(s(key),e=>{const b=e.getBoundingClientRect();return {x:b.left+b.width/2,y:b.top+b.height/2};});
   await p.mouse.move(point.x,point.y);await p.mouse.down();
   await p.mouse.move(point.x+dx,point.y+dy,{steps:5});await new Promise(ok=>setTimeout(ok,80));
   const active=await dims();
   await p.mouse.up();
   return active;
 }
 try{
   await p.setViewport({width:1480,height:920});
   await p.goto(c.info,{waitUntil:'networkidle0'});
   await p.waitForSelector(s('media'));
   const initial=await dims();
   assert.equal(await p.$eval('html',d=>d.lang),'ko');
   assert.equal(await p.$eval(s('media'),e=>e.getAttribute('aria-label')),'미디어 패널 너비');
   assert.equal(await p.$eval(s('timeline'),e=>e.getAttribute('role')),'separator');
   assert.equal(await p.$eval(s('timeline'),e=>e.getAttribute('aria-orientation')),'horizontal');
   assert.deepEqual(await hidden(),[false,false,false]);
   assert.equal(await stored(),null);
   near((await drag('media',76,0)).media,initial.media+76);
   near((await drag('properties',-56,0)).properties,initial.properties+56);
   near((await drag('timeline',0,-72)).timeline,initial.timeline+72);
   const beforeKeys=await dims(),playhead=await p.$eval('#playhead-time',e=>e.textContent);
   await p.focus(s('media'));await p.keyboard.press('ArrowLeft');
   near((await dims()).media,beforeKeys.media-8);
   await p.focus(s('timeline'));await p.keyboard.down('Shift');await p.keyboard.press('ArrowDown');await p.keyboard.up('Shift');
   near((await dims()).timeline,beforeKeys.timeline-32);
   assert.equal(await p.$eval('#playhead-time',e=>e.textContent),playhead);
   const saved=await stored(),wanted=await dims();
   await p.reload({waitUntil:'networkidle0'});
   assert.deepEqual(await dims(),wanted);
   const aria=await p.$eval(s('timeline'),e=>Number(e.getAttribute('aria-valuenow')));
   assert.equal(aria,wanted.timeline);
   await p.select('#ui-language','en');
   await p.waitForFunction(()=>document.querySelector('[data-workspace-sizer=properties]').getAttribute('aria-label')==='Properties panel width');
   assert.equal(await p.$eval('#reset-workspace-layout',e=>e.textContent),'Reset workspace layout');
   await p.focus(s('properties'));await p.keyboard.press('End');
   assert.ok((await dims()).viewer>=345);
   await p.keyboard.press('Home');
   assert.equal((await dims()).properties,190);
   await p.keyboard.press('0');
   near((await dims()).properties,initial.properties);
   const afterResetAxis=await stored();
   assert.equal(afterResetAxis.properties,null);
   assert.equal(afterResetAxis.media,saved.media);
   await p.setViewport({width:390,height:750});
   await p.waitForFunction(()=>[...document.querySelectorAll('.workspace-splitter')].every(x=>x.hidden));
   const narrow=await p.evaluate(()=>{
     const outer=document.querySelector('.workspace').getBoundingClientRect(),panels=[...document.querySelectorAll('.editing-deck>.panel')].map(e=>e.getBoundingClientRect());
     return {scroll:document.documentElement.scrollWidth,width:innerWidth,edges:panels.map(x=>x.right),outer:outer.right};
   });
   assert.ok(narrow.edges.every(x=>x<=narrow.outer+1)&&narrow.scroll<=narrow.width+1,JSON.stringify(narrow));
   assert.deepEqual(await stored(),afterResetAxis);
   await p.setViewport({width:320,height:650});
   await p.waitForFunction(()=>document.documentElement.scrollWidth<=innerWidth+1);
   await p.setViewport({width:1480,height:540});
   await p.waitForFunction(()=>!document.querySelector('[data-workspace-sizer=media]').hidden&&document.querySelector('[data-workspace-sizer=timeline]').hidden);
   assert.deepEqual(await hidden(),[false,false,true]);
   assert.deepEqual(await stored(),afterResetAxis);
   await p.setViewport({width:1480,height:920});
   await p.waitForFunction(()=>!document.querySelector('[data-workspace-sizer=timeline]').hidden);
   near((await dims()).media,wanted.media);near((await dims()).timeline,wanted.timeline);
   await p.click('#reset-workspace-layout');
   assert.deepEqual(await dims(),initial);
   assert.equal(await stored(),null);
   await p.focus(s('media'));await p.keyboard.press('ArrowRight');
   assert.ok((await dims()).media>initial.media);
   await p.keyboard.press('0');
   assert.equal(await stored(),null);
   assert.deepEqual(await dims(),initial);
   assert.equal(await p.evaluate(()=>document.title.startsWith('●')),false);
   assert.deepEqual(c.errors,[]);
   console.log('PASS live pointer+keyboard, bounded sidebar and timeline, Korean/English, reload, narrow/short fallback, reset defaults',JSON.stringify({initial,wanted,narrow}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
