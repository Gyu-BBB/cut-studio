const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const values=require('./fixtures/title-color-values.json');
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
  const project={id:'title-color-fixture',name:'title color metadata fixture',version:1,width:1280,height:720,fps:30,
    tracks:[{id:'v1',name:'Video',type:'visual'}],assets:[],
    clips:[{id:'target',kind:'text',trackId:'v1',start:0,duration:1,sourceIn:0,
     text:'샘플 제목\nPrivate synthetic title',fontSize:70,fontFamily:'Arial',textAlign:'left',
     color:'#8833ff',lineSpacing:11,scale:.8,opacity:.5,x:.3,y:.7}]};
  await post('api/save',project);
  const file=path.join(c.store,'projects',project.id+'.cutstudio.json');
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),project.id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='title color metadata fixture');
  await p.$eval('.tl-clip',e=>e.focus());
  await p.keyboard.press('Enter');
  const selector='[data-clip-field=color]';
  await p.waitForSelector(selector,{visible:true});
  const save=async()=>{
   const res=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');await res;
   return JSON.parse(fs.readFileSync(file));
  };
  const original=await save();
  assert.equal(original.clips[0].color,'#8833ff');
  for(const color of values){
   await p.$eval(selector,(e,v)=>{e.value=String(v);e.dispatchEvent(new Event('change',{bubbles:true}));},color);
   const expected=structuredClone(original);expected.clips[0].color=color;
   assert.deepEqual(await save(),expected);
  }
  assert.deepEqual(c.errors,[]);
  console.log('PASS actual Chrome inspector saves native opaque title colors at RGB endpoints and mixed channels; title text/style/transform/timing kept');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
