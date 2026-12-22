const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),crypto=require('node:crypto');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3';
const W=240,H=144,R=720,FPS=24,N=24,START=3;
const geometry={maskShape:'rectangle',maskX:.5,maskY:.5,maskWidth:.25,maskHeight:.25,maskFeather:0,maskInvert:false};
const marker=k=>[120+2*k,72+Math.floor(k/2)];
function movie(p,cut=false){
 const rgb=Buffer.alloc(W*H*N*3), grid=Array.from({length:1500},(_,i)=>{const v=Math.sin(i*234.4)*1717;return 38+Math.floor((v-Math.floor(v))*125);});
 for(let k=0;k<N;k++){
  const [cx,cy]=marker(k);
  for(let y=0;y<H;y++)for(let x=0;x<W;x++){
   const u=x-cx,v=y-cy,item=Math.floor((v+40)/3)*27+Math.floor((u+40)/3);
   const z=!cut&&Math.abs(u)<=20&&Math.abs(v)<=14?grid[item]:48;
   const dot=!cut&&Math.abs(u-11)<4&&Math.abs(v-8)<4;
   const i=3*((k*H+y)*W+x);rgb[i]=dot?248:z;rgb[i+1]=dot?11:z;rgb[i+2]=dot?8:z;
  }
 }
 execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgb24','-video_size',W+'x'+H,'-framerate','24','-i','-','-c:v','libx264','-crf','12','-threads','2','-pix_fmt','yuv420p',p],{input:rgb});
}
function measure(rgba){
 let minX=R,minY=R,maxX=-1,maxY=-1,red=0,opaque=0;
 for(let i=0;i<rgba.length;i+=4){
  const k=i/4,x=k%R,y=Math.floor(k/R);
  if(rgba[i+3]>240){minX=Math.min(minX,x);minY=Math.min(minY,y);maxX=Math.max(maxX,x);maxY=Math.max(maxY,y);opaque++;}
  if(rgba[i]>177&&rgba[i+1]<75&&rgba[i+2]<75&&rgba[i+3]>240)red++;
 }
 assert.ok(red>100,red);
 return {box:[minX,minY,maxX,maxY],red,opaque};
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 assert.ok(process.env.CUT_STUDIO_MCP_PYTHON);
 const vid=path.join(c.store,'jitter.mp4');movie(vid);
 const post=async(route,d,filename)=>{
  const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},body:filename?d:JSON.stringify(d)});
  return {status:r.status,d:await r.json()};
 };
 const bytes=fs.readFileSync(vid);
 const a=await post('api/assets',bytes,'jitter.mp4');assert.equal(a.status,201);
 const id='native-mask-track-check',manualId='native-mask-track-manual', assets=[a.d.asset],tracks=[{id:'t',name:'Target',type:'visual'}];
 assert.deepEqual(assets[0].reverseSource,{fps:FPS,frames:N});
 const v={id:'v',trackId:'t',kind:'video',assetId:assets[0].id,start:START/FPS,duration:N/FPS,sourceIn:0};
 const project={version:1,id,name:'Jitter chart',width:R,height:R,fps:FPS,tracks,assets,clips:[v],exportRange:{in:(START+17)/FPS,out:(START+23)/FPS}};
 const file=id=>path.join(c.store,'projects',id+'.cutstudio.json');
 const load=id=>JSON.parse(fs.readFileSync(file(id)));
 const initial=await post('api/save',project);assert.ok(initial.status<300,JSON.stringify(initial));
 const old=fs.readFileSync(file(id)),source=path.join(c.store,'media',assets[0].id+'.mp4'),sidecar=path.join(c.store,'media',assets[0].id+'.json');
 const sidecarBytes=fs.readFileSync(sidecar);
 fs.chmodSync(path.join(c.store,'projects'),0o700);fs.chmodSync(path.join(c.store,'media'),0o700);
 const sdk=(...args)=>JSON.parse(execFileSync(process.env.CUT_STUDIO_MCP_PYTHON,['-B','qa/test_mcp_native_mask_track.py',c.store,...args],
   {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:45000}));
 const weakPath=path.join(c.store,'weak.mp4');movie(weakPath,true);
 const weak=await post('api/assets',fs.readFileSync(weakPath),'weak.mp4');assert.equal(weak.status,201);
 assert.ok((await post('api/save',{...project,assets:[weak.d.asset],clips:[{...v,assetId:weak.d.asset.id}]})).status<300);
 sdk('weak');
 fs.writeFileSync(file(id),old);
 const receipt=sdk();
 assert.equal(receipt.sourceVerified,true);assert.equal(receipt.frames,N);
 assert.equal(receipt.sampleRate,6);
 for(const [k,key] of receipt.keys.entries()){
  const [x,y]=marker(k*4+2);
  assert.ok(Math.abs(key.x-x/W)<.045&&Math.abs(key.y-y/H)<.045,JSON.stringify({k,key,x,y}));
 }
 const mcp=load(receipt.projectId);
 assert.deepEqual(mcp,{...load(id),id:receipt.projectId,
  clips:[{...load(id).clips[0],...geometry,maskKeys:receipt.keys}]});
 assert.ok((await post('api/save',{...load(id),id:manualId})).status<300);
 await p.goto(c.info,{waitUntil:'networkidle0'});
 const open=async id=>{
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id=v]');
  await p.focus('.tl-clip[data-clip-id=v]');await p.keyboard.press('Enter');
 };
 const seek=async n=>{
  const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{const r=e.getBoundingClientRect(),z=Number(document.querySelector('#timeline-zoom').value);return [r.left+t*z,r.top+r.height/2];},n/FPS);
  await p.mouse.click(...xy);await new Promise(ok=>setTimeout(ok,200));
 };
 const preview=async()=>p.$eval('#viewer-canvas',c=>{
  const r=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
  let red=0, visible=0;
  for(let i=0;i<r.length;i+=4){if(r[i]>177&&r[i+1]<75&&r[i+2]<75)red++;
   if(r[i]>24&&r[i+1]>24&&r[i+2]>24)visible++;}
  return {red,visible};
 });
 const save=async()=>{await p.click('#project-save');await p.waitForFunction(()=>/저장했어요|saved/i.test(document.querySelector('#project-status').textContent));};
 const output=async()=>{
  const old=await p.$eval('#export-link',n=>n.getAttribute('href'));
  await p.click('#sequence-marks');await p.click('#range-png-sequence');
  await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old||document.querySelector('#project-status').dataset.state==='error';},{timeout:30000},old);
  if(await p.$eval('#export-link',n=>n.getAttribute('href'))===old)throw Error(await p.$eval('#project-status',n=>n.textContent));
  const zip=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
  const frames=JSON.parse(execFileSync(py,['-c','import json,sys,zipfile,base64; z=zipfile.ZipFile(sys.argv[1]); print(json.dumps([base64.b64encode(z.read(n)).decode() for n in sorted(z.namelist()) if n.endswith(".png")]))',zip],{maxBuffer:8e6}));
  assert.equal(frames.length,6);
  const centroids=[],hashes=[];
  for(const s of frames){
   const rgba=execFileSync(ff,['-v','error','-c:v','png','-i','pipe:0','-pix_fmt','rgba','-f','rawvideo','pipe:1'],{input:Buffer.from(s,'base64'),maxBuffer:R*R*5});
   centroids.push(measure(rgba));hashes.push(crypto.createHash('sha256').update(rgba).digest('hex'));
  }
  return {centroids,hashes};
 };
 await open(manualId);const before=await output();
 await p.select('[data-clip-field=maskShape]','rectangle');
 for(const field of ['maskWidth','maskHeight'])
  await p.$eval('[data-clip-field='+field+']',n=>{n.value='25';n.dispatchEvent(new Event('change',{bubbles:true}));});
 await p.click('[data-mask-translation=track]');
 await p.waitForFunction(()=>/마스크 추적을 적용했어요/.test(document.querySelector('#project-status').textContent)||document.querySelector('#project-status').dataset.state==='error',{timeout:25000});
 assert.match(await p.$eval('#project-status',n=>n.textContent),/마스크 추적을 적용했어요/);
 await save();
 const actual=load(manualId);
 for(const [key,value] of Object.entries({...geometry,maskKeys:receipt.keys}))
  assert.deepEqual(actual.clips[0][key]??load(id).clips[0][key]??geometry[key],value,key);
 await open(manualId);const after=await output();await seek(START+18);const previewNative=await preview();
 await open(receipt.projectId);const fromMcp=await output();await seek(START+18);const previewMcp=await preview();
 assert.deepEqual(fromMcp.hashes,after.hashes);
 assert.deepEqual(previewMcp,previewNative);assert.ok(previewNative.red>100);
 const boxes=after.centroids.map((m,i)=>{
  assert.ok(m.opaque<before.centroids[i].opaque*.09);
  const [l,t,r,b]=m.box,[cx,cy]=marker(i+17);
  assert.ok(Math.abs((l+r)/2-cx*R/W)<30&&Math.abs((t+b)/2-(144+cy*R/W))<30,
     JSON.stringify({i,cx,cy,box:m.box}));
  return m.box;
 });
 assert.ok(boxes.at(-1)[0]>boxes[0][0]+12,JSON.stringify(boxes));
 assert.deepEqual(fs.readFileSync(file(id)),old);assert.deepEqual(fs.readFileSync(source),bytes);
 assert.deepEqual(fs.readFileSync(sidecar),sidecarBytes);
 assert.deepEqual(c.errors,[]);
 console.log('MSK-04 native and SDK decoded tracked alpha and marker match',{boxes,previewNative});
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
