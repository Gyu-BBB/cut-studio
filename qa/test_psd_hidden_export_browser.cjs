'use strict';
// Explicit actual Chrome acceptance, only during a quiet isolated QA slot.
// No ffmpeg/render, user source files, Adobe host, or live app.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {createHash}=require('node:crypto'),{launch}=require('./test_audio_meter_browser.cjs');
const wait=ms=>new Promise(r=>setTimeout(r,ms));
const sha=f=>createHash('sha256').update(fs.readFileSync(f)).digest('hex');
const W=1280,H=720,ID='synthetic-hidden-psd';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 assert.equal(process.env.CUT_STUDIO_QA_HIDDEN_PSD_ACCEPT,'1');
 const py=process.env.CUT_STUDIO_MCP_PYTHON;
 assert.ok(py,'Existing MCP SDK Python path required for the independent raw PSD fixture parser.');
 const c=await launch({isolatedServerTemp:true}),p=c.page;
 const fixtureRunner=(...args)=>cp.execFileSync(py,['-B',path.join(__dirname,'psd_hidden_browser_fixture.py'),...args],
    {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:20000,maxBuffer:65536});
 try{
  const fixtures=path.join(c.store,'hidden-fixtures');fs.mkdirSync(fixtures,{mode:0o700});
  fixtureRunner('--create',fixtures);
  const post=(route,d,name)=>fetch(c.info+route,{method:'POST',
    headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
    body:name?d:JSON.stringify(d)});
  const assets=[];
  for(let i=0;i<3;i++){
   const name='fixture-'+i+'.png';
   const r=await post('api/assets',fs.readFileSync(path.join(fixtures,name)),name);
   assert.equal(r.status,201);assets.push((await r.json()).asset);
  }
  const tracks=['Red lower','Green middle','Blue hidden'].map((name,i)=>({id:'v'+i,name,type:'visual',muted:i===2}));
  const doc={version:1,id:ID,name:'Synthetic hidden raster PSD',width:W,height:H,fps:30,assets,tracks,
    clips:tracks.map((t,i)=>({id:'c'+i,assetId:assets[i].id,trackId:t.id,kind:'image',start:0,duration:1,
      x:([600,640,680][i]+80)/W,y:.5,scale:.125,opacity:[1,1,.75][i]}))};
  const saved=await post('api/save',doc);assert.ok(saved.ok,await saved.clone().text());
  const projectFile=path.join(c.store,'projects',ID+'.cutstudio.json');
  const sources=assets.flatMap(a=>['png','json'].map(ext=>path.join(c.store,'media',a.id+'.'+ext)));
  const pinned=[projectFile,...sources],hashes=pinned.map(sha);
  const assertUnchanged=()=>assert.deepEqual(pinned.map(sha),hashes);
  await p.setViewport({width:1920,height:1080});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const reopen=async()=>{
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),ID);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(name=>document.querySelector('#project-name').value===name&&
      document.querySelectorAll('.tl-clip[data-kind=image]').length===3,{},doc.name);
   await p.waitForSelector('#psd-hidden-export',{visible:true});
  };
  await reopen();
  // The common browser helper auto-accepts dialogs; remove that listener
  // only on this isolated page and assert the real native confirm content.
  p.removeAllListeners('dialog');
  let pending=null;const unexpected=[];
  p.on('dialog',async dialog=>{
   const q=pending;pending=null;
   if(!q){unexpected.push(dialog.type());await dialog.dismiss();return;}
   try{
    assert.equal(dialog.type(),'confirm');assert.match(dialog.message(),q.warning);
    if(q.accept)await dialog.accept();else await dialog.dismiss();
    q.resolve();
   }catch(error){await dialog.dismiss().catch(()=>{});q.reject(error);}
  });
  const confirmClick=async(accept,warning)=>{
   assert.equal(pending,null);
   let timer;
   const shown=new Promise((resolve,reject)=>{
    timer=setTimeout(()=>{pending=null;reject(Error('Hidden PSD confirmation not displayed'));},5000);
    pending={accept,warning,resolve:()=>{clearTimeout(timer);resolve();},reject:e=>{clearTimeout(timer);reject(e);}};
   });
   await Promise.all([p.click('#psd-hidden-export'),shown]);
  };
  const cdp=await p.createCDPSession(),calls=[];
  p.on('request',r=>{
   const route=new URL(r.url()).pathname;
   if(route==='/api/psd/export-layers'||route==='/api/psd/export-hidden-layers')calls.push(route);
  });
  const outputDir=async tag=>{
   const directory=path.join(c.store,tag);fs.mkdirSync(directory,{mode:0o700});
   await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:directory});
   return directory;
  };
  const complete=async (directory,name)=>{
   const f=path.join(directory,name);
   for(let i=0;i<160;i++){
    if(fs.existsSync(f)&&!fs.readdirSync(directory).some(n=>n.endsWith('.crdownload'))){
     assert.deepEqual(fs.readdirSync(directory),[name]);return f;
    }
    await wait(50);
   }
   throw Error('Expected PSD download not produced: '+name);
  };
  const cancelDir=await outputDir('hidden-cancel');
  await p.select('#ui-language','ko');
  await p.waitForFunction(()=>document.querySelector('#psd-hidden-export').textContent.includes('숨긴 레이어'));
  await confirmClick(false,/숨긴 픽셀.*복구/);
  await wait(300);
  assert.deepEqual(fs.readdirSync(cancelDir),[]);assert.deepEqual(calls,[]);assertUnchanged();
  // The default actual UI remains visible-only.
  const ordinaryDir=await outputDir('ordinary-psd');
  const ordinaryResponse=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/psd/export-layers',{timeout:10000});
  await p.click('#psd-layered-export');const ordinaryStatus=await ordinaryResponse;assert.ok(ordinaryStatus.ok());
  const ordinary=await complete(ordinaryDir,'cut-studio-layers.psd');
  assert.deepEqual(calls,['/api/psd/export-layers']);assertUnchanged();
  // English actual warning and explicit hidden confirmation.
  await p.select('#ui-language','en');
  await p.waitForFunction(()=>document.querySelector('#psd-hidden-export').textContent==='PSD including hidden layer');
  const hiddenDir=await outputDir('explicit-hidden-psd');
  const hiddenResponse=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/psd/export-hidden-layers',{timeout:10000});
  await confirmClick(true,/Hidden pixels.*recoverable.*redacted/);
  const hiddenStatus=await hiddenResponse;if(!hiddenStatus.ok())throw Error('Hidden PSD HTTP '+hiddenStatus.status());
  const hidden=await complete(hiddenDir,'cut-studio-includes-hidden-layers.psd');
  assert.deepEqual(calls,['/api/psd/export-layers','/api/psd/export-hidden-layers']);assertUnchanged();
  const proof=JSON.parse(fixtureRunner('--compare',ordinary,hidden));
  assert.deepEqual(proof,{visibleRecords:2,hiddenPreservedRecords:3,hiddenFlag:2,hiddenOpacity:191,
     hiddenPixels:14400,compositePixelsExact:921600,blueExcluded:true});
  const results=[ordinary,hidden].map(sha);
  await reopen();assertUnchanged();
  assert.equal(JSON.parse(fs.readFileSync(projectFile)).tracks.find(t=>t.id==='v2').muted,true);
  assert.deepEqual([ordinary,hidden].map(sha),results);
  // Known fractional-opacity Canvas mismatch must refuse even before any
  // output. Separate synthetic saved project; never change the original.
  const fractional=structuredClone(doc);fractional.id=ID+'-fractional';fractional.name='Fractional opacity refusal';fractional.clips[1].opacity=.5;
  const savedFractional=await post('api/save',fractional);assert.ok(savedFractional.ok,await savedFractional.clone().text());
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),fractional.id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},fractional.name);
  await p.select('#ui-language','en');
  const rejectDir=await outputDir('fractional-refusal');
  const refused=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/psd/export-hidden-layers',{timeout:10000});
  await confirmClick(true,/Hidden pixels.*recoverable.*redacted/);
  const refusal=await refused;
  assert.equal(refusal.status(),400);
  assert.match((await refusal.json()).error,/two fully opaque/);
  await wait(300);assert.deepEqual(fs.readdirSync(rejectDir),[]);
  assertUnchanged();
  assert.deepEqual(unexpected,[]);assert.deepEqual(c.errors,[]);
  console.log('Native Chrome hidden PSD acceptance:',JSON.stringify({...proof,fractionalRefused:true}),
      'KO cancelled (no request/download), EN confirmed; reopened project and exact sources unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
