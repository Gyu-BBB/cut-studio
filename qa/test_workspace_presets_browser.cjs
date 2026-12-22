'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {launch}=require('./test_audio_meter_browser.cjs');

(async()=>{
 const c=await launch(),p=c.page,sel='#workspace-preset',sz='[data-workspace-sizer=media]';
 const layout=()=>p.evaluate(()=>Object.fromEntries([
   ['media','.media-panel'],['viewer','.viewer-panel'],['properties','.properties-panel'],['timeline','.timeline-panel']
 ].map(([k,s])=>[k,['left','top','width','height'].map(x=>Math.round(document.querySelector(s).getBoundingClientRect()[x]))])));
 const editState=()=>p.evaluate(()=>({
   name:document.querySelector('#project-name').value,
   clips:[...document.querySelectorAll('.tl-clip')].map(x=>[x.dataset.clipId,x.dataset.kind,x.innerText]),
   playhead:document.querySelector('#playhead-time').textContent,
   dirty:document.title.startsWith('●')
 }));
 const choose=async value=>{await p.select(sel,value);assert.equal(await p.$eval(sel,e=>e.value),value);return layout();};
 const db=()=>Object.fromEntries(fs.readdirSync(path.join(c.store,'projects')).sort().map(f=>[f,fs.readFileSync(path.join(c.store,'projects',f),'utf8')]));
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.waitForSelector('.tl-clip');
  await p.click('#project-save');
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  const saved=db();assert.ok(Object.keys(saved).length>0);
  await p.focus('#project-name');await p.keyboard.press('End');await p.type('#project-name',' workspace-test');await p.keyboard.press('Tab');
  const state=await editState();assert.ok(state.name.endsWith('workspace-test'));assert.ok(state.clips.length);
  const standard=await layout();
  assert.equal(await p.$eval(sel,e=>e.getAttribute('aria-label')),'작업 공간 프리셋');
  const color=await choose('color');
  assert.ok(color.properties[0]<color.viewer[0]&&color.viewer[0]<color.media[0]);
  assert.equal(color.properties[2],420);
  const audio=await choose('audio');
  assert.ok(audio.media[0]<audio.viewer[0]&&audio.viewer[0]<audio.properties[0]);
  assert.equal(audio.timeline[3],405);
  const graphics=await choose('graphics');
  assert.ok(graphics.properties[0]<graphics.viewer[0]&&graphics.viewer[0]<graphics.media[0]);
  assert.equal(graphics.properties[2],475);
  await p.focus(sz);await p.keyboard.press('ArrowLeft');
  const adjusted=await layout();
  assert.equal(adjusted.media[2],graphics.media[2]+8,'left increases panel on the right');
  await p.click('#workspace-preset-save');
  assert.equal(await p.$eval(sel,e=>e.value),'custom');
  assert.deepEqual(await choose('edit'),standard);
  assert.deepEqual(await choose('custom'),adjusted);
  assert.deepEqual(await editState(),state);
  assert.deepEqual(db(),saved);
  await p.select('#ui-language','en');
  await p.waitForFunction(()=>document.querySelector('#workspace-preset').getAttribute('aria-label')==='Workspace presets');
  assert.deepEqual(await p.$$eval(sel+' option',opts=>opts.map(x=>x.textContent)),['Editing','Color','Audio','Graphics','My layout']);
  await p.reload({waitUntil:'networkidle0'});
  assert.equal(await p.$eval(sel,e=>e.value),'custom');
  assert.deepEqual(await layout(),adjusted);
  await p.setViewport({width:390,height:750});
  await p.waitForFunction(()=>!document.querySelector('.editing-deck').hasAttribute('data-workspace-flipped'));
  assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  await p.setViewport({width:1480,height:920});
  await p.waitForFunction(()=>document.querySelector('.editing-deck').hasAttribute('data-workspace-flipped'));
  assert.deepEqual(await layout(),adjusted);
  await p.click('#reset-workspace-layout');
  assert.deepEqual(await layout(),standard);
  assert.deepEqual(await choose('custom'),adjusted,'reset keeps saved layout');
  assert.deepEqual(db(),saved);
  assert.deepEqual(c.errors,[]);
  console.log('PASS four workspace presets, switching sides, keyboard resizing, My layout persistence, narrow fallback, Korean/English, and untouched edit/project data');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
