const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const run=args=>execFileSync(ff,['-v','error','-nostdin',...args],{timeout:15000});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  async function post(endpoint,body,name){
   const resp=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
    body:name?body:JSON.stringify(body)});
   assert.ok(resp.ok,await resp.clone().text());return resp.json();
  }
  const generate=(name,color,freq)=>{
   const f=path.join(c.store,name);
   run(['-f','lavfi','-i','color='+color+':s=160x90:r=30:d=1.5',
   '-f','lavfi','-i','sine=frequency='+freq+':sample_rate=48000:duration=1.5',
   '-threads','1','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-ac','2',f]);
   return f;
  };
  const orig=generate('synthetic-original.mp4','red',440);
  const repl=generate('synthetic-replacement.mp4','cyan',770);
  const old=(await post('assets',fs.readFileSync(orig),path.basename(orig))).asset;
  const replacement=(await post('assets',fs.readFileSync(repl),path.basename(repl))).asset;
  assert.notEqual(old.id,replacement.id);
  const id='native-missing-relink';
  const doc={id,name:'PRJ-04 owned missing source',version:1,width:1280,height:720,fps:30,assets:[old],
   tracks:[{id:'v1',name:'Video',type:'visual'}],
   clips:[{id:'cut',kind:'video',trackId:'v1',assetId:old.id,start:.2,duration:.8,sourceIn:.4}]};
  await post('save',doc);
  await post('save',{...doc,id:'native-dialog-control',name:'PRJ-04 native dialog control'});
  const folder=path.join(c.store,'projects'),media=path.join(c.store,'media');
  fs.chmodSync(folder,0o700);
  const file=ident=>path.join(folder,ident+'.cutstudio.json');
  const before=fs.readFileSync(file(id));
  // Remove only the generated imported fixture, leaving its legitimate sidecar.
  fs.unlinkSync(path.join(media,old.id+'.mp4'));
  const localReplacement=path.join(media,replacement.id+'.mp4');
  const replacementBytes=fs.readFileSync(localReplacement);
  const wire=execFileSync(py,['-B','qa/test_mcp_missing_relink.py','--browser-bridge',c.store,id,replacement.id],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8'});
  for(const privateId of [old.id,replacement.id,c.store])assert.ok(!wire.includes(privateId));
  const result=JSON.parse(wire);
  function read(ident){return JSON.parse(fs.readFileSync(file(ident)));}
  async function open(ident){
   await p.goto(c.info,{waitUntil:'networkidle0'});
   await p.evaluate(v=>localStorage.setItem('cutStudioLast',v),ident);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=cut]',{visible:true});
  }
  async function save(){
   const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
   await p.click('#project-save');await saved;
   return p.evaluate(()=>localStorage.getItem('cutStudioLast'));
  }
  async function decode(){
   const prev=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==old;},{timeout:24000},prev);
   const out=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   return {video:run(['-i',out,'-map','0:v:0','-vf','scale=1:1','-pix_fmt','rgb24','-f','rawvideo','pipe:1']),
           audio:run(['-i',out,'-map','0:a:0','-f','s16le','pipe:1'])};
  }
  await open(result.projectId);await save();await open(result.projectId);
  const sdk=await decode();
  assert.equal(read(result.projectId).assets[0].id,replacement.id);
  await p.click('#project-open');
  const item=await p.waitForFunction(()=>[...document.querySelectorAll('#project-list button')]
    .find(e=>e.querySelector('strong')?.textContent==='PRJ-04 native dialog control'));
  await item.asElement().click();
  await p.waitForSelector('#relink-review[open]');
  await (await p.$('#relink-review [data-source-id] input[type=file]')).uploadFile(repl);
  await p.waitForFunction(()=>!document.querySelector('#relink-review-apply').disabled);
  await p.click('#relink-review-apply');await p.waitForSelector('#relink-review[open]',{hidden:true});
  const native=await save();assert.notEqual(native,id);assert.notEqual(native,result.projectId);
  await open(native);
  assert.deepEqual(await decode(),sdk);
  const geom=x=>x.clips.map(({trackId,start,duration,sourceIn})=>[trackId,start,duration,sourceIn]);
  assert.deepEqual(geom(read(native)),geom(read(result.projectId)));
  assert.deepEqual(geom(read(native)),geom(JSON.parse(before)));
  assert.equal(sdk.video.length,90);assert.ok(sdk.audio.some(Boolean));
  const near=(f,rgb)=>assert.ok(sdk.video.subarray(f*3,f*3+3).every((x,i)=>Math.abs(x-rgb[i])<18));
  near(0,[0,0,0]);near(5,[0,0,0]);near(6,[0,255,255]);near(29,[0,255,255]);
  assert.deepEqual(fs.readFileSync(file(id)),before);
  assert.deepEqual(fs.readFileSync(localReplacement),replacementBytes);
  assert.deepEqual(c.errors,[]);
  console.log('PRJ-04 native missing-media dialog parity on Mac Chrome: source window preserved, save/reopen, 30 decoded frames and PCM exactly match approved relink.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
