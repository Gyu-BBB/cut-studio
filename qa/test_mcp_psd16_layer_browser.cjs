'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const run=(...args)=>execFileSync(py,['-B','qa/test_mcp_psd16_layer.py',...args],
  {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:75000});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  for(const d of ['projects','media'])fs.chmodSync(path.join(c.store,d),0o700);
  const staged=path.join(c.store,'mcp-media-import'),out=path.join(c.store,'mcp-render-output');
  for(const d of [staged,out])fs.mkdirSync(d,{mode:0o700});
  const downloads=fs.mkdtempSync(path.join(c.store,'rgb16-proof-'));
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  const post=(route,body)=>fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(body)});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  for(const [kind,token] of [['srgb','4'],['display_p3','5']]){
   const source=path.join(staged,token.repeat(32)+'.psd');
   run('--fixture',source,kind);
   const receipt=JSON.parse(run(c.store,kind));
   const id='native-psd16-'+kind;
   assert.ok((await post('save',{id,name:id,version:1,width:1280,height:720,fps:30,assets:[],clips:[],
    tracks:[{id:'blank',type:'visual',name:'Blank'}]})).ok);
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
   await p.waitForSelector('#psd-rgb16-copy-button:not([disabled])');
   await (await p.$('#psd-rgb16-copy-input')).uploadFile(source);
   await p.waitForSelector('.psd-import-report[open]');
   await p.click('.psd-import-report[open] .psd-report-actions button:last-child');
   await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind=image]').length===2,{timeout:12000});
   const save=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');assert.equal((await save).status(),200);
   const project=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
   const hidden=project.tracks.find(t=>t.name==='private upper');
   assert.equal(hidden.muted,true);
   const clip=project.clips.find(c=>c.trackId===hidden.id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id="'+clip.id+'"]');
   await p.$eval('.tl-clip[data-clip-id="'+clip.id+'"]',e=>e.focus());await p.keyboard.press('Enter');
   for(const f of fs.readdirSync(downloads))if(f.endsWith('.png'))fs.unlinkSync(path.join(downloads,f));
   const response=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/psd/rgb16-layer-proof');
   await p.click('#psd-rgb16-layer-proof');assert.equal((await response).status(),200);
   let native;
   for(let i=0;i<120&&!native;i++){
    const name=fs.readdirSync(downloads).find(f=>f.endsWith('.png'));
    if(name)native=path.join(downloads,name);else await sleep(50);
   }
   assert.ok(native,'Native RGB16 proof was not downloaded');
   run('--png',native,kind);
   assert.deepEqual(fs.readFileSync(native),fs.readFileSync(path.join(out,receipt.outputId+'.png')));
  }
  assert.deepEqual(c.errors,[]);
  console.log('XCH-17: Mac native RGB16 copy save/reopen + original hidden layer proof exports equal SDK PNG bytes for Apple sRGB and Display P3; all RGBA16/profile/metadata exact.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
