'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {createHash}=require('node:crypto'),{launch}=require('./test_audio_meter_browser.cjs');
const source=process.env.CUT_STUDIO_PSD_FIXTURES;
const cases=[
 [16,'c78689ea7b576f23bbd8b6b4f4993a365266c3ffc9aaa02cc20bef4a36a9d7a0'],
 [32,'66a4260e6bb8a60deff94031a66fa502c74870d75a723b4180aef02c35a97d0e'],
];
(async()=>{
 assert.ok(source,'Point CUT_STUDIO_PSD_FIXTURES at the pinned MIT fixtures in qa/PSD-PRECISION.md.');
 const c=await launch(),p=c.page;
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');await p.click('#new-project-form button[type=submit]');
  await p.waitForSelector('#psd-import-button');
  const files=()=>fs.readdirSync(path.join(c.store,'media')).sort();
  const before=files();
  for(const [depth,hash] of cases){
   const f=path.join(source,depth+'bit5x5.psd'),body=fs.readFileSync(f);
   assert.equal(createHash('sha256').update(body).digest('hex'),hash);
   const ko=depth===16;
   if(!ko)await p.select('#ui-language','en');
   for(const [picker,endpoint] of [
    ['#psd-import-button + input','api/psd/import'],['#psd-layers-input','api/psd/layers'],
   ]){
    await (await p.$(picker)).uploadFile(f);
    await p.waitForSelector('.psd-import-report[open]');
    const msg=await p.$eval('.psd-import-report',e=>e.innerText);
    assert.match(msg,new RegExp('RGB · '+depth+'-bit · 5 × 5 · '+(ko?'채널 3개':'3 channels')));
    assert.match(msg,/ICC: .* · v2\.1 · RGB/);
    assert.match(msg,ko?/자동으로 8비트로 변환하지 않아요/:/No automatic 8-bit conversion was performed/);
    assert.match(msg,ko?/원본 ICC 정보만 읽었습니다/:/Source ICC metadata read only/);
    const labels=await p.$$eval('.psd-report-actions button',els=>els.map(x=>x.textContent));
    assert.deepEqual(labels,[ko?'닫기':'Close']);
    await p.click('.psd-report-actions button');
    await p.waitForSelector('.psd-import-report',{hidden:true});
    // A caller cannot bypass precision safety by supplying loss consent.
    const response=await fetch(c.info+endpoint,{
      method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream',
        'X-Filename':path.basename(f),'X-PSD-Confirm-Loss':'1'},body,
    });
    assert.equal(response.status,422);
    const reply=await response.json();
    assert.equal(reply.report.layerCount,null);
    assert.equal(reply.report.canFlatten,false);
    assert.equal(reply.report.depthChannels,3);
    assert.deepEqual(reply.report.iccProfile,{state:'unverified',version:'2.1',space:'RGB',class:'display'});
    assert.ok(reply.report.issues.some(r=>r.code==='precision_loss'&&r.level==='block'));
    assert.deepEqual(files(),before);
    assert.equal(await p.$$eval('.tl-clip',els=>els.length),0);
   }
   assert.deepEqual(fs.readFileSync(f),body);
  }
  assert.deepEqual(c.errors,[]);
  console.log('Both licensed real PSDs: 16/32-bit RGB and source ICC report, unsafe output blocked in both import modes, no writes.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
