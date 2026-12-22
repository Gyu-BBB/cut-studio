const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const values=require('./fixtures/track-gain-values.json');
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const source={id:'gain-meta',name:'gain metadata fixture',version:1,fps:30,width:1280,height:720,
    tracks:[{id:'v1',name:'Video',type:'visual',muted:true},{id:'a1',name:'Audio',type:'audio',audioSolo:true}],
    clips:[],assets:[]};
  const r=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
    body:JSON.stringify(source)});
  assert.ok(r.ok,await r.text());
  const file=path.join(c.store,'projects',source.id+'.cutstudio.json');
  const original=JSON.parse(fs.readFileSync(file));
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),source.id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='gain metadata fixture');
  await p.$eval('#audio-meter-tracks',e=>e.open=true);
  const gains={};
  for(const row of values){
   await p.$eval('.cs-am-track-row[data-track-id='+row.track+'] .cs-am-gain',(e,v)=>{
     e.value=String(v);e.dispatchEvent(new Event('change',{bubbles:true}));
   },row.tenths/10);
   const write=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');await write;
   gains[row.track]=row.stored;
   const expected=structuredClone(original);
   for(const track of expected.tracks){
    if(typeof gains[track.id]==='number')track.audioGainDb=gains[track.id];
   }
   assert.deepEqual(JSON.parse(fs.readFileSync(file)),expected);
  }
  assert.deepEqual(c.errors,[]);
  console.log('PASS actual Mac Chrome signed fractional gain, endpoints, zero removes field, all other metadata unchanged');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
