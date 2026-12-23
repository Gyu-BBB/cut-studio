'use strict';
// Independent synthetic QA-01 acceptance: real native UI versus approved SDK copy.
// No project JSON is injected or edited by this test. Only the operator approval
// bootstrap and byte verification read the disposable saved project.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const crypto=require('node:crypto'),{execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const run=args=>execFileSync(ff,['-v','error','-nostdin',...args],{timeout:45000,maxBuffer:20*1024*1024});
const hash=b=>crypto.createHash('sha256').update(b).digest('hex');
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try {
  const a=path.join(c.store,'fixture-gray.mp4'),b=path.join(c.store,'fixture-blue.mp4');
  for(const [file,color,hz] of [[a,'0x606060',421],[b,'blue',733]])
   run(['-f','lavfi','-i','color='+color+':s=160x90:r=30:d=0.8','-f','lavfi','-i','sine=frequency='+hz+':sample_rate=48000:d=0.8',
     '-t','0.8','-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',file]);
  const sources=[a,b].map(f=>hash(fs.readFileSync(f)));
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');
  const waitClips=n=>p.waitForFunction(n=>document.querySelectorAll('.tl-clip[data-kind=video]').length===n,{},n);
  await waitClips(0);
  await (await p.$('#media-input')).uploadFile(a,b);
  await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===2,{timeout:20000});
  const add=async name=>{const id=await p.$$eval('.asset-card',(cards,name)=>cards.find(x=>x.querySelector('.asset-name')?.textContent===name)?.dataset.assetId,name);
   assert.ok(id);await p.$eval('.asset-card[data-asset-id="'+id+'"] .asset-add',e=>e.click());};
  const seek=async time=>{const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{const r=e.getBoundingClientRect(),z=Number(document.querySelector('#timeline-zoom').value);return [r.left+t*z,r.top+5];},time);await p.mouse.click(...xy);};
  const projectFile=id=>path.join(c.store,'projects',id+'.cutstudio.json');
  const read=id=>JSON.parse(fs.readFileSync(projectFile(id)));
  const save=async()=>{const res=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');await p.click('#project-save');await res;return p.evaluate(()=>localStorage.getItem('cutStudioLast'));};
  const choose=async id=>{await p.$eval('.tl-clip[data-clip-id="'+id+'"]',e=>e.focus());await p.keyboard.press('Enter');};
  const field=async(s,v)=>p.$eval('[data-clip-field='+s+']',(e,v)=>{e.value=String(v);e.dispatchEvent(new Event('change',{bubbles:true}));},v);
  await add(path.basename(a));await waitClips(1);await seek(.4);await p.click('#split-clip');await waitClips(2);
  await seek(.8);await add(path.basename(b));await waitClips(3);
  const id=await save(),original=fs.readFileSync(projectFile(id)),base=read(id);
  const [first,mid,last]=base.clips.filter(x=>x.kind==='video').sort((x,y)=>x.start-y.start);
  assert.deepEqual([first,mid,last].map(x=>[x.start,x.duration,x.sourceIn].map(t=>Math.round(t*30))),[[0,12,0],[12,12,12],[24,24,0]]);
  fs.chmodSync(path.join(c.store,'projects'),0o700);
  const plan={cuts:[{op:'trim',clip_id:last.id,start_frame:24,end_frame_exclusive:36}],
   properties:[{op:'opacity',clip_id:first.id,track_id:first.trackId,opacity_percent:55}]};
  // Launch the official SDK with exact operator-approved original/revision/plan.
  const result=JSON.parse(execFileSync(py,['-B','qa/test_mcp_approved_mixed_transaction.py','--browser-bridge',c.store,id,JSON.stringify(plan)],{env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:30000}));
  assert.equal(result.stepCount,2);assert.deepEqual(fs.readFileSync(projectFile(id)),original);
  const copied=read(result.projectId);
  assert.equal(copied.clips.find(x=>x.id===last.id).duration,.4);
  assert.equal(copied.clips.find(x=>x.id===first.id).opacity,.55);
  // Native inspector performs the same edits, independently, on original.
  await choose(first.id);await field('opacity',55);
  await choose(last.id);await field('duration',.4);
  await save();
  const projection=doc=>doc.clips.map(x=>[x.id,x.trackId,x.start,x.duration,x.sourceIn,x.opacity??1]);
  assert.deepEqual(projection(read(id)),projection(copied));
  // Native preset application on both branches, user interface only.
  const preset=path.join(c.store,'fixture-bright.cutpreset.json');
  fs.writeFileSync(preset,JSON.stringify({schema:'cut-studio.visual-preset',version:1,name:'Synthetic QA brightness',settings:{brightness:.25}}));
  const reopen=async ident=>{await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),ident);await p.reload({waitUntil:'networkidle0'});await waitClips(3);};
  async function finish(ident){
   await reopen(ident);await choose(mid.id);
   const resp=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/preset/apply',{timeout:10000});
   await (await p.$('#preset-file')).uploadFile(preset);assert.equal((await resp).status(),200);
   assert.equal(await save(),ident);
   assert.equal(read(ident).clips.find(x=>x.id===mid.id).brightness,.25);
   await reopen(ident);
   await p.click('#export-format-open');await p.click('input[name=format][value=prores422]');
   await p.click('#export-format-form button[type=submit]');await p.waitForSelector('#export-format-dialog[open]',{hidden:true});
   await p.click('#project-export');await p.waitForFunction(()=>!document.querySelector('#export-link').hidden||document.querySelector('#project-status').dataset.state==='error',{timeout:45000});
   if(await p.$eval('#export-link',n=>n.hidden))throw Error(await p.$eval('#export-status',n=>n.textContent));
   const output=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
   const full=run(['-i',output,'-an','-vf','scale=160:90,format=rgb24','-f','rawvideo','pipe:1']);
   const stereo=run(['-i',output,'-vn','-ac','2','-ar','48000','-f','s16le','pipe:1']);
   const pcm=run(['-i',output,'-vn','-ac','1','-ar','48000','-f','s16le','pipe:1']);
   assert.equal(full.length,36*160*90*3);assert.equal(pcm.length,57600*2);assert.equal(stereo.length,57600*4);
   const pixel=i=>[...full.subarray(i*160*90*3+((45*160+80)*3),i*160*90*3+((45*160+80)*3)+3)];
   for(let i=0;i<36;i++){const [r,g,b]=pixel(i);if(i<12)assert.ok(r>=45&&r<=65&&Math.abs(r-g)+Math.abs(r-b)<8,[i,r,g,b]);else if(i<24)assert.ok(r>=110&&r<=135&&Math.abs(r-g)+Math.abs(r-b)<8,[i,r,g,b]);else assert.ok(b>225&&r<12&&g<12,[i,r,g,b]);}
   const tone=(hz,start,end)=>{let x=0,y=0;for(let i=start;i<end;i++){const a=pcm.readInt16LE(i*2)/32768,t=2*Math.PI*hz*i/48000;x+=a*Math.sin(t);y+=a*Math.cos(t);}return Math.hypot(x,y)*2/(end-start);};
   assert.ok(tone(421,4000,32000)>.035);assert.ok(tone(733,4000,32000)<.005);
   assert.ok(tone(733,42000,54000)>.035);assert.ok(tone(421,42000,54000)<.005);
   // Hash full-size decoded frames with streaming hash filter (no giant buffer).
   const frameMd5=run(['-i',output,'-an','-vf','format=rgb24','-f','framemd5','pipe:1']).toString().split('\n').filter(s=>/^0,/.test(s)).map(s=>s.split(',').at(-1).trim());
   assert.equal(frameMd5.length,36);
   return {frameMd5,stereoHash:hash(stereo)};
  }
  const native=await finish(id),sdk=await finish(result.projectId);
  assert.deepEqual(native,sdk);assert.deepEqual([a,b].map(f=>hash(fs.readFileSync(f))),sources);
  assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({scope:'QA-01 synthetic native/MCP copy parity only',sourceCount:2,cutCount:3,approvedOperations:2,decodedFrameParity:36,pcmStereoSampleFramesParity:57600,sourceBytesUnchanged:true,reopenAndNativePreset:true,externalHostAcceptance:false}));
 } finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
