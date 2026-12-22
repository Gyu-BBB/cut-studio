const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const values=require('./fixtures/clip-volume-values.json');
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
  const {asset}=await post('api/assets',localWav(),'volume-synthetic.wav');
  const project={id:'volume-fixture',name:'volume metadata fixture',version:1,width:1280,height:720,fps:30,
    tracks:[{id:'a1',name:'Audio',type:'audio',audioGainDb:2.2,audioSolo:true}],
    assets:[asset],clips:[{id:'target',kind:'audio',trackId:'a1',assetId:asset.id,
      start:0,duration:.8,sourceIn:0,volume:.5,audioFadeIn:.1}]};
  await post('api/save',project);
  const file=path.join(c.store,'projects',project.id+'.cutstudio.json');
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),project.id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='volume metadata fixture');
  await p.$eval('.tl-clip',e=>e.focus());
  await p.keyboard.press('Enter');
  const selector='[data-clip-field=volume]';
  await p.waitForSelector(selector,{visible:true});
  const save=async()=>{
   const res=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');await res;
   return JSON.parse(fs.readFileSync(file));
  };
  const original=await save();
  assert.equal(original.clips[0].volume,.5);
  for(const row of values){
   await p.$eval(selector,(e,v)=>{e.value=String(v);e.dispatchEvent(new Event('change',{bubbles:true}));},row.percent);
   const expected=structuredClone(original);expected.clips[0].volume=row.scalar;
   assert.deepEqual(await save(),expected);
  }
  assert.deepEqual(c.errors,[]);
  console.log('PASS actual Chrome inspector saves native clip volume at 0, 73, 200 and 100%; fade/track/asset/timing kept');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
