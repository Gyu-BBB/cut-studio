const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3';
const W=720,FPS=24,START=3;
function png(name,colors){
 const data=Buffer.alloc(64*64*4);
 for(let j=0;j<64;j++)for(let i=0;i<64;i++)for(let k=0;k<4;k++)data[4*(j*64+i)+k]=colors[Number(j>=32)*2+Number(i>=32)][k];
 execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgba','-video_size','64x64','-i','pipe:0','-frames:v','1','-f','image2','-update','1',name],{input:data});
}
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const sdkPy=process.env.CUT_STUDIO_MCP_PYTHON;assert.ok(sdkPy);
 const c=await launch(),p=c.page;
 try{
 const pd=path.join(c.store,'projects');fs.chmodSync(pd,0o700);
 const matte=path.join(c.store,'mask-alpha.png'),plate=path.join(c.store,'plate.png');
 const red=alpha=>[244,22,12,alpha];
 png(plate,[red(255),red(128),red(192),red(255)]);
 png(matte,[[0,0,0,255],[255,255,255,128],[0,100,30,128],[255,255,255,0]]);
 const post=async(route,d,filename)=>{
  const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},body:filename?d:JSON.stringify(d)});
  return {status:r.status,d:await r.json()};
 };
 const a=await post('api/assets',fs.readFileSync(plate),'plate.png'),m=await post('api/assets',fs.readFileSync(matte),'mask-alpha.png');
 assert.equal(a.status,201);assert.equal(m.status,201);
 const id='track-alpha-source',mid='track-alpha-manual',assets=[a.d.asset,m.d.asset];
 const tracks=[{id:'v1',name:'Target',type:'visual',muted:false},{id:'v2',name:'Hidden matte',type:'visual',muted:true}];
 const clips=[
 {id:'target',trackId:'v1',kind:'image',assetId:assets[0].id,start:START/FPS,duration:6/FPS,sourceIn:0},
 {id:'matte',trackId:'v2',kind:'image',assetId:assets[1].id,start:START/FPS,duration:6/FPS,sourceIn:0}];
 const project={version:1,id,name:'PRIVATE_SYNTHETIC_TRACK_ALPHA',width:W,height:W,fps:FPS,tracks,assets,clips,exportRange:{in:(START+1)/FPS,out:(START+4)/FPS}};
 const initial=await post('api/save',project);assert.ok(initial.status<300,JSON.stringify(initial));
 const savedId=key=>path.join(pd,key+'.cutstudio.json'),before=fs.readFileSync(savedId(id)),initialSaved=JSON.parse(before);
 const sdk=JSON.parse(execFileSync(sdkPy,['-B',path.join(__dirname,'test_mcp_approved_track_alpha_add_copy.py'),c.store],
  {cwd:path.join(__dirname,'..'),env:{...process.env,PYTHONPATH:path.join(__dirname,'..')+':'+__dirname},timeout:18000,encoding:'utf8'}));
 const approved=JSON.parse(fs.readFileSync(savedId(sdk.projectId)));
 assert.deepEqual(approved,{...initialSaved,id:sdk.projectId,clips:[{...initialSaved.clips[0],trackMatte:{track:'v2',mode:'alpha'}},initialSaved.clips[1]]});
 await post('api/save',{...initialSaved,id:mid,name:'Manual track alpha'});
 await p.goto(c.info,{waitUntil:'networkidle0'});
 const open=async(id)=>{
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id=target]');
  await p.focus('.tl-clip[data-clip-id=target]');await p.keyboard.press('Enter');
 };
 const seek=async n=>{
  const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{const r=e.getBoundingClientRect(),z=Number(document.querySelector('#timeline-zoom').value);return [r.left+t*z,r.top+r.height/2];},n/FPS);
  await p.mouse.click(...xy);
 };
 const save=async()=>{const sent=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');await p.click('#project-save');assert.equal((await sent).status(),200);await p.waitForFunction(()=>/저장했어요|saved/i.test(document.querySelector('#project-status').textContent));};
 const samples=[[160,160],[560,160],[160,560],[560,560]];
 const preview=async expected=>p.waitForFunction((s,e)=>{const z=document.querySelector('#viewer-canvas').getContext('2d');
   return s.every(([x,y],i)=>{const px=z.getImageData(x,y,1,1).data;return Math.abs(px[0]-e[i])<7&&px[1]<35&&px[2]<25;});
 },{timeout:10000},samples,expected);
 const pngAlphas=async()=>{
  const old=await p.$eval('#export-link',n=>n.getAttribute('href'));
  await p.click('#sequence-marks');await p.click('#range-png-sequence');
  await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old||document.querySelector('#project-status').dataset.state==='error';},{timeout:30000},old);
  if(await p.$eval('#export-link',n=>n.getAttribute('href'))===old)throw Error(await p.$eval('#project-status',n=>n.textContent));
  const zip=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
  const frames=JSON.parse(execFileSync(py,['-c','import json,sys,zipfile,base64; z=zipfile.ZipFile(sys.argv[1]); print(json.dumps([base64.b64encode(z.read(n)).decode() for n in sorted(z.namelist()) if n.endswith(".png")]))',zip],{maxBuffer:8e6}));
  return frames.map(s=>{
   const rgba=execFileSync(ff,['-v','error','-c:v','png','-i','pipe:0','-pix_fmt','rgba','-f','rawvideo','pipe:1'],{input:Buffer.from(s,'base64'),maxBuffer:W*W*5});
   return {rgba,alpha:samples.map(([x,y])=>rgba[4*(y*W+x)+3])};
  });
 };
 await open(mid);await seek(START+2);await preview([244,122,184,244]);
 await p.select('#track-matte-source','v2');await save();
 const manual=JSON.parse(fs.readFileSync(savedId(mid)));
 assert.deepEqual(manual,{...approved,id:mid,name:'Manual track alpha'});
 await open(mid);await seek(START+2);await preview([244,61,92,0]);const manualFrames=await pngAlphas();
 await open(sdk.projectId);await seek(START+2);await preview([244,61,92,0]);const sdkFrames=await pngAlphas();
 assert.equal(sdkFrames.length,3);assert.deepEqual(sdkFrames,manualFrames);
 assert.deepEqual(sdkFrames.map(r=>r.alpha),Array.from({length:3},()=>[255,64,96,0]));
 assert.deepEqual(fs.readFileSync(savedId(id)),before);
 assert.deepEqual(fs.readFileSync(path.join(c.store,'media',assets[0].id+'.png')),fs.readFileSync(plate));
 assert.deepEqual(fs.readFileSync(path.join(c.store,'media',assets[1].id+'.png')),fs.readFileSync(matte));
 assert.deepEqual(c.errors,[]);
 console.log('MSK-11: Mac Chrome manual vs exact approved native alpha matte after reopen, 3 full decoded 720×720 RGBA PNGs identical, independently checked alpha product [255,64,96,0] with hidden source and no source modifications.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
