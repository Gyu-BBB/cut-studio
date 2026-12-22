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
 const c=await launch(),p=c.page;
 try{
 const matte=path.join(c.store,'mask-alpha.png'),plate=path.join(c.store,'chroma-plate.png');
 const red=[244,22,12,255],green=[0,255,0,255];
 png(plate,[red,green,red,red]);png(matte,[[64,64,64,255],[255,255,255,255],[255,255,255,128],[255,255,255,0]]);
 const post=async(route,d,filename)=>{
  const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},body:filename?d:JSON.stringify(d)});
  return {status:r.status,d:await r.json()};
 };
 const a=await post('api/assets',fs.readFileSync(plate),'chroma-plate.png'),m=await post('api/assets',fs.readFileSync(matte),'mask-alpha.png');
 assert.equal(a.status,201);assert.equal(m.status,201);
 const id='track-matte-fixture',assets=[a.d.asset,m.d.asset],tracks=[{id:'t',name:'Target',type:'visual'},{id:'m',name:'Matte PNG',type:'visual'}];
 const clips=[
 {id:'v',trackId:'t',kind:'image',assetId:assets[0].id,start:START/FPS,duration:13/FPS,sourceIn:0,
 effects:[{type:'chromaKey',enabled:true,keyColor:'#00ff00',tolerance:10,softness:0,spill:0}]},
 {id:'matte',trackId:'m',kind:'image',assetId:assets[1].id,start:START/FPS,duration:13/FPS,sourceIn:0}];
 const project={version:1,id,name:'Track Matte',width:W,height:W,fps:FPS,tracks,assets,clips,exportRange:{in:(START+3)/FPS,out:(START+6)/FPS}};
 const initial=await post('api/save',project);assert.ok(initial.status<300,JSON.stringify(initial));
 await p.goto(c.info,{waitUntil:'networkidle0'});
 const open=async()=>{
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id=v]');
  await p.focus('.tl-clip[data-clip-id=v]');await p.keyboard.press('Enter');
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
   return samples.map(([x,y])=>rgba[4*(y*W+x)+3]);
  });
 };
 await open();await p.select('#track-matte-source','m');await seek(START+4);
 await preview([244,0,122,0]);
 assert.deepEqual(await pngAlphas(),Array.from({length:3},()=>[255,0,128,0]));
 await p.select('#track-matte-mode','luma');await save();
 const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
 assert.deepEqual(saved.clips[0].trackMatte,{track:'m',mode:'luma'});
 await open();await seek(START+4);await preview([61,0,122,0]);
 const verifyLuma=out=>{
  assert.equal(out.length,3);
  for(const [a,b,c,d] of out){assert.equal(a,64);assert.equal(b,0);assert.ok(Math.abs(c-128)<=1);assert.equal(d,0);}
 };
 verifyLuma(await pngAlphas());
 const video=path.join(c.store,'moving-plate.mp4');
 execFileSync(ff,['-v','error','-loop','1','-framerate','24','-i',plate,'-frames:v','16','-c:v','libx264','-pix_fmt','yuv420p','-threads','2',video]);
 const vu=await post('api/assets',fs.readFileSync(video),'moving-plate.mp4');assert.equal(vu.status,201);
 const videoEdit={...saved,assets:[...saved.assets,vu.d.asset],clips:[{...saved.clips[0],assetId:vu.d.asset.id,kind:'video'},saved.clips[1]]};
 assert.ok((await post('api/save',videoEdit)).status<300);
 await open();await seek(START+4);await preview([61,0,122,0]);
 verifyLuma(await pngAlphas());
 assert.equal((await post('api/exchange/edl/export',saved)).status,400);
 await p.select('#ui-language','en');assert.equal(await p.$eval('#track-matte-controls h3',n=>n.textContent),'Track matte');
 const broken=await post('api/save',{...saved,clips:[saved.clips[0],{...saved.clips[1],duration:2/FPS}]});
 assert.ok(broken.status<300,'Invalid editable matte state can be saved for repair');
 await open();await seek(START+4);await preview([0,0,0,0]);  // fail closed, not target or matte media
 assert.deepEqual(c.errors,[]);
 console.log('MSK-11 PASS: chroma + chosen track RGB-independent alpha or luma×alpha, real Chrome and 3+3 still-target and 3 video-target alpha-decoded PNG frames, native reopen and invalid matte hidden.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
