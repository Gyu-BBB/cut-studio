'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',W=720,H=720,FPS=24,N=12,START=3;
const keys=[{t:0,x:.25,y:.5,ease:'linear'},{t:1,x:.35,y:.5,ease:'linear'}];
const corrections=Array.from({length:3},(_,i)=>({frame:i+4,x:.75,y:.5}));
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const py=process.env.CUT_STUDIO_MCP_PYTHON;assert.ok(py);
 const c=await launch(),p=c.page;
 try{
  const dir=path.join(c.store,'projects');fs.chmodSync(dir,0o700);
  const vid=path.join(c.store,'report-fixture.mp4');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=red:s='+W+'x'+H+':r='+FPS,'-frames:v',String(N),'-pix_fmt','yuv420p','-c:v','libx264','-threads','1',vid],{timeout:6000});
  const post=async(route,d,name)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',
     ...(name?{'X-Filename':name}:{})},body:name?d:JSON.stringify(d)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const bytes=fs.readFileSync(vid),asset=(await post('api/assets',bytes,'report-fixture.mp4')).asset;
  const id='mask-track-report',name='PRIVATE_SYNTHETIC_TRACK_REPORT';
  await post('api/save',{version:1,id,name,width:W,height:H,fps:FPS,tracks:[{id:'v1',name:'Visual',type:'visual'}],assets:[asset],
   clips:[{id:'target',trackId:'v1',kind:'video',assetId:asset.id,start:START/FPS,duration:N/FPS,sourceIn:0,
     maskShape:'rectangle',maskX:.25,maskY:.5,maskWidth:.2,maskHeight:.3,maskKeys:keys}],
   exportRange:{in:START/FPS,out:(START+N)/FPS}});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=target]');await p.focus('.tl-clip[data-clip-id=target]');await p.keyboard.press('Enter');
  }
  await open();
  for(const [field,v] of Object.entries({first:4,last:6,x:75,y:50})){
   await p.$eval('#mask-fix-'+field,(e,v)=>e.value=String(v),v);
  }
  await p.click('#mask-fix-apply');
  const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await saved;
  const source=path.join(dir,id+'.cutstudio.json'),before=fs.readFileSync(source);
  const state=JSON.parse(before);
  assert.deepEqual(state.clips[0].maskKeys,keys);
  assert.deepEqual(state.clips[0].maskFrameEdits,corrections);
  await open();assert.match(await p.$eval('#mask-fix-status',n=>n.textContent),/3/);
  const report=JSON.parse(execFileSync(py,['-B',path.join(__dirname,'test_mcp_mask_track_report.py'),c.store],
   {cwd:path.join(__dirname,'..'),env:{...process.env,PYTHONPATH:path.join(__dirname,'..')+':'+__dirname},timeout:16000,encoding:'utf8'}));
  assert.deepEqual(report.trackingKeys,keys);assert.deepEqual(report.manualCorrections,corrections);
  assert.deepEqual(report.frames.filter(r=>r.basis==='manual_correction').map(r=>r.clipFrame),[4,5,6]);
  const old=await p.$eval('#export-link',n=>n.getAttribute('href'));
  await p.click('#sequence-marks');await p.click('#range-png-sequence');
  await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old||document.querySelector('#project-status').dataset.state==='error';},{timeout:26000},old);
  if(await p.$eval('#export-link',n=>n.hidden))throw Error(await p.$eval('#project-status',n=>n.textContent));
  const zip=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
  const pathNames=JSON.parse(execFileSync(py,['-c','import sys,json,zipfile; print(json.dumps(sorted(n for n in zipfile.ZipFile(sys.argv[1]).namelist() if n.endswith(".png"))))',zip],{encoding:'utf8'}));
  assert.equal(pathNames.length,N);assert.equal(report.frames.length,N);
  for(const [i,filename] of pathNames.entries()){
   const png=execFileSync(py,['-c','import sys,zipfile; sys.stdout.buffer.write(zipfile.ZipFile(sys.argv[1]).read(sys.argv[2]))',zip,filename]);
   const alpha=execFileSync(ff,['-v','error','-threads','1','-c:v','png','-i','pipe:0','-frames:v','1','-vf','alphaextract,crop='+W+':1:0:360','-threads','1','-f','rawvideo','-'],{input:png,timeout:8000});
   assert.equal(alpha.length,W);
   const first=alpha.findIndex(v=>v>=250),last=alpha.findLastIndex(v=>v>=250);
   const row=report.frames[i],expected=(4<=i&&i<=6?.75:.25+.1*i/N)*W;
   assert.equal(row.timelineFrame,START+i);assert.ok(first>=0&&last>first);
   assert.ok(Math.abs((first+last)/2+.5-expected)<=1.5&&Math.abs((first+last)/2+.5-row.effectiveX*W)<=1.5,{i,expected,first,last,row});
   assert.ok(Math.abs(last-first+1-report.maskWidth*W)<=2);
  }
  assert.deepEqual(fs.readFileSync(source),before);
  assert.deepEqual(fs.readFileSync(path.join(c.store,'media',asset.id+'.mp4')),bytes);
  assert.deepEqual(c.errors,[]);
  console.log('MSK-10 manual native correction and reopened read-only report: all 12 actual decoded PNG mask centers match, original path preserved, overrides only at frames 4–6.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
