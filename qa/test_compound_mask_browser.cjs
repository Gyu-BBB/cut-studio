const {launch}=require('./test_audio_meter_browser.cjs');
const {execFileSync}=require('node:child_process'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3',W=720,H=720;
const points=[[200,360],[360,360],[520,360],[30,360]];
const source=Buffer.alloc(W*H*4);
for(let y=0;y<H;y++)for(let x=0;x<W;x++)source.set([255,0,0,x>=330&&x<390?128:255],(y*W+x)*4);
(async()=>{
 const c=await launch(),p=c.page;
 try{
 const img=path.join(c.store,'alpha.png');
 execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgba','-video_size',W+'x'+H,'-i','-','-frames:v','1','-c:v','png','-threads','1',img],{input:source});
 const post=async(route,d,filename)=>{
  const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},body:filename?d:JSON.stringify(d)});
  return {status:r.status,d:await r.json()};
 };
 const media=await post('api/assets',fs.readFileSync(img),'alpha.png');assert.equal(media.status,201);
 const id='combine-mask',name='Combine two masks';
 const project={version:1,id,name,width:W,height:H,fps:30,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[media.d.asset],clips:[{id:'a',kind:'image',assetId:media.d.asset.id,trackId:'v',start:0,duration:1/30}],exportRange:{in:0,out:1/30}};
 assert.ok((await post('api/save',project)).status<300);
 await p.goto(c.info,{waitUntil:'networkidle0'});
 const open=async()=>{
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=a]');await p.focus('.tl-clip[data-clip-id=a]');await p.keyboard.press('Enter');
 };
 const exportPng=async key=>{
   const old=await p.$eval('#export-link',n=>n.getAttribute('href'));
   await p.click('#sequence-marks');await p.click('#range-png-sequence');
   await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old||document.querySelector('#project-status').dataset.state==='error';},{timeout:30000},old);
   if(await p.$eval('#export-link',n=>n.hidden))throw Error(await p.$eval('#project-status',n=>n.textContent));
   const zip=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download)),png=path.join(c.store,key+'.png');
   execFileSync(py,['-c','import sys,pathlib,zipfile; pathlib.Path(sys.argv[2]).write_bytes(zipfile.ZipFile(sys.argv[1]).read("frame_00000000.png"))',zip,png]);
   return execFileSync(ff,['-v','error','-i',png,'-frames:v','1','-f','rawvideo','-pix_fmt','rgba','-'],{maxBuffer:W*H*5});
 };
 const waitPixels=(expected)=>p.waitForFunction((points,expected)=>{
  const ctx=document.querySelector('#viewer-canvas').getContext('2d');
  return points.every(([x,y],i)=>Math.abs(ctx.getImageData(x,y,1,1).data[0]-expected[i])<3);
 },{timeout:12000},points,expected);
 const savedClip=()=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'))).clips[0];
 await open();await waitPixels([255,128,255,255]);
 await p.click('#compound-mask-editor summary');
 const previous=await p.$eval('#compound-mask-a',n=>n.value);
 await p.$eval('#compound-mask-a',n=>{n.value='invalid';n.dispatchEvent(new Event('input'));});
 assert.ok(await p.$eval('#compound-mask-apply',n=>n.disabled));
 await p.$eval('#compound-mask-a',(n,raw)=>{
  n.value=raw.replace('62 50 62','61 50 62');n.dispatchEvent(new Event('input'));
 },previous);
 assert.equal(await p.$eval('#compound-mask-a',n=>n.value.split(' ')[0]),'61');
 assert.ok(!await p.$eval('#compound-mask-apply',n=>n.disabled));
 await waitPixels([255,128,255,255]); // pending only
 const results=[];
 for(const [op,expect] of [['union',[255,128,255,0]],['subtract',[255,0,0,0]],['intersect',[0,128,0,0]]]){
  await p.select('#compound-mask-op',op);await p.click('#compound-mask-apply');
  await waitPixels(expect);
  const out=await exportPng(op),got=points.map(([x,y])=>out[(y*W+x)*4+3]);
  assert.deepEqual(got,expect);results.push([op,got]);
 }
 await p.click('#project-save');await p.waitForFunction(()=>/저장했어요|saved/i.test(document.querySelector('#project-status').textContent));
 const saved=savedClip();assert.equal(saved.maskCompound.op,'intersect');assert.equal(saved.maskCompound.paths[0][0][0],.61);
 assert.equal((await post('api/exchange/edl/export',{...project,clips:[saved]})).status,400);
 await open();await waitPixels([0,128,0,0]);
 await p.click('#compound-mask-editor summary');
 assert.equal(await p.$eval('#compound-mask-op',n=>n.value),'intersect');
 await p.select('#ui-language','en');
 assert.equal(await p.$eval('#compound-mask-editor summary',n=>n.textContent),'Compound Bézier mask');
 await p.$eval('#compound-mask-clear',n=>n.click());assert.ok(await p.$eval('#compound-mask-clear',n=>n.disabled));await waitPixels([255,128,255,255]);
 // Also witness that the one-frame matte holds across video frames at a nonzero start.
 const video=path.join(c.store,'compound.mp4');
 execFileSync(ff,['-v','error','-f','lavfi','-i','color=red:s=720x720:r=30','-frames:v','3','-threads','2','-c:v','libx264','-pix_fmt','yuv420p',video]);
 const up=await post('api/assets',fs.readFileSync(video),'compound.mp4');
 assert.equal(up.status,201);
 const v={...project,id:'compound-video',assets:[up.d.asset],clips:[{...saved,kind:'video',assetId:up.d.asset.id,start:3/30,duration:3/30}],exportRange:{in:3/30,out:6/30},exportFormat:'pngSequence'};
 const request=await post('api/render-range',v);assert.equal(request.status,202,JSON.stringify(request));
 let filename;
 for(let i=0;i<150;i++){
  const job=await(await fetch(c.info+'api/render/'+request.d.id)).json();
  if(job.state==='complete'){filename=job.filename;break;}
  assert.notEqual(job.state,'failed',JSON.stringify(job));await new Promise(r=>setTimeout(r,50));
 }
 assert.match(filename,/\.zip$/);
 const seq=path.join(c.store,'exports',filename);
 for(let i=0;i<3;i++){
  const png=path.join(c.store,'video-mask-'+i+'.png');
  execFileSync(py,['-c','import sys,pathlib,zipfile; z=zipfile.ZipFile(sys.argv[1]); frames=sorted(n for n in z.namelist() if n.endswith(".png")); assert len(frames)==3; pathlib.Path(sys.argv[2]).write_bytes(z.read(frames[int(sys.argv[3])]))',seq,png,String(i)]);
  const out=execFileSync(ff,['-v','error','-i',png,'-frames:v','1','-f','rawvideo','-pix_fmt','rgba','-'],{maxBuffer:W*H*5});
  assert.deepEqual(points.map(([x,y])=>out[(y*W+x)*4+3]),[0,255,0,0]);
 }
 assert.deepEqual(c.errors,[]);
 console.log('MSK-09 real Mac Chrome and PNG alpha, Bézier edits, three operations, read/reopen, rejection and clear:',JSON.stringify(results));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
