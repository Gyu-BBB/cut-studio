const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const fixture=require('./fixtures/marker-placement.json');
const contract=require('../static/marker-placement.js');
const move=require('./fixtures/marker-move.json');
for(const r of move)assert.equal(contract.checkMove(r.count,r.fps,r.before,r.target),r.error);
for(const r of fixture)assert.equal(contract.check(r.count,r.fps,r.frame,r.kind),r.error);
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const row=fixture.find(f=>f.count===99);
  const project={id:'marker-fixture',name:'marker fixture',version:1,width:1280,height:720,fps:row.fps,
                 tracks:[{id:'v1',name:'video',type:'visual'}],assets:[],clips:[],
                 markers:Array.from({length:row.count},(_,i)=>({id:'mark'+i,name:'authored '+i,time:row.frame/row.fps}))};
  const post=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
      body:JSON.stringify(project)});
  assert.ok(post.ok,await post.text());
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),project.id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='marker fixture');
  await p.click('#sequence-marks');
  await p.waitForFunction(()=>document.querySelectorAll('.mark-row').length===99);
  async function add(name){
   await p.$eval('#mark-name',(el,text)=>el.value=text,name);
   await p.$eval('#mark-new',el=>el.requestSubmit());
  }
  await add('New browser label');
  await p.waitForFunction(()=>document.querySelectorAll('.mark-row').length===100);
  await add('Blocked over cap');
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('100'));
  assert.equal(await p.$$eval('.mark-row',x=>x.length),100);
  await p.click('#marks-close');
  await p.evaluate(()=>document.activeElement?.blur());
  await p.keyboard.press('ArrowRight');
  await p.waitForFunction(()=>document.querySelector('#playhead-time').textContent.endsWith(':01'));
  await p.click('#sequence-marks');
  const button='[data-marker-id="mark0"] button:nth-of-type(2)';
  await p.click(button);
  await p.waitForFunction(()=>document.querySelector('[data-marker-id="mark0"] button').textContent.endsWith(':01'));
  await p.click(button); // same frame: no additional edit, marker remains exact
  await p.click('#marks-close');
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await save;
  const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects',project.id+'.cutstudio.json')));
  assert.equal(saved.markers.length,100);
  assert.deepEqual(saved.markers.slice(0,99),[{...project.markers[0],time:1/row.fps},...project.markers.slice(1)]);
  assert.equal(saved.markers.at(-1).time,row.frame/row.fps);
  assert.equal(saved.markers.at(-1).name,'New browser label');
  assert.deepEqual(c.errors,[]);
  console.log('PASS shared marker placement fixtures plus actual Chrome same-frame creation, author label, existing marker move at capacity and native 100-marker save cap');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
