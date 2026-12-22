const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const values=require('./fixtures/track-mute-values.json');
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const source={id:'mute-meta',name:'mute metadata fixture',version:1,fps:30,width:1280,height:720,
    tracks:[{id:'v1',name:'Video',type:'visual',audioSolo:true},{id:'a1',name:'Audio',type:'audio',audioGainDb:2.4},{id:'caption',name:'Captions',type:'visual',role:'caption'}],
    clips:[],assets:[]};
  const r=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
    body:JSON.stringify(source)});
  assert.ok(r.ok,await r.text());
  const file=path.join(c.store,'projects',source.id+'.cutstudio.json');
  const original=JSON.parse(fs.readFileSync(file));
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),source.id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='mute metadata fixture');
  const edits={};
  for(const row of values){
   const button='.tl-track[data-track-id='+row.track+'] .tl-track-mute';
   await p.click(button);
   assert.equal(await p.$eval(button,e=>e.getAttribute('aria-pressed')),String(row.muted));
   const write=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');await write;
   edits[row.track]=row.muted;
   const expected=structuredClone(original);
   for(const track of expected.tracks)if(track.id in edits)track.muted=edits[track.id];
   assert.deepEqual(JSON.parse(fs.readFileSync(file)),expected);
   const inMix=await p.$eval('.cs-am-track-row[data-track-id=a1]',e=>e.dataset.inMix);
   assert.equal(inMix,String(row.audioInMix));
  }
  assert.deepEqual(c.errors,[]);
  console.log('PASS actual Mac Chrome explicit mute true/false storage on audio, video and caption tracks, visual-solo gate and other metadata preserved');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
