// Run in a disposable Cut Studio checkout with the pinned local Frei0r bundle.
const {launch}=require('./test_audio_meter_browser.cjs');
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3',repo=path.resolve(__dirname,'..');
const reg=path.join(repo,'.frei0r-invert0r-v1'),receipt=path.join(reg,'receipt.json');
const w=96,h=64,W=1280,H=720,at=2,fps=30;
const coords=[[620,360]], rawColors=[[210,26,75]];
const input=Buffer.alloc(w*h*3*12);
for(let i=0;i<12;i++)for(let px=0;px<w*h;px++)input.set([210-i*9,26+i*7,75+i*3],(i*w*h+px)*3);
const NEAR=(actual,ref,t)=>assert.ok(Math.abs(actual-ref)<=t,JSON.stringify({actual,ref,t}));
(async()=>{
 assert.ok(!fs.existsSync(reg),'Use disposable checkout without an active registration');
 assert.equal(process.env.CUT_STUDIO_FREI0R_REQUIRE_SEATBELT,'1');
 let built=false;
 const c=await launch(),p=c.page;
 try{
  const send=async(route,value,name)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
    body:name?value:JSON.stringify(value)});
   return {status:r.status,data:await r.json()};
  };
  const fixture=path.join(c.store,'source.mp4');
  execFileSync(ff,['-v','error','-f','rawvideo','-pix_fmt','rgb24','-s','96x64','-r','30','-i','pipe:0',
    '-f','lavfi','-i','aevalsrc=0.1*sin(2*PI*431*t)|0.1*sin(2*PI*777*t):s=48000:d=0.4',
    '-vf','scale=out_color_matrix=bt709,format=yuv420p,setsar=1,setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709',
    '-c:v','libx264','-threads','1','-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709:fullrange=off','-c:a','aac',fixture],{input});
  const original=fs.readFileSync(fixture);
  const frames=execFileSync(ff,['-v','error','-i',fixture,'-an','-vf','scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb24',
    '-threads','1','-f','rawvideo','pipe:1']);
  const reference=frame=>Array.from(frames.subarray(frame*w*h*3,frame*w*h*3+3));
  rawColors[0]=reference(1);
  const expected=[reference(2).map(ch=>255-ch)];
  const upload=await send('api/assets',original,'selection.mp4');assert.equal(upload.status,201);
  const beforeMedia=fs.readdirSync(path.join(c.store,'media')).sort();
  const asset=upload.data.asset,id='frei0r-still-timeline';
  const clip={id:'v',trackId:'v',assetId:asset.id,kind:'video',start:at/fps,sourceIn:2/fps,duration:5/fps,scale:.1};
  const project={version:1,id,name:id,width:W,height:H,fps,tracks:[{id:'v',name:'Video',type:'visual'}],
    clips:[clip],assets:[asset],exportRange:{in:at/fps,out:(at+5)/fps}};
  assert.ok((await send('api/save',project)).status<300);
  const disk=path.join(c.store,'projects',id+'.cutstudio.json'),get=()=>JSON.parse(fs.readFileSync(disk)).clips[0];
  const select=async()=>{
   await p.waitForSelector('.tl-clip[data-clip-id=v]');
   await p.focus('.tl-clip[data-clip-id=v]');await p.keyboard.press('Enter');
  };
  const seek=async frame=>{
   const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{
     const r=e.getBoundingClientRect(),zoom=Number(document.querySelector('#timeline-zoom').value);
     return [r.left+t*zoom,r.top+r.height/2];
   },frame/fps);
   await p.mouse.click(...xy);
  };
  const open=async()=>{
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
   await select();await seek(at);
  };
  const viewExpected=rgb=>p.waitForFunction((xy,color)=>{
   const d=document.querySelector('#viewer-canvas').getContext('2d').getImageData(...xy,1,1).data;
   return color.every((x,i)=>Math.abs(d[i]-x)<=7);
  },{timeout:5000},coords[0],rgb);
  await p.goto(c.info,{waitUntil:'networkidle0'});await open();await viewExpected(rawColors[0].slice(0,3));
  const toggle=()=>p.click('#frei0r-still-toggle');
  await toggle();
  await p.waitForFunction(()=>/적용하지 않았어요|No change was made/.test(document.querySelector('#frei0r-still-status').textContent));
  assert.equal(await p.$eval('#frei0r-still-toggle',e=>e.checked),false);
  assert.ok(!get().frei0rVideoInvert);
  execFileSync(py,['-B','frei0r_local.py','--register'],{cwd:repo});built=true;
  await toggle();await viewExpected(expected[0].slice(0,3));
  const preview=c.info+'api/frei0r-video/30/'+asset.id;
  const previewFull=Buffer.from(await (await fetch(preview)).arrayBuffer());
  const range=await fetch(preview,{headers:{Range:'bytes=9-38'}});
  assert.equal(range.status,206);assert.deepEqual(Buffer.from(await range.arrayBuffer()),previewFull.subarray(9,39));
  assert.equal((await fetch(c.info+'api/frei0r-video/25/'+asset.id)).status,422);
  await seek(at+3);await viewExpected(reference(5).map(ch=>255-ch));await seek(at);await viewExpected(expected[0]);
  await p.waitForFunction(()=>document.querySelector('#frei0r-still-toggle').checked,{timeout:5000});
  await toggle();await viewExpected(rawColors[0].slice(0,3));
  const baseline=(await send('api/render',project));assert.equal(baseline.status,202,JSON.stringify(baseline));
  async function readResult(token){
   for(let attempt=0;attempt<160;attempt++){
    const st=await (await fetch(c.info+'api/render/'+token)).json();
    if(st.state==='failed')throw Error(JSON.stringify(st));
    if(st.state==='complete')return st;
    await new Promise(r=>setTimeout(r,100));
   } throw Error('render timed out');
  }
  const baseResult=await readResult(baseline.data.id);
  assert.ok(baseResult.filename||baseResult.url,JSON.stringify(baseResult));
  await p.click('#undo');await viewExpected(expected[0].slice(0,3));
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await save;
  assert.equal(get().frei0rVideoInvert,true);assert.equal(get().assetId,asset.id);assert.equal(get().scale,.1);
  const bad=await send('api/save',{...project,clips:[{...clip,frei0rVideoInvert:true,lutId:'unsupported'}]});
  assert.equal(bad.status,400);assert.equal(get().frei0rVideoInvert,true);
  await open();await viewExpected(expected[0].slice(0,3));
  const exportFile=async button=>{
   const old=await p.$eval('#export-link',e=>e.getAttribute('href'));await p.click(button);
   await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old||document.querySelector('#project-status').dataset.state==='error';},{timeout:20000},old);
   const filename=await p.$eval('#export-link',n=>n.getAttribute('href'));
   assert.notEqual(filename,old,await p.$eval('#project-status',n=>n.textContent));
   return path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  };
  const mp4=await exportFile('#project-export');
  const pcm=file=>execFileSync(ff,['-v','error','-i',file,'-map','0:a:0','-c:a','pcm_f32le','-f','f32le','-']);
  assert.deepEqual(pcm(mp4),pcm(path.join(c.store,'exports',baseResult.filename||baseResult.url.split('/').pop())));
  const video=execFileSync(ff,['-v','error','-i',mp4,'-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],{maxBuffer:30*1024**2});
  assert.equal(video.length,(at+5)*W*H*4);
  for(let ix=0;ix<5;ix++)for(let ch=0;ch<3;ch++)NEAR(video[(((at+ix)*H+360)*W+620)*4+ch],255-reference(2+ix)[ch],7);
  assert.deepEqual(Buffer.from(await (await fetch(c.info.slice(0,-1)+asset.url)).arrayBuffer()),original);
  assert.deepEqual(fs.readdirSync(path.join(c.store,'media')).sort(),beforeMedia);
  // SDK starts from a separately saved original, never from the manually
  // modified project. The copied guard must survive actual native save/reopen.
  const sdkId='strict-mcp-origin';
  assert.ok((await send('api/save',{...project,id:sdkId,name:sdkId})).status<300);
  for(const folder of ['projects','media'])fs.chmodSync(path.join(c.store,folder),0o700);
  const sdk=JSON.parse(execFileSync(py,['-B','-m','qa.test_mcp_strict_frei0r_video_copy',c.store,sdkId,'v','v',asset.id],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:60000}));
  const sdkDisk=path.join(c.store,'projects',sdk.projectId+'.cutstudio.json');
  const pinned=require('node:crypto').createHash('sha256').update(original).digest('hex');
  const getSdk=()=>JSON.parse(fs.readFileSync(sdkDisk)).clips[0];
  const record={enabled:true,requiredSourceSha256:pinned};
  assert.deepEqual(getSdk().frei0rVideoInvert,record);
  assert.ok(!Object.hasOwn(getSdk(),'frei0rSeatbeltSourceSha256'));
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),sdk.projectId);
  const strictRequest=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/frei0r-video-strict/30/'+asset.id+'/'+pinned);
  await p.reload({waitUntil:'networkidle0'});await select();await seek(at);
  assert.ok((await strictRequest).ok());
  await viewExpected(expected[0].slice(0,3));
  const sdkSave=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await sdkSave;
  assert.deepEqual(getSdk().frei0rVideoInvert,record);
  const sdkMP4=await exportFile('#project-export');
  assert.deepEqual(pcm(sdkMP4),pcm(mp4));
  const sdkVideo=execFileSync(ff,['-v','error','-i',sdkMP4,'-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],{maxBuffer:30*1024**2});
  assert.deepEqual(sdkVideo,video);
  const strictUrl=c.info+'api/frei0r-video-strict/30/'+asset.id+'/'+pinned;
  assert.equal((await fetch(strictUrl)).status,200);
  assert.equal((await fetch(c.info+'api/frei0r-video-strict/30/'+asset.id+'/'+('0'.repeat(64)))).status,422);
  const beforeGuardExports=fs.readdirSync(path.join(c.store,'exports')).sort();
  const guarded=JSON.parse(fs.readFileSync(sdkDisk));
  guarded.clips[0].frei0rVideoInvert.requiredSourceSha256='0'.repeat(64);
  const deniedRender=await send('api/render',guarded);assert.equal(deniedRender.status,202);
  await assert.rejects(()=>readResult(deniedRender.data.id),/Frei0r/u);
  assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')).sort(),beforeGuardExports);
  const saveSdk=async()=>{
   const response=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');await response;
   return JSON.parse(fs.readFileSync(sdkDisk));
  };
  const persisted=doc=>{for(const c of doc.clips)assert.deepEqual(c.frei0rVideoInvert,record);};
  await select();await seek(at);
  // Disable then save: policy and exact source hash stay in one disabled record.
  await p.click('#frei0r-still-toggle');await viewExpected(rawColors[0].slice(0,3));
  const disabled=await saveSdk();
  assert.deepEqual(disabled.clips[0].frei0rVideoInvert,{...record,enabled:false});
  // Neither active nor disabled guarded records may be exported in lossy interchangeable form.
  for(const payload of [disabled,{...disabled,clips:[{...disabled.clips[0],frei0rVideoInvert:record}]}]){
   assert.equal((await send('api/package/export',payload)).status,400);
   assert.equal((await send('api/exchange/export',payload)).status,400);
  }
  await select();await p.click('#frei0r-still-toggle');await viewExpected(expected[0].slice(0,3));
  persisted(await saveSdk());
  await select();
  await p.evaluate(()=>{
   const b=[...document.querySelectorAll('#inspector button')].find(e=>e.textContent==='클립 복제');
   if(!b)throw Error('duplicate action missing');b.click();
  });
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
  persisted(await saveSdk());
  await p.click('#undo');await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===1);
  persisted(await saveSdk());
  await p.click('#redo');await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
  persisted(await saveSdk());
  await p.click('#undo');await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===1);
  persisted(await saveSdk());await select();await seek(at+2);
  await p.click('#split-clip');await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
  persisted(await saveSdk());
  await p.click('#undo');await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===1);
  persisted(await saveSdk());await select();
  await p.$eval('#inspector [data-clip-field=scale]',n=>{n.value='15';n.dispatchEvent(new Event('change',{bubbles:true}));});
  const edited=await saveSdk();persisted(edited);assert.equal(edited.clips[0].scale,.15);
  await p.click('#undo');persisted(await saveSdk());await select();await seek(at);
  await viewExpected(expected[0].slice(0,3));
  const malformed=JSON.parse(fs.readFileSync(sdkDisk));malformed.clips[0].frei0rVideoInvert={enabled:true};
  assert.equal((await send('api/save',malformed)).status,400);persisted(JSON.parse(fs.readFileSync(sdkDisk)));
  // A handcrafted portable archive with the guarded record must be refused before extraction.
  const archive=path.join(c.store,'guarded-portable.zip');
  execFileSync(py,['-B','-c',"import sys,json,zipfile; p=json.load(open(sys.argv[1])); a=p['assets'][0]; p['assets']=[{'id':a['id']}]; z=zipfile.ZipFile(sys.argv[2],'w'); z.writestr('manifest.json',json.dumps({'kind':'cut-studio-project-package','version':1,'project':p,'media':[{'id':a['id'],'name':a['name'],'file':'media/000.mp4'}]})); z.write(sys.argv[3],'media/000.mp4'); z.close()",sdkDisk,archive,fixture]);
  const inventory=()=>['projects','media'].map(d=>fs.readdirSync(path.join(c.store,d)).sort());
  const beforeImport=inventory();
  const deniedImport=await fetch(c.info+'api/package/import',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/zip'},body:fs.readFileSync(archive)});
  assert.equal(deniedImport.status,400);assert.deepEqual(inventory(),beforeImport);
  // Native migration copy uses native validation and may retain the whole record.
  const savedBytes=fs.readFileSync(sdkDisk);
  const reviewed=await send('api/project-migration/check',JSON.parse(savedBytes));assert.equal(reviewed.data.canCopy,true);
  // Hash approval refers to exact serialized bytes used above.
  const migrationBody=JSON.stringify(JSON.parse(savedBytes));
  const migrated=await fetch(c.info+'api/project-migration/copy',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json','X-Cut-Revision':reviewed.data.revision},body:migrationBody});
  assert.equal(migrated.status,201);persisted((await migrated.json()).project);
  await open();await viewExpected(expected[0].slice(0,3));
  const mediaFolder=path.join(c.store,'media');
  const entry=JSON.parse(fs.readFileSync(path.join(mediaFolder,asset.id+'.json')));
  const bytesPath=path.join(mediaFolder,entry.filename),originalStat=fs.statSync(bytesPath);
  const damaged=Buffer.from(original);damaged.fill(0,0,Math.min(4096,damaged.length));
  const temporarilyWrite=value=>{
   fs.writeFileSync(bytesPath,value);
   fs.utimesSync(bytesPath,originalStat.atime,originalStat.mtime);
  };
  await fetch(preview); // cache a fresh derivative after the alternate-rate test
  try{
   temporarilyWrite(damaged);
   assert.equal(fs.statSync(bytesPath).size,original.length);
   assert.ok(Math.abs(fs.statSync(bytesPath).mtimeMs-originalStat.mtimeMs)<1);
   const changed=await fetch(preview,{headers:{Range:'bytes=0-31'}});
   assert.equal(changed.status,422); // old cached bytes must never produce 206
   const rendersBefore=fs.readdirSync(path.join(c.store,'exports'));
   const pending=await send('api/render',{...project,clips:[get()]});
   assert.equal(pending.status,202);
   await assert.rejects(()=>readResult(pending.data.id),/Frei0r/u);
   assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')),rendersBefore);
  }finally{temporarilyWrite(original);}
  assert.deepEqual(Buffer.from(await (await fetch(preview)).arrayBuffer()),previewFull);
  assert.equal(fs.readdirSync(c.store).filter(name=>name.startsWith('.invert-video-timeline-')).length,0);
  const savedReceipt=fs.readFileSync(receipt);fs.writeFileSync(receipt,'{}');
  try{
   assert.equal((await fetch(preview,{headers:{Range:'bytes=0-31'}})).status,422);
   await open();
   await p.waitForFunction(()=>document.querySelector('#project-status').dataset.state==='error');
   const pixel=await p.evaluate(xy=>Array.from(document.querySelector('#viewer-canvas').getContext('2d').getImageData(...xy,1,1).data),coords[0]);
   assert.deepEqual(pixel,[0,0,0,255]);
   const exports=fs.readdirSync(path.join(c.store,'exports'));
   const [queued]=await Promise.all([
    p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/render'),
    p.click('#project-export'),
   ]);
   assert.equal(queued.status(),202);const {id:token}=await queued.json();
   let status;
   for(let attempt=0;attempt<100;attempt++){
    status=await (await fetch(c.info+'api/render/'+token)).json();
    if(['failed','complete'].includes(status.state))break;
    await new Promise(r=>setTimeout(r,100));
   }
   assert.equal(status.state,'failed',JSON.stringify(status));
   assert.match(status.error,/Frei0r.*원본으로 바꾸지 않았어요/u);
   assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')),exports);
  }finally{fs.writeFileSync(receipt,savedReceipt);}
  // Actual relink endpoint: even a valid registered replacement with identical
  // bytes must not silently substitute the asset of a pinned strict record.
  const replacement=(await send('api/assets',original,'replacement.mp4')).data.asset;
  assert.notEqual(replacement.id,asset.id);
  const stash=path.join(c.store,'original-temporarily-moved.mp4');
  fs.renameSync(bytesPath,stash);
  try{
   const files=fs.readdirSync(path.join(c.store,'projects')).sort(),saved=fs.readFileSync(sdkDisk);
   const denied=await send('api/relink',{id:sdk.projectId,mapping:{[asset.id]:replacement.id}});
   assert.equal(denied.status,400);assert.match(denied.data.error,/Frei0r/);
   assert.deepEqual(fs.readdirSync(path.join(c.store,'projects')).sort(),files);
   assert.deepEqual(fs.readFileSync(sdkDisk),saved);
  }finally{fs.renameSync(stash,bytesPath);}
  assert.deepEqual(c.errors,[]);
  console.log('FX-05 strict native/SDK fixed Invert0r copy preview/save/reopen, exact decoded output and PCM, indivisible guard preserved across UI duplicate/split/undo/redo/edit/bypass and migration; portable export/import refused; no process-only MCP, no stale fallback, no derived Media files.');
 }finally{
  try{await c.cleanup();}
  finally{if(built){fs.unlinkSync(receipt);fs.rmdirSync(reg);}}
 }
})().catch(e=>{console.error(e);process.exitCode=1;});
