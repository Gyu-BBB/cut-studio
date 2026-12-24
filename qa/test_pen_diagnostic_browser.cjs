'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
  assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
  const c=await launch(),p=c.page;
  try{
    await p.goto(c.info+'pen-diagnostic.html',{waitUntil:'networkidle0'});
    const get=()=>p.$eval('#pen-report',e=>JSON.parse(e.textContent));
    await p.waitForFunction(()=>document.querySelector('#pen-report').textContent.includes('schemaVersion'));
    let result=await get();assert.equal(result.status,'idle');
    assert.ok(result.pointerEventsAvailable&&result.captureAvailable&&result.nativeBrushNormalizationAvailable);
    await p.$eval('#pen-pad',e=>{const r=e.getBoundingClientRect();
      e.dispatchEvent(new PointerEvent('pointerdown',{pointerId:901,pointerType:'pen',pressure:.9,
        clientX:r.left+10,clientY:r.top+10,bubbles:true}));});
    assert.equal((await get()).counts.events,0);
    await p.click('#pen-start');
    const rect=await p.$eval('#pen-pad',e=>{const r=e.getBoundingClientRect();return {x:r.left+20,y:r.top+30,out:r.top-10};});
    const cdp=await p.createCDPSession();
    const send=(type,extra)=>cdp.send('Input.dispatchMouseEvent',{type,pointerType:'pen',
      x:rect.x,y:rect.y,button:'left',buttons:1,...extra});
    await send('mousePressed',{force:.25,tiltX:-25,tiltY:20,clickCount:1});
    await send('mouseMoved',{x:rect.x+45,force:.85,tiltX:35,tiltY:-22});
    // Native pointer capture may deliver an outside move, but its pressure
    // must not contribute; the outside release is lifecycle-only.
    await send('mouseMoved',{y:rect.out,force:.99,tiltX:85,tiltY:85});
    await send('mouseReleased',{y:rect.out,force:0,buttons:0,clickCount:1});
    await p.waitForFunction(()=>JSON.parse(document.querySelector('#pen-report').textContent).counts.completedContacts===1);
    result=await get();
    assert.equal(result.counts.penContacts,1);assert.ok(result.counts.captureAcquired===1);
    assert.equal(result.counts.gotCapture,1);assert.equal(result.counts.lostCapture,1);
    assert.deepEqual(result.ranges.pointerPressure,[.25,.85]);
    assert.deepEqual(result.ranges.nativeBrushPressure,[.25,.85]);
    assert.deepEqual(result.ranges.tiltX,[-25,35]);assert.deepEqual(result.ranges.tiltY,[-22,20]);
    assert.equal(result.fixtureStatus,'browser_reported_pen_only_unverified');
    assert.equal(result.physicalHardwareVerified,false);
    await p.click('#pen-stop');result=await get();assert.equal(result.status,'stopped');
    const dl=path.join(c.store,'diagnostic-download');fs.mkdirSync(dl);
    await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dl});
    await p.click('#pen-download');
    const output=path.join(dl,'cut-studio-pen-diagnostic.json');
    for(let i=0;i<50&&!fs.existsSync(output);i++)await new Promise(r=>setTimeout(r,60));
    assert.ok(fs.existsSync(output));assert.deepEqual(JSON.parse(fs.readFileSync(output,'utf8')),result);
    assert.doesNotMatch(fs.readFileSync(output,'utf8'),/pointerId|clientX|clientY|userAgent|timestamp/);
    await p.select('#pen-language','en');assert.equal(await p.$eval('html',e=>e.lang),'en');
    await p.click('#pen-reset');assert.equal((await get()).counts.events,0);assert.deepEqual(c.errors,[]);
    console.log(JSON.stringify({standaloneNativePage:true,explicitStart:true,browserSyntheticPen:true,
      pressureRange:result.ranges.pointerPressure,tiltX:result.ranges.tiltX,tiltY:result.ranges.tiltY,
      outsideMoveIgnored:true,captureAcquired:true,localAggregateDownload:true,physicalHardwareVerified:false}));
  }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
