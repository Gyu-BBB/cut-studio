const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const values=require('./fixtures/audio-fades-values.json');
function localWav(){
 const n=8000, b=Buffer.alloc(44+2*n);
 b.write('RIFF');b.writeUInt32LE(b.length-8,4);b.write('WAVEfmt ',8);b.writeUInt32LE(16,16);
 b.writeUInt16LE(1,20);b.writeUInt16LE(1,22);b.writeUInt32LE(8000,24);b.writeUInt32LE(16000,28);
 b.writeUInt16LE(2,32);b.writeUInt16LE(16,34);b.write('data',36);b.writeUInt32LE(n*2,40);
 for(let i=0;i<n;i++)b.writeInt16LE(Math.round(3000*Math.sin(i*2*Math.PI*440/8000)),44+i*2);
 return b;
}
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  async function post(endpoint,body,name){
   const r=await fetch(c.info+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
    body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const {asset}=await post('api/assets',localWav(),'audio-fades-synthetic.wav');
  const project={id:'audio-fades-fixture',name:'audio fade metadata fixture',version:1,width:1280,height:720,fps:30,
    tracks:[{id:'a1',name:'Audio',type:'audio',audioGainDb:2.2,audioSolo:true}],
    assets:[asset],clips:[{id:'target',kind:'audio',trackId:'a1',assetId:asset.id,
      start:0,duration:.8,sourceIn:0,volume:.5,audioFadeIn:.05,audioFadeOut:.07}]};
  await post('api/save',project);
  const file=path.join(c.store,'projects',project.id+'.cutstudio.json');
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),project.id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='audio fade metadata fixture');
  await p.$eval('.tl-clip',e=>e.focus());
  await p.keyboard.press('Enter');
  for(const key of ['audioFadeIn','audioFadeOut'])await p.waitForSelector('[data-clip-field='+key+']',{visible:true});
  const save=async()=>{
   const res=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');await res;
   return JSON.parse(fs.readFileSync(file));
  };
  const original=await save();
  assert.deepEqual([original.clips[0].audioFadeIn,original.clips[0].audioFadeOut],[.05,.07]);
  for(const row of values){
   const next={audioFadeIn:row.fadeInFrames/30,audioFadeOut:row.fadeOutFrames/30};
   for(const [key,val] of Object.entries(next))await p.$eval('[data-clip-field='+key+']',(e,v)=>{e.value=String(v);e.dispatchEvent(new Event('change',{bubbles:true}));},val);
   const expected=structuredClone(original);Object.assign(expected.clips[0],next);
   assert.deepEqual(await save(),expected);
  }
  assert.deepEqual(c.errors,[]);
  console.log('PASS actual Chrome inspector saves native fade pairs incl. half-duration and zero; volume/track/asset/timing kept');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
