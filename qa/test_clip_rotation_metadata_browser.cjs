const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const values=require('./fixtures/clip-rotation-values.json');
const {execFileSync}=require('node:child_process');
function localPng(){
 return execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-f','lavfi','-i','color=green:s=16x16',
   '-frames:v','1','-threads','1','-c:v','png','-f','image2pipe','pipe:1']);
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
  const {asset}=await post('api/assets',localPng(),'rotation-synthetic.png');
  const project={id:'rotation-fixture',name:'rotation metadata fixture',version:1,width:1280,height:720,fps:30,
    tracks:[{id:'v1',name:'Video',type:'visual',audioGainDb:2.2}],
    assets:[asset],clips:[{id:'target',kind:'image',trackId:'v1',assetId:asset.id,
      start:0,duration:.8,sourceIn:0,opacity:.5,brightness:.1,scale:.8,rotation:12,x:.3,y:.7}]};
  await post('api/save',project);
  const file=path.join(c.store,'projects',project.id+'.cutstudio.json');
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),project.id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='rotation metadata fixture');
  await p.$eval('.tl-clip',e=>e.focus());
  await p.keyboard.press('Enter');
  const selector='[data-clip-field=rotation]';
  await p.waitForSelector(selector,{visible:true});
  const save=async()=>{
   const res=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');await res;
   return JSON.parse(fs.readFileSync(file));
  };
  const original=await save();
  assert.equal(original.clips[0].rotation,12);
  for(const row of values){
   await p.$eval(selector,(e,v)=>{e.value=String(v);e.dispatchEvent(new Event('change',{bubbles:true}));},row.degree);
   const expected=structuredClone(original);expected.clips[0].rotation=row.native;
   assert.deepEqual(await save(),expected);
  }
  assert.deepEqual(c.errors,[]);
  console.log('PASS actual Chrome inspector saves native clip rotation at 0, -73, 180, -180 degrees; scale/position/opacity/brightness/track/asset/timing kept');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
