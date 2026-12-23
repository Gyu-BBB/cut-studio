const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const legacy=JSON.parse(fs.readFileSync(path.join(__dirname,'legacy_title_migration_fixture.json')));
const fixtures=[legacy,{...legacy,clips:[{...legacy.clips[0],opacity:2}]},{...legacy,version:99}];
(async()=>{
 const c=await launch(),p=c.page;
 try{
  fs.chmodSync(path.join(c.store,'projects'),0o700);
  const original=path.join(c.store,'projects',legacy.id+'.cutstudio.json');
  const originalBytes=Buffer.from(JSON.stringify(legacy));fs.writeFileSync(original,originalBytes);
  const paths=fixtures.map((d,i)=>{const file=path.join(c.store,'legacy-'+i+'.cutstudio.json');fs.writeFileSync(file,JSON.stringify(d));return file;});
  const db=()=>Object.fromEntries(fs.readdirSync(path.join(c.store,'projects')).sort().map(f=>[f,fs.readFileSync(path.join(c.store,'projects',f),'utf8')]));
  const before=db(),media=fs.readdirSync(path.join(c.store,'media')).sort();
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const downloads=path.join(c.store,'diagnostics');fs.mkdirSync(downloads);
  const cdp=await p.browser().target().createCDPSession();
  await cdp.send('Browser.setDownloadBehavior',{behavior:'allowAndName',downloadPath:downloads,eventsEnabled:true});
  async function download(){
   let guid,complete;
   const begin=e=>{if(e.suggestedFilename==='cut-studio-migration-summary.json')guid=e.guid;};
   const progress=e=>{if(e.guid===guid)complete=e.state;};
   cdp.on('Browser.downloadWillBegin',begin);cdp.on('Browser.downloadProgress',progress);
   try{
    await p.focus('#project-migration-download');await p.keyboard.press('Enter');
    for(let i=0;i<300&&complete!=='completed';i++)await new Promise(r=>setTimeout(r,50));
    assert.equal(complete,'completed');
    const file=path.join(downloads,guid),body=JSON.parse(fs.readFileSync(file,'utf8'));fs.unlinkSync(file);return body;
   }finally{cdp.off('Browser.downloadWillBegin',begin);cdp.off('Browser.downloadProgress',progress);}
  }
  async function upload(file){
   await (await p.$('#project-migration-input')).uploadFile(file);
   await p.waitForFunction(()=>document.querySelector('#project-migration-overlay').open&&!document.querySelector('#project-migration-close').disabled);
  }
  await p.click('#project-open');
  const native=[];
  for(const file of paths){
   await upload(file);native.push(await download());await p.click('#project-migration-close');
  }
  assert.deepEqual(db(),before);
  const sdk=JSON.parse(execFileSync(py,['-B','-m','qa.test_mcp_project_migration_summary','--browser',c.store],
   {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:30000}));
  assert.deepEqual(sdk,native);assert.deepEqual(db(),before);
  assert.deepEqual(fs.readdirSync(path.join(c.store,'media')).sort(),media);
  // Native user action only: verify the exact known old title visually after
  // migration copy. The MCP never invokes a write or creates any project.
  await upload(paths[0]);await p.click('#project-migration-copy');
  await p.waitForFunction(()=>!document.querySelector('#open-overlay').open&&document.querySelector('#project-name').value==='Legacy 0.2 Fixture');
  await p.waitForFunction(()=>{
   const el=document.querySelector('#viewer-canvas'),ctx=el.getContext('2d');
   const d=ctx.getImageData(0,0,el.width,el.height).data;
   let white=0;for(let i=0;i<d.length;i+=4)if(d[i]>220&&d[i+1]>220&&d[i+2]>220)white++;
   return white>500;
  });
  const copies=Object.keys(db()).filter(f=>!Object.hasOwn(before,f));assert.equal(copies.length,1);
  const copied=JSON.parse(fs.readFileSync(path.join(c.store,'projects',copies[0])));
  for(const [k,value] of Object.entries(legacy.clips[0]))assert.deepEqual(copied.clips[0][k],value);
  assert.deepEqual(fs.readFileSync(original),originalBytes);
  await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='Legacy 0.2 Fixture');
  assert.equal(await p.$eval('.tl-clip .tl-clip-label',e=>e.textContent),'Legacy edit');
  assert.deepEqual(c.errors,[]);
  console.log('PRJ-06 actual native redacted downloads and MCP counts match three snapshots; old title visual preview/save/reopen verified, source untouched.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
