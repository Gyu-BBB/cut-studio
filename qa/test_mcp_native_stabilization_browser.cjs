const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),crypto=require('node:crypto');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3';
const W=240,H=144,R=720,FPS=24,N=18,START=3;
const jitter=[[0,0],[8,-6],[-8,4],[10,8],[-10,-8],[4,4],[-4,-4],[6,-2],[-6,2]];
function movie(p,cut=false){
 const rgb=Buffer.alloc(W*H*N*3), grid=Array.from({length:1500},(_,i)=>{const v=Math.sin(i*234.4)*1717;return 38+Math.floor((v-Math.floor(v))*125);});
 for(let k=0;k<N;k++){
  const [dx,dy]=jitter[k%jitter.length];
  for(let y=0;y<H;y++)for(let x=0;x<W;x++){
   const u=x-dx,v=y-dy, item=Math.floor((v+16)/9)*35+Math.floor((u+16)/9);
   const z=cut&&k>=8?190:grid[item],dot=Math.abs(u-129)<9&&Math.abs(v-67)<9;
   const i=3*((k*H+y)*W+x);rgb[i]=dot?248:z;rgb[i+1]=dot?11:z;rgb[i+2]=dot?8:z;
  }
 }
 execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgb24','-video_size',W+'x'+H,'-framerate','24','-i','-','-c:v','libx264','-crf','12','-threads','2','-pix_fmt','yuv420p',p],{input:rgb});
}
function blobCenter(rgba){
 let x=0,y=0,n=0;
 for(let i=0;i<rgba.length;i+=4)if(rgba[i]>177&&rgba[i+1]<75&&rgba[i+2]<75&&rgba[i+3]>240){const j=i/4;x+=j%R;y+=Math.floor(j/R);n++;}
 assert.ok(n>500,n);
 return [x/n,y/n];
}
function spread(list){
 const mean=[0,1].map(i=>list.reduce((s,p)=>s+p[i],0)/list.length);
 return Math.sqrt(list.reduce((s,p)=>s+(p[0]-mean[0])**2+(p[1]-mean[1])**2,0)/list.length);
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
 const id='native-stabilization-check',manualId='native-stabilization-manual', assets=[a.d.asset],tracks=[{id:'t',name:'Target',type:'visual'}];
 assert.deepEqual(assets[0].reverseSource,{fps:FPS,frames:N});
 const v={id:'v',trackId:'t',kind:'video',assetId:assets[0].id,start:START/FPS,duration:N/FPS,sourceIn:0};
 const project={version:1,id,name:'Jitter chart',width:R,height:R,fps:FPS,tracks,assets,clips:[v],exportRange:{in:(START+1)/FPS,out:(START+7)/FPS}};
 const file=id=>path.join(c.store,'projects',id+'.cutstudio.json');
 const load=id=>JSON.parse(fs.readFileSync(file(id)));
 const initial=await post('api/save',project);assert.ok(initial.status<300,JSON.stringify(initial));
 const old=fs.readFileSync(file(id)),source=path.join(c.store,'media',assets[0].id+'.mp4'),sidecar=path.join(c.store,'media',assets[0].id+'.json');
 const sidecarBytes=fs.readFileSync(sidecar);
 fs.chmodSync(path.join(c.store,'projects'),0o700);fs.chmodSync(path.join(c.store,'media'),0o700);
 const receipt=JSON.parse(execFileSync(process.env.CUT_STUDIO_MCP_PYTHON,['-B','qa/test_mcp_native_stabilization.py',c.store],
   {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:45000}));
 assert.equal(receipt.sourceVerified,true);assert.equal(receipt.frames,N);
 for(const [k,[dx,dy]] of Array.from({length:N},(_,i)=>jitter[i%jitter.length]).entries())
   assert.ok(Math.abs(receipt.offsets[k][0]-dx/2)<=1&&Math.abs(receipt.offsets[k][1]-dy/2)<=1,[k,receipt.offsets[k],dx,dy].join(':'));
 const mcp=load(receipt.projectId);
 assert.deepEqual(mcp,{...load(id),id:receipt.projectId,
  clips:[{...load(id).clips[0],stabilization:{assetId:assets[0].id,sourceIn:0,fps:FPS,offsets:receipt.offsets}}]});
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
 const preview=async()=>{
  const cent=await p.$eval('#viewer-canvas',c=>{
    const g=c.getContext('2d'),r=g.getImageData(0,0,c.width,c.height).data;
    let x=0,y=0,n=0;
    for(let i=0;i<r.length;i+=4)if(r[i]>177&&r[i+1]<75&&r[i+2]<75){const j=i/4;x+=j%c.width;y+=Math.floor(j/c.width);n++;}
    return n>500?[x/n,y/n]:null;
  });assert.ok(cent);return cent;
 };
 const previews=async()=>{
  const locations=[];
  for(let n=1;n<=6;n++){await seek(START+n);locations.push(await preview());}
  return spread(locations);
 };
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
   for(const [x,y] of [[3,150],[716,150],[3,570],[716,570]])assert.equal(rgba[(y*R+x)*4+3],255);
   centroids.push(blobCenter(rgba));hashes.push(crypto.createHash('sha256').update(rgba).digest('hex'));
  }
  return {rms:spread(centroids),hashes};
 };
 await open(manualId);const before=await output(),previewBefore=await previews();
 await p.click('#stabilization-analyze');
 await p.waitForFunction(()=>/흔들림 안정화를 적용했어요/.test(document.querySelector('#project-status').textContent)||document.querySelector('#project-status').dataset.state==='error',{timeout:25000});
 assert.match(await p.$eval('#project-status',n=>n.textContent),/흔들림 안정화를 적용했어요/);
 await save();
 assert.deepEqual(load(manualId),{...mcp,id:manualId});
 await open(manualId);const after=await output(),previewAfter=await previews();
 await open(receipt.projectId);const fromMcp=await output(),previewMcp=await previews();
 assert.deepEqual(fromMcp.hashes,after.hashes);assert.equal(fromMcp.rms,after.rms);
 assert.ok(before.rms>20&&after.rms<before.rms*.22,JSON.stringify({before:before.rms,after:after.rms}));
 assert.ok(previewBefore>20&&previewAfter<previewBefore*.22&&previewMcp<previewBefore*.22,
   JSON.stringify({previewBefore,previewAfter,previewMcp}));
 assert.deepEqual(fs.readFileSync(file(id)),old);assert.deepEqual(fs.readFileSync(source),bytes);
 assert.deepEqual(fs.readFileSync(sidecar),sidecarBytes);
 assert.deepEqual(c.errors,[]);
 console.log('FX-15 actual native and MCP decoded stabilization match; marker jitter RMS (px):',
    {before:before.rms,after:after.rms,previewBefore,previewAfter,previewMcp});
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
