const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3';
const W=320,H=240,FPS=24,N=24,START=3;
const points=[[18,30],[56,34],[50,62],[37,55],[24,62]], vertices=points.map(pt=>pt.map(n=>n/100));
const show=[.37,.47],end=[.55,.53];
function movie(p,blank=false){
 const rgb=Buffer.alloc(W*H*N*3); let seed=213;
 const smooth=t=>t*t*(3-2*t), grid=Array.from({length:32*20},()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return (seed/4294967296)*2-1;});
 const sig=(x,y)=>{const u=x/7+15,v=y/7+9,i=Math.floor(u),j=Math.floor(v),f=smooth(u-i),g=smooth(v-j),k=j*32+i;
  return 2.5*((grid[k]*(1-f)+grid[k+1]*f)*(1-g)+(grid[k+32]*(1-f)+grid[k+33]*f)*g);};
 for(let k=0;k<N;k++){
  const u=Math.min(k/18,1),s=1,c=1,d=0;
  const cx=(show[0]+u*(end[0]-show[0]))*W-.5,cy=(show[1]+u*(end[1]-show[1]))*H-.5;
  for(let y=0;y<H;y++)for(let x=0;x<W;x++){
   const xx=((x-cx)*c+(y-cy)*d)/s,yy=(-(x-cx)*d+(y-cy)*c)/s;
   const match=!blank&&Math.abs(xx)<68&&Math.abs(yy)<30,i=((k*H+y)*W+x)*3;
   rgb[i]=match?Math.round(181+sig(xx,yy)*20):120;rgb[i+1]=match?Math.round(100+sig(xx,yy)*29):110;rgb[i+2]=match?Math.round(90+sig(xx,yy)*29):100;
  }
 }
 execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgb24','-video_size',W+'x'+H,'-framerate','24','-i','-','-c:v','libx264','-crf','13','-threads','2','-pix_fmt','yuv420p',p],{input:rgb});
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
 const vid=path.join(c.store,'polygon-motion.mp4'),bad=path.join(c.store,'uniform.mp4');movie(vid);movie(bad,true);
 const post=async(route,d,filename)=>{
  const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},body:filename?d:JSON.stringify(d)});
  return {status:r.status,d:await r.json()};
 };
 const up=await post('api/assets',fs.readFileSync(vid),'polygon-motion.mp4'),plain=await post('api/assets',fs.readFileSync(bad),'uniform.mp4');
 assert.equal(up.status,201);assert.equal(plain.status,201);
 const a=up.d.asset,id='native-polygon-track-check',manual='polygon-native-manual';
 assert.deepEqual(a.reverseSource,{fps:FPS,frames:N});
 const v={id:'v',trackId:'t',kind:'video',assetId:a.id,start:START/FPS,duration:N/FPS,sourceIn:0};
 const project={version:1,id,name:'Polygon translation',width:720,height:720,fps:FPS,tracks:[{id:'t',name:'Visual',type:'visual'}],assets:[a],
  clips:[v],exportRange:{in:(START+19)/FPS,out:(START+22)/FPS}};
 const file=id=>path.join(c.store,'projects',id+'.cutstudio.json');
 const load=id=>JSON.parse(fs.readFileSync(file(id)));
 const saveDoc=async doc=>assert.ok((await post('api/save',doc)).status<300);
 await saveDoc(project);
 const old=fs.readFileSync(file(id)), source=path.join(c.store,'media',a.id+'.mp4'), sidecar=path.join(c.store,'media',a.id+'.json');
 const bytes=fs.readFileSync(source), originalMeta=fs.readFileSync(sidecar);
 fs.chmodSync(path.join(c.store,'projects'),0o700);fs.chmodSync(path.join(c.store,'media'),0o700);
 const sdk=(...args)=>JSON.parse(execFileSync(process.env.CUT_STUDIO_MCP_PYTHON,['-B','qa/test_mcp_native_polygon_track.py',c.store,...args],
   {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:45000}));
 await saveDoc({...project,assets:[plain.d.asset],clips:[{...v,assetId:plain.d.asset.id}]});sdk('weak');
 fs.writeFileSync(file(id),old);
 const result=sdk();assert.deepEqual(result.pointsPercent,points);assert.equal(result.sourceVerified,true);
 const copied=load(result.projectId);
 assert.deepEqual(copied,{...load(id),id:result.projectId,
   clips:[{...load(id).clips[0],maskShape:'polygon',maskPath:vertices,maskKeys:result.keys}]});
 await saveDoc({...project,id:manual});
 await p.goto(c.info,{waitUntil:'networkidle0'});
 const open=async selected=>{
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),selected);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id=v]');
  await p.focus('.tl-clip[data-clip-id=v]');await p.keyboard.press('Enter');
 };
 const seek=async n=>{
  const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{const r=e.getBoundingClientRect(),z=Number(document.querySelector('#timeline-zoom').value);return [r.left+t*z,r.top+r.height/2];},n/FPS);
  await p.mouse.click(...xy);
 };
 const clip=()=>load(manual).clips[0];
 const save=async()=>{await p.click('#project-save');await p.waitForFunction(()=>/저장했어요|saved/i.test(document.querySelector('#project-status').textContent));};
 await open(manual);
 await p.select('[data-clip-field=maskShape]','polygon');
 await p.waitForSelector('#poly-dialog[open]');
 await p.$eval('#poly-canvas',canvas=>Object.assign(canvas.style,
   {position:'fixed',left:'20px',top:'100px',width:'600px',height:'300px',maxWidth:'none'}));
 const rect=await p.$eval('#poly-canvas',e=>{const r=e.getBoundingClientRect();return [r.left,r.top,r.width,r.height];});
 assert.deepEqual(rect.slice(2),[600,300]);assert.ok(rect.slice(0,2).every(Number.isInteger));
 for(const [x,y] of points)await p.mouse.click(rect[0]+6*x,rect[1]+3*y);
 await p.click('#poly-apply');
 await p.click('[data-mask-translation=track]');
 await p.waitForFunction(()=>/마스크 추적을 적용했어요/.test(document.querySelector('#project-status').textContent)||document.querySelector('#project-status').dataset.state==='error',{timeout:25000});
 assert.match(await p.$eval('#project-status',n=>n.textContent),/마스크 추적을 적용했어요/);
 await save();
 const k=clip().maskKeys;
 assert.deepEqual(k,result.keys);assert.deepEqual(clip().maskPath,vertices);assert.ok(k.length>=5);
 assert.ok(Math.abs(k.at(-1).x-k[0].x-.18)<.018,JSON.stringify(k));
 assert.ok(Math.abs(k.at(-1).y-k[0].y-.06)<.018,JSON.stringify(k));
 // Position close to the right moved edge, old-only left area, and notch outside the moved original path.
 const samples=[[176,128],[198,120],[100,112],[176,156]].map(([x,y])=>[Math.round(2.25*x),Math.round(90+2.25*y)]);
 const expected=[true,true,false,false];
 const preview=()=>p.waitForFunction((s,e)=>{const z=document.querySelector('#viewer-canvas').getContext('2d');return s.every(([x,y],i)=>(z.getImageData(x,y,1,1).data[0]>120)===e[i]);},{timeout:10000},samples,expected);
 await seek(START+20);await preview();
 async function output(){
  const old=await p.$eval('#export-link',n=>n.getAttribute('href'));
  await p.click('#sequence-marks');await p.click('#range-png-sequence');
  await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old||document.querySelector('#project-status').dataset.state==='error';},{timeout:30000},old);
  if(await p.$eval('#export-link',n=>n.getAttribute('href'))===old)throw Error(await p.$eval('#project-status',n=>n.textContent));
  const zip=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
  const pngs=JSON.parse(execFileSync(py,['-c','import sys,zipfile,json,base64; z=zipfile.ZipFile(sys.argv[1]); print(json.dumps([base64.b64encode(z.read(n)).decode() for n in sorted(z.namelist()) if n.endswith(".png")]))',zip],{maxBuffer:3e6}));
  assert.equal(pngs.length,3);
  return pngs.map(png=>execFileSync(ff,['-v','error','-c:v','png','-i','pipe:0','-pix_fmt','rgba','-f','rawvideo','pipe:1'],{input:Buffer.from(png,'base64'),maxBuffer:720*720*5}));
 }
 await open(manual);await seek(START+20);await preview();
 const native=await output();
 await open(result.projectId);await seek(START+20);await preview();
 const automated=await output();
 assert.deepEqual(automated,native);
 assert.deepEqual(samples.map(([x,y])=>automated[1][4*(y*720+x)+3]),[255,255,0,0]);
 assert.deepEqual(fs.readFileSync(file(id)),old);assert.deepEqual(fs.readFileSync(source),bytes);
 assert.deepEqual(fs.readFileSync(sidecar),originalMeta);
 assert.equal((await post('api/exchange/edl/export',{...project,clips:[clip()]})).status,400);
 await p.select('#ui-language','en');
 assert.equal(await p.$eval('[data-mask-translation=track]',n=>n.textContent),'Track mask');
 assert.deepEqual(c.errors,[]);
 console.log('MSK-06 PASS: native pointer-drawn and approved MCP polygons have exact keys and three byte-identical decoded RGBA frames; known shift and concave notch preserved; flat target refused.',k.at(-1));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
