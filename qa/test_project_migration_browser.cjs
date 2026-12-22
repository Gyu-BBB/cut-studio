const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch();
 try{
  const p=c.page;await p.goto(c.info,{waitUntil:'networkidle0'});
  // 0.2's native validate() persisted v1 tracks and all baseline clip geometry fields;
  // markers, exportRange, mask feathers, media bin and newer defaults did not exist.
  const legacy={version:1,id:'legacy-fixture-02',name:'Legacy 0.2 Fixture',width:1280,height:720,fps:24,
     tracks:[{id:'v1',name:'Graphics',type:'visual',muted:false,locked:false,syncRipple:false}],
     assets:[],
     clips:[{id:'t1',trackId:'v1',kind:'text',text:'Legacy edit',fontSize:84,color:'#ffffff',start:0,duration:2,sourceIn:0,
        x:.55,y:.42,scale:1,opacity:1,rotation:0,volume:1,brightness:0,cropLeft:0,cropRight:0,cropTop:0,cropBottom:0,
        maskShape:'none',maskX:.5,maskY:.5,maskWidth:.7,maskHeight:.7,contrast:1,saturation:1,
        fadeIn:0,fadeOut:0,audioFadeIn:0,audioFadeOut:0,endX:null,endY:null}]};
  const original=path.join(c.store,'projects',legacy.id+'.cutstudio.json');
  const bytes=Buffer.from(JSON.stringify(legacy,null,2)+'\n');fs.writeFileSync(original,bytes);
  const missing=path.join(c.store,'missing.cutstudio.json');fs.writeFileSync(missing,JSON.stringify({...legacy,assets:[{id:'not-installed',name:'Missing Test.mxf'}]}));
  const unknown=path.join(c.store,'future.cutstudio.json');fs.writeFileSync(unknown,JSON.stringify({...legacy,version:99}));
  const upload=async file=>{
    await (await p.$('#project-migration-input')).uploadFile(file);
    await p.waitForFunction(()=>document.querySelector('#project-migration-overlay').open&&!document.querySelector('#project-migration-close').disabled);
  };
  const files=()=>fs.readdirSync(path.join(c.store,'projects')).sort();
  const before=files();
  await p.click('#project-open'); await upload(missing);
  assert.ok((await p.$eval('#project-migration-report',e=>e.textContent)).includes('Missing Test.mxf'));
  assert.ok(await p.$eval('#project-migration-copy',e=>e.disabled));assert.deepEqual(files(),before);
  await p.click('#project-migration-close');await upload(unknown);
  assert.ok((await p.$eval('#project-migration-summary',e=>e.textContent)).includes('99'));
  assert.ok(await p.$eval('#project-migration-copy',e=>e.disabled));
  await p.click('#project-migration-close');
  const post=(method,data,rev)=>fetch(c.info+'api/project-migration/'+method,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json',...(rev?{'X-Cut-Revision':rev}:{})},body:data});
  const check=await (await post('check',bytes)).json();assert.equal(check.canCopy,true,JSON.stringify(check));
  const added=await (await post('check',JSON.stringify({...legacy,newProperty:4}))).json();assert.equal(added.canCopy,false);
  assert.ok(added.issues.some(i=>i.name==='newProperty'));
  const stale=await post('copy',Buffer.concat([bytes,Buffer.from(' ')]),check.revision);assert.equal(stale.status,409);
  assert.deepEqual(files(),before);
  await upload(original);
  assert.ok((await p.$eval('#project-migration-report',e=>e.textContent)).includes('마커'));
  assert.ok(!(await p.$eval('#project-migration-copy',e=>e.disabled)));
  await p.click('#project-migration-copy');await p.waitForFunction(()=>!document.querySelector('#open-overlay').open&&document.querySelector('#project-name').value==='Legacy 0.2 Fixture');
  const copyName=files().find(n=>!before.includes(n));assert.ok(copyName);
  let copy=JSON.parse(fs.readFileSync(path.join(c.store,'projects',copyName)));
  assert.notEqual(copy.id,legacy.id);assert.deepEqual(copy.exportRange,{});assert.deepEqual(copy.markers,[]);
  for(const [k,v] of Object.entries(legacy.clips[0]))assert.deepEqual(copy.clips[0][k],v,k);
  await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='Legacy 0.2 Fixture');
  assert.equal(await p.$eval('.tl-clip .tl-clip-label',e=>e.textContent),'Legacy edit');
  assert.ok(fs.readFileSync(original).equals(bytes));assert.deepEqual(c.errors,[]);
  console.log('PRJ-06 Mac Chrome: 0.2 v1 authored values, missing/unknown preflight, exact revision, new save/reopen, original bytes unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
