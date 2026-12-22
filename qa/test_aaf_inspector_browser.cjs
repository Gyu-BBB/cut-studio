'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),http=require('node:http');
const {createHash}=require('node:crypto'),{execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');

(async()=>{
 const python=process.env.CUT_STUDIO_AAF_PYTHON;
 const upstream=process.env.CUT_STUDIO_AAF_FIXTURE;
 assert.ok(python&&upstream,'See qa/AAF-INSPECTOR.md for the optional pinned parser and actual fixture.');
 const original=fs.readFileSync(upstream),hash='be513199eb84f554421da2523b202183a43c8a68e9703f9d0e8541f6e831b9e9';
 assert.equal(createHash('sha256').update(original).digest('hex'),hash);
 const c=await launch(),p=c.page;
 let requests=0;
 const trap=http.createServer((req,res)=>{requests++;res.writeHead(404).end();});
 await new Promise(resolve=>trap.listen(0,'127.0.0.1',resolve));
 const marker='no-aaf-locator-may-be-requested';
 const locator='http://127.0.0.1:'+trap.address().port+'/'+marker;
 try{
  const composed=path.join(c.store,'known-cuts.aaf');
  execFileSync(python,['-B',path.join(__dirname,'aaf_reference_fixture.py'),composed,locator]);
  const fixed=fs.readFileSync(composed);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');await p.click('#new-project-form button[type=submit]');
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===0);
  const inventory=()=>Promise.all(['projects','media','exports'].map(async d=>(await fs.promises.readdir(path.join(c.store,d))).sort()));
  const before=await inventory();
  await p.click('#aaf-inspect-open');
  const endpoint='/api/exchange/aaf/inspect',upload=async(file,status)=>{
   await Promise.all([p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname===endpoint&&r.status()===status),
     (await p.$('#aaf-inspect-file')).uploadFile(file)]);
   const api=await fetch(c.info+endpoint.slice(1),{method:'POST',headers:{
    'X-Cut-Studio':'local','Content-Type':'application/octet-stream',
   },body:fs.readFileSync(file)});
   assert.equal(api.status,status);
   const result=await api.json();assert.ok(!JSON.stringify(result).includes(marker));return result;
  };
  const plain=await upload(composed,200);assert.equal(plain.mode,'inspect-only');
  const [video,audio,time]=plain.tracks;
  assert.equal(plain.tracks.length,3);
  assert.deepEqual([video.status,video.editRate,video.origin,video.length],['cuts',[30000,1001],100,15]);
  assert.deepEqual(video.cuts.map(c=>[c.offset,c.length,c.source.start,c.source.slotId,c.source.editRate,c.source.locatorPresent]),
    [[0,4,1001,7,[30000,1001],true],[7,8,1020,7,[30000,1001],true]]);
  assert.match(video.cuts[0].source.mobId,/^urn:smpte:umid:[a-f0-9.]+$/);
  assert.equal(video.cuts[0].source.mobId,video.cuts[1].source.mobId);
  assert.deepEqual([audio.status,audio.editRate,audio.cuts[0].offset,audio.cuts[0].length,audio.cuts[0].source.start,
    audio.cuts[0].source.locatorPresent],['cuts',[48000,1],1602,3203,4801,false]);
  assert.deepEqual(time.timecode,{start:107892,nominalFps:30,drop:true});
  await p.waitForFunction(()=>document.querySelector('#aaf-inspect-tracks').textContent.includes('107892'));
  assert.match(await p.$eval('#aaf-inspect-tracks',e=>e.textContent),/7 · 8 → 1020 · 7 · 30000\/1001/);
  assert.ok(!(await p.$eval('#aaf-inspect-dialog',e=>e.innerText)).includes(marker));
  const genuine=await upload(upstream,200);
  assert.equal(genuine.tracks.length,12);
  const nested=genuine.tracks.find(t=>t.id===10),realAudio=genuine.tracks.find(t=>t.id===14);
  assert.deepEqual([nested.kind,nested.status,nested.editRate,nested.length,nested.cuts],['picture','unsupported',[23976,1000],4794,[]]);
  assert.deepEqual([realAudio.kind,realAudio.status,realAudio.cuts],['sound','unsupported',[]]);
  assert.deepEqual(genuine.tracks[0].timecode,{start:86400,nominalFps:24,drop:false});
  assert.match(await p.$eval('#aaf-inspect-note',e=>e.textContent),/가져오지 않아요/);
  await p.click('#aaf-inspect-close');
  await p.select('#ui-language','en');
  await p.click('#aaf-inspect-open');
  const invalid=path.join(c.store,'invalid.aaf');fs.writeFileSync(invalid,'not AAF');
  assert.equal((await upload(invalid,422)).reason,'format');
  await p.waitForFunction(()=>document.querySelector('#aaf-inspect-status').textContent.includes('No supported AAF'));
  const oversized=await new Promise((resolve,reject)=>{
   const req=http.request(c.info+endpoint.slice(1),{method:'POST',headers:{
     'X-Cut-Studio':'local','Content-Type':'application/octet-stream','Content-Length':4*1024*1024+1,
   }},res=>{res.resume();resolve(res.statusCode);});
   req.on('error',reject);req.end();
  });
  assert.equal(oversized,413);
  const corrupt=path.join(c.store,'truncated.aaf');fs.writeFileSync(corrupt,fixed.subarray(0,4096));
  assert.equal((await upload(corrupt,422)).reason,'structure');
  assert.equal(requests,0,'No locator request was made, even on loopback');
  assert.deepEqual(fs.readFileSync(composed),fixed);assert.deepEqual(fs.readFileSync(upstream),original);
  assert.deepEqual(await inventory(),before);assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome AAF: exact rational A/V cuts, source references and DF timecode, genuine nested/timed tracks refused, invalid/oversized/truncated blocked, no locator or project writes.');
 }finally{await new Promise(r=>trap.close(r));await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
