'use strict';
const assert=require('node:assert/strict');
const {launch}=require('./test_audio_meter_browser.cjs');

(async()=>{
  const c=await launch(),p=c.page,seen=[];
  let respond='dismiss';
  p.removeAllListeners('dialog');
  p.on('dialog',async d=>{
    seen.push({type:d.type(),message:d.message()});
    await d[respond]().catch(()=>{});
  });
  const title=()=>p.$eval('#project-name',e=>e.value);
  const count=()=>p.$$eval('.tl-clip',all=>all.length);
  const dirty=()=>p.evaluate(()=>document.title.startsWith('●'));
  const waitTitle=name=>p.waitForFunction(n=>document.querySelector('#project-name').value===n,{},name);
  async function make(name){
    await p.click('#project-new');await p.waitForSelector('#new-overlay[open]');
    await p.$eval('#new-project-form [name=name]',(x,name)=>x.value=name,name);
    await p.click('#new-project-form button[type=submit]');await waitTitle(name);assert.equal(await count(),0);
  }
  async function save(){
    await p.click('#project-save');
    await p.waitForFunction(()=>!document.querySelector('#project-save').disabled&&!document.title.startsWith('●'));
  }
  async function projectRow(name){
    await p.waitForSelector('#open-overlay[open]');
    const b=await p.evaluateHandle(x=>[...document.querySelectorAll('#project-list button')]
      .find(e=>e.querySelector('strong')?.textContent===x),name);
    return b.asElement();
  }
  const open=async name=>{await p.click('#project-open');const b=await projectRow(name);assert.ok(b);await b.click();};
  const expect=async(action,type,n=seen.length)=>{
    await action().catch(e=>{
      if(type==='beforeunload'&&/timeout|ERR_ABORTED/i.test(e.message))return;
      throw e;
    });
    assert.equal(seen.length,n+1,JSON.stringify(seen));
    assert.equal(seen.at(-1).type,type,JSON.stringify(seen.at(-1)));
  };
  try{
    await p.goto(c.info,{waitUntil:'networkidle0'});
    await make('Guard Alpha');await save();
    await make('Guard Beta');await p.click('#add-text');await save();
    await open('Guard Alpha');await waitTitle('Guard Alpha');assert.deepEqual(seen,[]);
    await p.click('#add-text');assert.equal(await count(),1);
    respond='dismiss';
    await expect(()=>open('Guard Beta'),'confirm');
    assert.match(seen.at(-1).message,/저장하지 않은 변경/);
    assert.equal(await title(),'Guard Alpha');assert.equal(await count(),1);assert.equal(await dirty(),true);
    respond='accept';
    await expect(async()=>{const b=await projectRow('Guard Beta');await b.click();},'confirm');
    await waitTitle('Guard Beta');assert.equal(await count(),1);assert.equal(await dirty(),false);
    await p.select('#ui-language','en');
    await p.click('#add-text');assert.equal(await count(),2);
    respond='dismiss';
    await expect(()=>p.click('#project-new'),'confirm');
    assert.match(seen.at(-1).message,/without saving your changes/i);
    assert.equal(await title(),'Guard Beta');assert.equal(await count(),2);
    assert.equal(await p.$('#new-overlay[open]'),null);
    respond='accept';
    await expect(()=>make('Guard Gamma'),'confirm');await save();
    const clean=seen.length;
    await p.reload({waitUntil:'networkidle0',timeout:6000});await waitTitle('Guard Gamma');
    assert.equal(seen.length,clean);
    await p.click('#add-text');assert.equal(await count(),1);
    respond='dismiss';
    await expect(()=>p.reload({waitUntil:'domcontentloaded',timeout:2200}),'beforeunload');
    assert.equal(await count(),1);assert.equal(await dirty(),true);
    respond='accept';
    await expect(()=>p.reload({waitUntil:'networkidle0',timeout:6000}),'beforeunload');
    await waitTitle('Guard Gamma');assert.equal(await count(),0);assert.equal(await dirty(),false);
    // The real click must hit the title, not an overflowing Open/Export button.
    assert.equal(await p.$eval('#project-name',x=>{const r=x.getBoundingClientRect();return document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===x;}),true);
    await p.click('#project-name');assert.equal(await p.evaluate(()=>document.activeElement?.id),'project-name');
    await p.$eval('#project-name',x=>x.select());await p.keyboard.type('Focused name QA');
    assert.equal(await title(),'Focused name QA');assert.equal(await p.evaluate(()=>document.activeElement?.id),'project-name');
    respond='dismiss';
    await expect(()=>p.reload({waitUntil:'domcontentloaded',timeout:2200}),'beforeunload');
    assert.equal(await title(),'Focused name QA');assert.equal(await dirty(),true);
    assert.equal(await p.$('dialog[open]'),null);
    await p.click('#add-text');assert.equal(await count(),1);await save();
    assert.equal(await title(),'Focused name QA');assert.equal(await dirty(),false);
    await p.reload({waitUntil:'networkidle0',timeout:6000});await waitTitle('Focused name QA');
    assert.equal(await count(),1);assert.equal(await dirty(),false);
    await p.focus('.tl-clip');await p.keyboard.press('Enter');
    const textField='textarea[data-clip-field="text"]';
    await p.click(textField);await p.$eval(textField,e=>e.select());await p.keyboard.type('Focused clip text QA');
    assert.equal(await p.evaluate(()=>document.activeElement?.dataset.clipField),'text');
    assert.equal(await dirty(),false,'text edit is pending while the textarea has focus');
    await expect(()=>p.reload({waitUntil:'domcontentloaded',timeout:2200}),'beforeunload');
    assert.equal(await p.$eval(textField,e=>e.value),'Focused clip text QA');
    assert.equal(await dirty(),true);
    const poll=async fn=>{for(let i=0;i<60;i++){if(fn())return;await new Promise(ok=>setTimeout(ok,50));}throw Error('Native close timed out');};
    let warningCount=seen.length;
    await p.close({runBeforeUnload:true});await poll(()=>seen.length>warningCount);
    assert.equal(seen.at(-1).type,'beforeunload');assert.equal(p.isClosed(),false);
    assert.equal(await p.$eval(textField,e=>e.value),'Focused clip text QA');
    warningCount=seen.length;respond='accept';
    await p.close({runBeforeUnload:true});await poll(()=>p.isClosed());
    assert.equal(seen.length,warningCount+1);assert.equal(seen.at(-1).type,'beforeunload');
    assert.deepEqual(c.errors,[]);
    console.log('PASS: real Chrome dirty Open/New, clean switches/reloads, native reload/close cancel/accept, focused title/text edits',seen.map(x=>x.type));
  }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
