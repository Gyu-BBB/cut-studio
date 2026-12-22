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
  const loss=path.join(c.store,'loss.cutstudio.json');
  fs.writeFileSync(loss,JSON.stringify({...legacy,PrivateNamingField:'PrivateValue',
    clips:legacy.clips.map(x=>({...x,opacity:2}))}));
  const downloads=path.join(c.store,'diagnostics');fs.mkdirSync(downloads);
  const cdp=await p.browser().target().createCDPSession();
  await cdp.send('Browser.setDownloadBehavior',{behavior:'allowAndName',downloadPath:downloads,eventsEnabled:true});
  async function download(){
    assert.equal(await p.$eval('#project-migration-download',b=>b.disabled),false);
    let guid,complete;
    const begin=e=>{if(e.suggestedFilename==='cut-studio-migration-summary.json')guid=e.guid;};
    const progress=e=>{if(e.guid===guid)complete=e.state;};
    cdp.on('Browser.downloadWillBegin',begin);cdp.on('Browser.downloadProgress',progress);
    try{
      await p.focus('#project-migration-download');await p.keyboard.press('Enter');
      for(let i=0;i<100&&complete!=='completed';i++)await new Promise(r=>setTimeout(r,50));
      assert.equal(complete,'completed','explicit diagnostic download must finish');
      const file=path.join(downloads,guid),bytes=fs.readFileSync(file,'utf8');
      fs.unlinkSync(file);return bytes;
    }finally{cdp.off('Browser.downloadWillBegin',begin);cdp.off('Browser.downloadProgress',progress);}
  }
  const upload=async file=>{
    await (await p.$('#project-migration-input')).uploadFile(file);
    await p.waitForFunction(()=>document.querySelector('#project-migration-overlay').open&&!document.querySelector('#project-migration-close').disabled);
  };
  const files=()=>fs.readdirSync(path.join(c.store,'projects')).sort();
  const before=files();
  await p.click('#project-open'); await upload(missing);
  assert.ok((await p.$eval('#project-migration-report',e=>e.textContent)).includes('Missing Test.mxf'));
  assert.ok(await p.$eval('#project-migration-copy',e=>e.disabled));assert.deepEqual(files(),before);
  assert.match(await p.$eval('#project-migration-report',e=>e.textContent),/원본 미디어를 다시 연결해야/);
  assert.deepEqual(fs.readdirSync(downloads),[]);
  const missingReceipt=await download();
  assert.equal(JSON.parse(missingReceipt).counts.missingSources,1);
  assert.equal(JSON.parse(missingReceipt).authoredComparison,'not-run');
  assert.doesNotMatch(missingReceipt,/Missing Test|not-installed|legacy-fixture|revision/);
  await p.click('#project-migration-close');await upload(unknown);
  assert.ok((await p.$eval('#project-migration-summary',e=>e.textContent)).includes('99'));
  assert.ok(await p.$eval('#project-migration-copy',e=>e.disabled));
  await p.click('#project-migration-close');
  await upload(loss);
  const detail=await p.$eval('#project-migration-report',e=>e.textContent);
  assert.match(detail,/빠지는 편집 항목: PrivateNamingField/);
  assert.match(detail,/값이 바뀌는 편집 항목: clips\[1\]\.opacity/);
  const lossReceipt=await download();
  assert.deepEqual(JSON.parse(lossReceipt),{kind:'cut-studio-native-migration-summary',version:1,
    sourceFormat:1,targetFormat:1,canCopy:false,authoredComparison:'complete',
    counts:{missingSources:0,reportedBlockingIssues:2,omittedFields:1,changedFields:1,otherIssues:0},
    addedDefaults:['markers','exportRange']});
  assert.doesNotMatch(lossReceipt,/PrivateNamingField|PrivateValue|Legacy|opacity|revision|file:\/|\.cutstudio/);
  assert.ok(await p.$eval('#project-migration-copy',e=>e.disabled));
  assert.deepEqual(files(),before);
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
  const cleanReceipt=JSON.parse(await download());
  assert.equal(cleanReceipt.canCopy,true);
  assert.deepEqual(cleanReceipt.addedDefaults,['markers','exportRange']);
  assert.equal(cleanReceipt.counts.reportedBlockingIssues,0);
  assert.deepEqual(files(),before);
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
  console.log('PRJ-06 Mac Chrome: 0.2 v1 authored values, missing/unknown preflight, omitted/changed distinctions, opt-in redacted downloadable receipts, exact revision, new save/reopen, original bytes unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
