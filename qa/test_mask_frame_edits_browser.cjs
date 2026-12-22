const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3';
const W=720,H=720,FPS=24,START=3,N=18;
const keys=[{t:0,x:.25,y:.5,ease:'linear'},{t:1,x:.35,y:.5,ease:'linear'}];
(async()=>{
 const c=await launch(),p=c.page;
 try{
 const vid=path.join(c.store,'frame-mask.mp4');
 execFileSync(ff,['-v','error','-f','lavfi','-i','color=red:s='+W+'x'+H+':r='+FPS,'-frames:v',String(N),'-pix_fmt','yuv420p','-c:v','libx264','-threads','2',vid]);
 const post=async(route,d,filename)=>{
  const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},body:filename?d:JSON.stringify(d)});
  return {status:r.status,d:await r.json()};
 };
 const up=await post('api/assets',fs.readFileSync(vid),'frame-mask.mp4');assert.equal(up.status,201);
 const a=up.d.asset,id='mask-path-frame',name='Mask path frame corrections';
 const baseline={version:1,id,name,width:W,height:H,fps:FPS,tracks:[{id:'v1',name:'Visual',type:'visual'}],assets:[a],
  clips:[{id:'v',trackId:'v1',kind:'video',assetId:a.id,start:START/FPS,duration:N/FPS,sourceIn:0,maskShape:'rectangle',maskX:.25,maskY:.5,maskWidth:.2,maskHeight:.3,maskKeys:keys}],
  exportRange:{in:START/FPS,out:(START+N)/FPS}};
 const initial=await post('api/save',baseline);assert.ok(initial.status<300,JSON.stringify(initial));
 await p.goto(c.info,{waitUntil:'networkidle0'});
 const open=async()=>{
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id=v]');
  await p.focus('.tl-clip[data-clip-id=v]');await p.keyboard.press('Enter');
 };
 const png=async()=>{
  const old=await p.$eval('#export-link',n=>n.getAttribute('href'));
  await p.click('#sequence-marks');await p.click('#range-png-sequence');
  await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old||document.querySelector('#project-status').dataset.state==='error';},{timeout:30000},old);
  if(await p.$eval('#export-link',n=>n.hidden))throw Error(await p.$eval('#project-status',n=>n.textContent));
  return path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
 };
 const set=(id,n)=>p.$eval('#'+id,(e,v)=>e.value=String(v),n);
 const clip=()=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'))).clips[0];
 const seek=async n=>{
   const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{const r=e.getBoundingClientRect(),z=Number(document.querySelector('#timeline-zoom').value);return [r.left+t*z,r.top+r.height/2];},n/FPS);
   await p.mouse.click(...xy);
 };
 const pixel=(x,lit)=>p.waitForFunction((x,lit)=>{let z=document.querySelector('#viewer-canvas');return (z.getContext('2d').getImageData(x,z.height/2,1,1).data[0]>150)===lit;},{timeout:12000},x,lit);
 const save=async()=>{await p.click('#project-save');await p.waitForFunction(()=>/저장했어요|saved/i.test(document.querySelector('#project-status').textContent));};
 await open();const base=await png();
 await set('mask-fix-first',4);await set('mask-fix-last',14);await set('mask-fix-x',170);await p.click('#mask-fix-apply');
 assert.match(await p.$eval('#mask-fix-status',n=>n.textContent),/0~100/);
 await set('mask-fix-last',13);await set('mask-fix-x',75);await set('mask-fix-y',50);await p.click('#mask-fix-apply');await save();
 assert.deepEqual(clip().maskKeys,keys);
 assert.deepEqual(clip().maskFrameEdits,Array.from({length:10},(_,i)=>({frame:4+i,x:.75,y:.5})));
 assert.equal((await post('api/exchange/edl/export',{...baseline,clips:[clip()]})).status,400);
 await seek(START+8);await pixel(540,true);await pixel(200,false);
 await seek(START+15);await pixel(540,false);await pixel(236,true);
 const edited=await png();
 const diff=JSON.parse(execFileSync(py,['-c','import json,sys,zipfile; a,b=[zipfile.ZipFile(p) for p in sys.argv[1:]]; names=sorted(n for n in a.namelist() if n.endswith(".png")); assert len(names)==18 and names==sorted(n for n in b.namelist() if n.endswith(".png")); print(json.dumps([i for i,n in enumerate(names) if a.read(n)!=b.read(n)]))',base,edited]));
 assert.deepEqual(diff,[4,5,6,7,8,9,10,11,12,13]);
 await open();
 await seek(START+8);await pixel(540,true);
 await set('mask-fix-first',8);await set('mask-fix-last',8);await p.click('#mask-fix-clear');
 await pixel(200,true);await save();assert.deepEqual(clip().maskKeys,keys);assert.equal(clip().maskFrameEdits.length,9);
 await p.select('#ui-language','en');
 assert.match(await p.$eval('#mask-frame-corrections h3',n=>n.textContent),/Frame mask corrections/);
 assert.deepEqual(c.errors,[]);
 console.log('MSK-10 PASS: exactly 10 PNG frames changed, 8 neighbouring frames unchanged, original key arrays unchanged, actual preview/save/reopen/clear/English verified',diff);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
