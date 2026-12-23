const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
(async()=>{
 const c=await launch(),p=c.page;
 try{
  fs.chmodSync(path.join(c.store,'projects'),0o700);
  async function post(route,body,file){
   const res=await fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local',
     'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},
     body:file?body:JSON.stringify(body)});
   assert.ok(res.ok,await res.clone().text());return res.json();
  }
  const assets=[];
  for(const [color,hz] of [['red',431],['blue',719]]){
   const file=path.join(c.store,color+'.mp4');
   execFileSync(ff,['-v','error','-f','lavfi','-i','color='+color+':s=320x180:r=30:d=0.2','-f','lavfi','-i',
     'sine=frequency='+hz+':sample_rate=48000:duration=0.2','-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-c:a','aac',file]);
   assets.push((await post('assets',fs.readFileSync(file),color+'.mp4')).asset);
  }
  const id='audit-native-qa',name='Audit Native QA',tracks=[{id:'v',name:'Video',type:'visual'},{id:'t',name:'Title',type:'visual'}];
  await post('save',{version:1,id,name,width:1280,height:720,fps:30,assets,tracks,
    clips:[{id:'v1',kind:'video',trackId:'v',assetId:assets[0].id,start:0,duration:.2,sourceIn:0},
           {id:'v2',kind:'video',trackId:'v',assetId:assets[1].id,start:.2,duration:.2,sourceIn:0},
           {id:'title',kind:'text',trackId:'t',text:'Synthetic title',fontSize:48,color:'#ffffff',start:.1,duration:.2,sourceIn:0}]});
  const origin=path.join(c.store,'projects',id+'.cutstudio.json'),original=fs.readFileSync(origin);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},name);
  async function render(){
   const old=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==old;},{timeout:30000},old);
   const file=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   return [execFileSync(ff,['-v','error','-i',file,'-vf','format=rgb24','-an','-f','framemd5','-']),
     execFileSync(ff,['-v','error','-i',file,'-vn','-f','s16le','-'])];
  }
  const output=await render();
  const da=await p.createCDPSession();await da.send('Page.setDownloadBehavior',{behavior:'allow',downloadPath:c.store});
  await p.click('#project-open');await p.waitForSelector('#open-overlay[open]');
  const packaging=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/package/export',{timeout:10000});
  await p.$eval('#project-package-export',e=>e.click());
  assert.equal((await packaging).status(),200);
  const bundle=path.join(c.store,'Cut Studio 프로젝트.zip');
  for(let i=0;i<100&&!fs.existsSync(bundle);i++)await new Promise(r=>setTimeout(r,100));
  assert.ok(fs.existsSync(bundle));
  const bytes=fs.readFileSync(bundle);
  const before=fs.readdirSync(path.join(c.store,'projects')).sort();
  await (await p.$('#project-package-input')).uploadFile(bundle);
  await p.waitForFunction(()=>!document.querySelector('#open-overlay').open);
  const newFile=fs.readdirSync(path.join(c.store,'projects')).find(n=>!before.includes(n));assert.ok(newFile);
  const copiedPath=path.join(c.store,'projects',newFile),copied=fs.readFileSync(copiedPath);
  const copy=JSON.parse(copied);assert.notEqual(copy.id,id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},name);
  assert.equal(await p.evaluate(()=>localStorage.getItem('cutStudioLast')),copy.id);
  const decoded=await render();
  assert.deepEqual(decoded,output);
  assert.equal(output[0].toString().split('\n').filter(line=>line.trim()&&!line.startsWith('#')).length,12);
  const inventory=()=>['projects','media'].map(d=>fs.readdirSync(path.join(c.store,d)).sort());
  const files=inventory();
  const report=JSON.parse(execFileSync(py,['-B','-m','qa.test_mcp_package_roundtrip_audit',c.store,bundle,origin,copiedPath],
    {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:30000}));
  assert.equal(report.sourceCount,2);assert.equal(report.trackCount,2);assert.equal(report.clipCount,3);
  assert.equal(report.allStructuralChecksPassed,true,JSON.stringify(report));
  assert.equal(report.decodedOutputVerified,false); // Runtime audit not a decoder.
  assert.deepEqual(inventory(),files);assert.deepEqual(fs.readFileSync(bundle),bytes);
  assert.deepEqual(fs.readFileSync(origin),original);assert.deepEqual(fs.readFileSync(copiedPath),copied);
  assert.deepEqual(c.errors,[]);
  console.log('QA-01 actual Mac native package picker export/import/reopen, 2 sources, 3 clips, exact decoded RGB/PCM parity; structural SDK audit matched, no media extraction by SDK.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
