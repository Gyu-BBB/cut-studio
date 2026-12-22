'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const w=96,h=64,n=36;
function source(store,i,phase,timecode){
 const raw=Buffer.alloc(w*h*n*3);
 for(let frame=0;frame<n;frame++){
  const code=25+4*(frame+phase),rgb=i===0?[code,0,0]:[0,code,0];
  for(let p=0;p<w*h;p++)raw.set(rgb,(frame*w*h+p)*3);
 }
 const file=path.join(store,'private-clock-'+i+'.mov');
 execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgb24','-video_size',w+'x'+h,
  '-framerate','30','-i','pipe:0','-threads','1','-c:v','prores_ks','-pix_fmt','yuv422p10le','-timecode',timecode,file],
  {input:raw,timeout:15000});
 return file;
}
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const a=source(c.store,0,0,'10:11:12:00'),b=source(c.store,1,6,'10:11:12:06'),distant=source(c.store,2,0,'10:12:00:00');
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.click('#project-new');await p.type('#new-project-form [name=name]','Native MCP timecode proof');
  await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(a,b,distant);
  await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===3);
  const index=await p.$$eval('.asset-card',cards=>Object.fromEntries(cards.map(card=>[card.querySelector('.asset-name').textContent,card.dataset.assetId])));
  const ids=[a,b,distant].map(f=>index[path.basename(f)]);
  const save=async()=>{
   const response=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.request().method()==='POST');
   await p.click('#project-save');assert.ok((await response).ok());
  };
  await save();
  const projectDir=path.join(c.store,'projects');
  const name=fs.readdirSync(projectDir).find(n=>JSON.parse(fs.readFileSync(path.join(projectDir,n))).name==='Native MCP timecode proof');
  for(const dir of ['projects','media'])fs.chmodSync(path.join(c.store,dir),0o700);
  const file=path.join(projectDir,name),before=fs.readFileSync(file),doc=JSON.parse(before);
  const files=ids.map(id=>path.join(c.store,'media',id+'.mov')),originals=files.map(f=>fs.readFileSync(f));
  const sdk=(root,asset,...error)=>JSON.parse(execFileSync(py,['-B','qa/test_mcp_multicam_timecode_bridge.py',root,doc.id,ids[0],asset,...error],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:40000}));
  const result=sdk(c.store,ids[1]);
  const independentStart=((10*60+11)*60+12)*30+6;
  assert.deepEqual(result,{kind:'approved_multicam_timecode_sync',fps:30,offsetFrames:[6,0],sourceEndFrames:[36,36],
   commonStartFrame:independentStart,sharedFrames:30});
  assert.equal(sdk(c.store,ids[2],'MULTICAM_TIMECODE_NO_OVERLAP'),null);
  const fakeRoot=path.join(c.store,'stale-metadata-proof');
  fs.mkdirSync(fakeRoot,{mode:0o700});
  for(const dir of ['projects','media'])fs.mkdirSync(path.join(fakeRoot,dir),{mode:0o700});
  const shifted={...doc,assets:doc.assets.map(x=>x.id===ids[1]?{
   ...x,sourceMetadata:{...x.sourceMetadata,timecode:'10:11:12:07'}
  }:x)};
  fs.writeFileSync(path.join(fakeRoot,'projects',name),JSON.stringify(shifted));
  for(const aid of ids.slice(0,2)){
   fs.copyFileSync(path.join(c.store,'media',aid+'.mov'),path.join(fakeRoot,'media',aid+'.mov'));
   const row=JSON.parse(fs.readFileSync(path.join(c.store,'media',aid+'.json')));
   if(aid===ids[1])row.sourceMetadata.timecode='10:11:12:07';
   fs.writeFileSync(path.join(fakeRoot,'media',aid+'.json'),JSON.stringify(row));
  }
  assert.equal(sdk(fakeRoot,ids[1],'MULTICAM_TIMECODE_SOURCE_CLOCK_MISMATCH'),null);
  assert.deepEqual(fs.readFileSync(file),before);assert.deepEqual(files.map(f=>fs.readFileSync(f)),originals);
  await p.click('#multicam-launch');await p.select('#multicam-source-0',ids[0]);await p.select('#multicam-source-1',ids[1]);
  const ui=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/multicam/timecode-sync'&&r.request().method()==='POST');
  await p.click('#multicam-sync-timecode');assert.deepEqual(await (await ui).json(),
   {ok:true,offsetFrames:result.offsetFrames,sourceEndFrames:result.sourceEndFrames,commonStartFrame:independentStart});
  await p.waitForFunction(()=>document.querySelector('#multicam-status').textContent.endsWith('10:11:12:06'));
  assert.deepEqual(await p.$$eval('.mc-angle input',xs=>xs.map(x=>Number(x.value))),[.2,0]);
  await p.$eval('#multicam-scrub',el=>{el.value='12';el.dispatchEvent(new Event('input',{bubbles:true}));});
  await p.waitForFunction(()=>[...document.querySelectorAll('.mc-angle video')].every((v,i)=>v.readyState>=2&&Math.abs(v.currentTime-[.6,.4][i])<.015));
  await p.click('#multicam-cut-1');await p.click('#multicam-apply');
  await p.waitForFunction(()=>!document.querySelector('#multicam-dialog')&&document.querySelectorAll('.tl-clip').length===2);
  await save();
  const saved=JSON.parse(fs.readFileSync(file));
  assert.deepEqual(saved.clips.map(x=>[x.assetId,x.start,x.sourceIn,x.duration]),[[ids[0],0,.2,.4],[ids[1],.4,.4,.6]]);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
  await p.click('#project-export');await p.waitForSelector('#export-link:not([hidden])',{timeout:25000});
  const output=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  const pixels=execFileSync(ff,['-nostdin','-v','error','-i',output,'-an','-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','pipe:1']);
  assert.equal(pixels.length,30*12);
  const red=[...pixels.subarray(6*12,6*12+3)],green=[...pixels.subarray(18*12,18*12+3)];
  assert.ok(Math.abs(red[0]-(25+4*12))<=6&&red[1]<6&&Math.abs(green[1]-(25+4*24))<=6&&green[0]<6,JSON.stringify([red,green]));
  assert.deepEqual(files.map(f=>fs.readFileSync(f)),originals);assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({result,decodedFrames:pixels.length/12,provenSourcePixels:[red,green]}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
