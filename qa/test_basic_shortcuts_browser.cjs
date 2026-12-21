'use strict';
const assert=require('node:assert/strict');
const {launch}=require('./test_audio_meter_browser.cjs');

(async()=>{
 const c=await launch(),p=c.page;
 const key=k=>p.keyboard.press(k);
 const chord=async (mods,k)=>{
  for(const m of mods)await p.keyboard.down(m);
  try{await key(k);}finally{for(const m of [...mods].reverse())await p.keyboard.up(m);}
 };
 const blur=()=>p.evaluate(()=>document.activeElement.blur());
 const count=()=>p.$$eval('.tl-clip',nodes=>nodes.length);
 const time=()=>p.$eval('#playhead-time',x=>x.textContent);
 const stopped=()=>p.$eval('#playback-rate',x=>x.dataset.direction==='stopped');
 const waitCount=n=>p.waitForFunction(n=>document.querySelectorAll('.tl-clip').length===n,{},n);
 const name=()=>p.$eval('#project-name',x=>x.value);
 const dirty=()=>p.evaluate(()=>document.title.startsWith('●'));
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.click('#project-new');await p.click('#new-project-form button[type=submit]');
  await waitCount(0);
  await p.click('#add-text');await waitCount(1);await blur();
  for(let i=0;i<12;i++)await key('ArrowRight');
  const at=await time();assert.match(at,/:12$/);
  await chord(['Shift'],'KeyD');await chord(['Alt'],'Delete');await chord(['Meta'],'ArrowLeft');
  assert.equal(await count(),1,'modified editing keys did not edit');
  assert.equal(await time(),at,'modified arrow did not seek');
  await key('d');await waitCount(2);
  await chord(['Meta'],'z');await waitCount(1);
  await chord(['Meta','Shift'],'KeyZ');await waitCount(2);
  await chord(['Control'],'z');await waitCount(1);
  await chord(['Control'],'y');await waitCount(2);
  assert.equal(await dirty(),true);
  await chord(['Meta'],'s');await p.waitForFunction(()=>!document.title.startsWith('●'));
  const savedName=await name();
  await p.reload({waitUntil:'networkidle0'});await waitCount(2);assert.equal(await name(),savedName);
  await p.focus('.tl-clip');await key('Enter');
  assert.ok(await p.$('.tl-clip.is-selected'));
  await key('Delete');await waitCount(1);
  await chord(['Meta'],'z');await waitCount(2);
  await p.focus('.tl-clip');await key('Enter');await key('Backspace');await waitCount(1);

  // Native input and real clip textarea type keys (including editing keys) normally.
  await p.focus('#project-name');await p.keyboard.type(' djkl');await key('Backspace');
  assert.ok((await name()).endsWith(' djk'));
  assert.equal(await stopped(),true);assert.equal(await count(),1);
  await blur();await p.focus('.tl-clip');await key('Enter');
  const ta='textarea[data-clip-field="text"]';
  await p.focus(ta);await key('End');await p.keyboard.type(' djkl');await key('Backspace');
  assert.match(await p.$eval(ta,x=>x.value),/ djk/);
  assert.equal(await stopped(),true);assert.equal(await count(),1);

  await blur();
  // Actual browser contenteditable inside a non-editor page area exercises native typing.
  await p.evaluate(()=>{
    const e=document.createElement('div'), child=document.createElement('span');
    e.id='test-contenteditable';e.contentEditable='true';child.textContent='start';e.append(child);
    document.body.append(e);e.focus();
  });
  await key('End');await p.keyboard.type(' djkl');await key('Backspace');
  assert.match(await p.$eval('#test-contenteditable',x=>x.textContent),/ djk/);
  assert.equal(await stopped(),true);assert.equal(await count(),1);
  await p.evaluate(()=>document.getElementById('test-contenteditable').remove());

  await p.click('#export-format-open');await p.waitForSelector('#export-format-dialog[open]');
  const modalAt=await time();
  await p.focus('#export-format-dialog button');
  for(const k of ['d','Delete','ArrowRight','l'])await key(k);
  assert.equal(await time(),modalAt);assert.equal(await count(),1);assert.equal(await stopped(),true);
  await key('Escape');await p.waitForSelector('#export-format-dialog[open]',{hidden:true});
  await p.focus('#playback-toggle');await key('Space');assert.equal(await stopped(),false,'focused play button activates once');
  await blur();await key('Space');assert.equal(await stopped(),true);
  await chord(['Alt'],'Space');assert.equal(await stopped(),true);
  await key('l');assert.equal(await stopped(),false);await key('k');assert.equal(await stopped(),true);

  // Repeat notifications from the browser don't replay a mutation/global save/transport toggle.
  await p.click('#add-text');await waitCount(2);await blur();
  await p.keyboard.down('Meta');await p.keyboard.down('z');await waitCount(1);
  await p.keyboard.down('z');assert.equal(await count(),1);
  await p.keyboard.up('z');await p.keyboard.up('Meta');
  assert.deepEqual(c.errors,[]);
  console.log('PASS real Mac Chrome: shortcuts, modifier and repeat guards, native input/textarea/contenteditable, modal and native button activation.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
