const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const a=await launch(),b=await launch();
 try{
  const {page:p}=a;await p.goto(a.info,{waitUntil:'networkidle0'});
  await p.click('#project-new'); await p.type('#new-project-form [name=name]','Portable fixture');
  await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');
  const f=path.join(a.store,'portable-source.mp4');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=red:s=320x180:r=30:d=1','-f','lavfi','-i','sine=frequency=719:sample_rate=48000:duration=1','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',f]);
  await (await p.$('#media-input')).uploadFile(f);
  await p.waitForSelector('.asset-card .asset-add');
  await p.$eval('.asset-card .asset-add',e=>e.click());
  await p.waitForSelector('.tl-clip[data-kind=video]');
  const saving=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');assert.equal((await saving).status(),200);await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  const aSaved=fs.readdirSync(path.join(a.store,'projects')).map(n=>JSON.parse(fs.readFileSync(path.join(a.store,'projects',n)))).find(x=>x.name==='Portable fixture');
  assert.ok(aSaved);
  for(const d of ['projects','media'])fs.chmodSync(path.join(a.store,d),0o700);
  const output=path.join(a.store,'mcp-package-output');fs.mkdirSync(output,{mode:0o700});
  const beforeByte=fs.readFileSync(path.join(a.store,'projects',aSaved.id+'.cutstudio.json'));
  const reply=JSON.parse(execFileSync(py,['-B','qa/test_mcp_project_package.py',a.store,aSaved.id],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:45000}));
  assert.equal(reply.published,true);
  assert.deepEqual(fs.readFileSync(path.join(a.store,'projects',aSaved.id+'.cutstudio.json')),beforeByte);
  assert.deepEqual(fs.readFileSync(path.join(a.store,'media',aSaved.assets[0].id+'.mp4')),fs.readFileSync(f));
  const names=fs.readdirSync(output);assert.equal(names.length,1);assert.match(names[0],/^[0-9a-f]{32}\.zip$/);
  const bundle=path.join(output,names[0]);assert.equal(fs.statSync(bundle).mode&0o777,0o600);
  const bytes=fs.readFileSync(bundle), bad=path.join(a.store,'bad.zip');
  execFileSync('python3',['-c',"import zipfile,sys; z=zipfile.ZipFile(sys.argv[1]); bad=zipfile.ZipFile(sys.argv[2],'w'); [bad.writestr(n,z.read(n)) for n in z.namelist()]; bad.writestr('../forbidden.txt','bad'); bad.close()",bundle,bad]);
  const {page:dest}=b; await dest.goto(b.info,{waitUntil:'networkidle0'});
  await dest.click('#project-open');
  const posts=async (name)=>fetch(b.info+'api/package/import',{method:'POST',headers:{'Content-Type':'application/zip','X-Cut-Studio':'local'},body:fs.readFileSync(name)});
  const list=()=>['projects','media'].map(d=>fs.readdirSync(path.join(b.store,d)).sort());
  const before=list();
  const response=await posts(bad);assert.equal(response.status,400);assert.deepEqual(list(),before);
  await (await dest.$('#project-package-input')).uploadFile(bundle);
  await dest.waitForFunction(()=>!document.querySelector('#open-overlay').open&&document.querySelector('#project-name').value==='Portable fixture');
  const restored=fs.readdirSync(path.join(b.store,'projects')).map(n=>JSON.parse(fs.readFileSync(path.join(b.store,'projects',n)))).find(x=>x.name==='Portable fixture');
  assert.ok(restored);assert.notEqual(restored.id,aSaved.id);assert.notEqual(restored.assets[0].id,aSaved.assets[0].id);
  assert.equal(restored.clips[0].assetId,restored.assets[0].id);
  assert.ok(fs.readFileSync(path.join(b.store,'media',restored.assets[0].id+'.mp4')).equals(fs.readFileSync(f)));
  const source=JSON.parse(execFileSync('python3',['-c',"import zipfile,json,sys; z=zipfile.ZipFile(sys.argv[1]); print(z.read('manifest.json').decode())",bundle]));
  assert.deepEqual(source.project.assets,[{id:aSaved.assets[0].id}]);assert.ok(!bytes.includes(Buffer.from(a.store)));
  await dest.reload({waitUntil:'networkidle0'});
  await dest.waitForFunction(()=>document.querySelector('#project-name').value==='Portable fixture'&&document.querySelectorAll('.tl-clip[data-kind=video]').length===1);
  assert.equal(await dest.evaluate(()=>localStorage.getItem('cutStudioLast')),restored.id);
  const render=async(store,page)=>{
   await page.click('#project-export');await page.waitForSelector('#export-link:not([hidden])',{timeout:30000});
   return path.join(store,'exports',await page.$eval('#export-link',e=>e.download));
  };
  const rendered=await render(b.store,dest), original=await render(a.store,p);
  const decode=file=>[
   execFileSync(ff,['-v','error','-i',file,'-vf','scale=4:4,format=rgb24','-an','-f','rawvideo','-']),
   execFileSync(ff,['-v','error','-i',file,'-vn','-f','s16le','-'])
  ];
  assert.deepEqual(decode(rendered),decode(original));
  const pix=execFileSync(ff,['-v','error','-i',rendered,'-vf','crop=2:2:640:360,format=rgb24','-frames:v','1','-f','rawvideo','-']);
  assert.ok(pix[0]>220&&pix[1]<20&&pix[2]<20);
  assert.ok(execFileSync(ff,['-v','error','-i',rendered,'-vn','-t','0.2','-f','s16le','-']).some(x=>x!==0));
  assert.deepEqual(a.errors,[]);assert.deepEqual(b.errors,[]);
  console.log('PRJ-05 MCP: two independent app media stores, verified archive contents/new identifiers, rejection atomicity, exact originals and actual video/audio render.');
 }finally{await Promise.all([a.cleanup(),b.cleanup()]);}
})().catch(e=>{console.error(e);process.exitCode=1});
