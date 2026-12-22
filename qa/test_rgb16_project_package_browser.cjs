'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const py=(code,...args)=>execFileSync('python3',['-c',code,...args],{maxBuffer:25*1024**2});
async function download(page,dir,file,selector){
 const c=await page.createCDPSession();
 await c.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
 await page.$eval(selector,b=>b.click());
 for(let i=0;i<140&&!fs.existsSync(path.join(dir,file));i++)await sleep(50);
 return path.join(dir,file);
}
function jsonZip(file){
 return JSON.parse(py('import json,sys,zipfile\nz=zipfile.ZipFile(sys.argv[1]); print(z.read("manifest.json").decode())',file));
}
function request(c,endpoint,body,zip=false){
 return fetch(c.info+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':zip?'application/zip':'application/json'},
  body:zip?body:JSON.stringify(body)});
}
(async()=>{
 const a=await launch(),b=await launch();
 try{
  const {page:p}=a,{page:dest}=b,name='Portable RGB16 original';
  const original=path.join(a.store,'original.psd'),other=path.join(a.store,'other.psd');
  execFileSync('python3',['qa/psd_rgb16_chart.py',original]);
  py("import sys; from qa import psd_rgb16_chart as c; c.TOP=(45535,270,1000,32768); c.make(sys.argv[1])",other);
  const bytes=fs.readFileSync(original);
  await p.goto(a.info,{waitUntil:'networkidle0'});
  await p.click('#project-new');await p.type('#new-project-form [name=name]',name);
  await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===0);
  await (await p.$('#psd-rgb16-copy-input')).uploadFile(original);
  await p.waitForSelector('.psd-import-report[open]');
  await p.$eval('.psd-report-actions button:last-child',n=>n.focus());await p.keyboard.press('Enter');
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===3);
  const saving=p.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/save'));
  await p.click('#project-save');assert.equal((await saving).status(),200);
  await p.click('#project-open');await p.waitForSelector('#open-overlay[open]');
  const ordinary=await download(p,a.store,'Cut Studio 프로젝트.zip','#project-package-export');
  assert.equal(jsonZip(ordinary).version,1);
  assert.ok(!jsonZip(ordinary).rgb16Source);
  assert.ok(!fs.readFileSync(ordinary).includes(Buffer.from('source/original-rgb16.psd')));
  await p.waitForFunction(()=>!document.querySelector('#project-package-export-rgb16').disabled);
  const bundle=await download(p,a.store,'Cut Studio RGB16 원본.zip','#project-package-export-rgb16');
  const manifest=jsonZip(bundle);
  assert.equal(manifest.version,2);assert.equal(manifest.rgb16Source.file,'source/original-rgb16.psd');
  const member=py('import sys,zipfile; sys.stdout.buffer.write(zipfile.ZipFile(sys.argv[1]).read("source/original-rgb16.psd"))',bundle);
  assert.deepEqual(member,bytes);
  const wrong=path.join(a.store,'wrong.zip');
  py(`import json,sys,zipfile,hashlib
with zipfile.ZipFile(sys.argv[1]) as inp, zipfile.ZipFile(sys.argv[3],'w') as out:
  m=json.loads(inp.read('manifest.json'))
  p=m['rgb16Source']['file']
  raw=open(sys.argv[2],'rb').read()
  m['rgb16Source']['sha256']=hashlib.sha256(raw).hexdigest()
  for name in inp.namelist():
    out.writestr(name,json.dumps(m) if name=='manifest.json' else raw if name==p else inp.read(name))
`,bundle,other,wrong);
  await dest.goto(b.info,{waitUntil:'networkidle0'});
  const baseline=()=>['media','projects','psd-rgb16-sources'].map(d=>{
   const f=path.join(b.store,d);return fs.existsSync(f)?fs.readdirSync(f).sort():[];
  });
  const before=baseline();
  const refused=await request(b,'api/package/import',fs.readFileSync(wrong),true);
  assert.equal(refused.status,400);assert.deepEqual(baseline(),before);
  await dest.click('#project-open');await (await dest.$('#project-package-input')).uploadFile(bundle);
  await dest.waitForFunction(name=>!document.querySelector('#open-overlay').open&&document.querySelector('#project-name').value===name,{},name);
  const projectFile=fs.readdirSync(path.join(b.store,'projects')).find(x=>x.endsWith('.cutstudio.json'));
  const restored=JSON.parse(fs.readFileSync(path.join(b.store,'projects',projectFile)));
  assert.notEqual(restored.id,manifest.project.id);
  assert.ok(restored.assets.every((m,i)=>m.id!==manifest.media[i].id));
  assert.deepEqual(restored.tracks.map(t=>[t.name,t.muted]),manifest.project.tracks.map(t=>[t.name,t.muted]));
  assert.deepEqual(restored.clips.map(t=>[t.start,t.opacity,t.duration]),manifest.project.clips.map(t=>[t.start,t.opacity,t.duration]));
  await dest.reload({waitUntil:'networkidle0'});
  await dest.waitForFunction(name=>document.querySelector('#project-name').value===name&&document.querySelectorAll('.tl-clip').length===3,{},name);
  const retrieved=await download(dest,b.store,'cut-studio-original-rgb16.psd','#psd-rgb16-source-button');
  assert.deepEqual(fs.readFileSync(retrieved),bytes);
  const edited={...restored,clips:restored.clips.map((s,i)=>i?s:{...s,opacity:.4})};
  assert.equal((await request(b,'api/package/export-rgb16',edited)).status,400);
  assert.equal((await request(b,'api/psd/rgb16-source',edited)).status,422);
  assert.deepEqual(a.errors,[]);assert.deepEqual(b.errors,[]);
  console.log('Actual Mac Chrome: local unedited 16-bit PSD carried by explicit v2 ZIP; ordinary ZIP omits it; independent store remapped IDs and recovered original bytes; mismatch/edited state refused.');
 }finally{await Promise.all([a.cleanup(),b.cleanup()]);}
})().then(()=>{
 // The serial runner owns this process; by now the cleanup in finally has
 // completed. Do not wait indefinitely on idle HTTP client handles.
 if(process.env.CUT_STUDIO_QA_NATIVE_SERIAL==='1')process.exit(0);
}).catch(e=>{console.error(e);process.exitCode=1;});
