const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3';
const W=320,H=240,FPS=24,N=24,START=3;
const compact=process.argv.includes('--compact');
const stretch=compact ? .48 : 1;
const show=[.49,.49],end=[.52,.51];
function movie(p,blank=false,occluded=false,duplicate=false){
 const rgb=Buffer.alloc(W*H*N*3); let seed=compact?17429:213;
 const smooth=t=>t*t*(3-2*t), grid=Array.from({length:32*20},()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return (seed/4294967296)*2-1;});
 const sig=(x,y)=>{const u=x/7+15,v=y/7+9,i=Math.floor(u),j=Math.floor(v),f=smooth(u-i),g=smooth(v-j),k=j*32+i;
  return 2.5*((grid[k]*(1-f)+grid[k+1]*f)*(1-g)+(grid[k+32]*(1-f)+grid[k+33]*f)*g);};
 for(let k=0;k<N;k++){
  const u=Math.min(k/18,1),s=1+u*.43,a=u*.61,c=Math.cos(a),d=Math.sin(a);
  const cx=(show[0]+u*(end[0]-show[0]))*W-.5,cy=(show[1]+u*(end[1]-show[1]))*H-.5;
  for(let y=0;y<H;y++)for(let x=0;x<W;x++){
   const fromX=x-cx;
   // Two identical patches compete after the first sampled frame.
   const xx0=duplicate&&k>=4?fromX+(fromX<0?10:-10):fromX;
   const xx=(xx0*c+(y-cy)*d)/s/stretch,yy=(-xx0*d+(y-cy)*c)/s/stretch;
   const match=!blank&&(!occluded||k<6||k>=14)&&Math.abs(xx)<68&&Math.abs(yy)<30,i=((k*H+y)*W+x)*3;
   rgb[i]=match?Math.round(181+sig(xx,yy)*20):120;rgb[i+1]=match?Math.round(100+sig(xx,yy)*29):110;rgb[i+2]=match?Math.round(90+sig(xx,yy)*29):100;
  }
 }
 execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgb24','-video_size',W+'x'+H,'-framerate','24','-i','-','-c:v','libx264','-crf','13','-threads','2','-pix_fmt','yuv420p',p],{input:rgb});
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
 const vid=path.join(c.store,'rot-scale.mp4'),bad=path.join(c.store,'uniform.mp4');movie(vid);movie(bad,true);
 const gap=path.join(c.store,'gap.mp4');if(compact)movie(gap,false,true);
 const double=path.join(c.store,'duplicate.mp4');if(compact)movie(double,false,false,true);
 const post=async(route,d,filename)=>{
  const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},body:filename?d:JSON.stringify(d)});
  return {status:r.status,d:await r.json()};
 };
 const up=await post('api/assets',fs.readFileSync(vid),'rot-scale.mp4'),plain=await post('api/assets',fs.readFileSync(bad),'uniform.mp4');
 assert.equal(up.status,201);assert.equal(plain.status,201);
 const a=up.d.asset,id='mask-similarity';
 const v={id:'v',trackId:'v1',kind:'video',assetId:a.id,start:START/FPS,duration:N/FPS,sourceIn:0,maskShape:'rectangle',maskX:show[0],maskY:show[1],maskWidth:.42*stretch,maskHeight:.23*stretch};
 let thin;
 const project={version:1,id,name:'Mask similarity',width:720,height:720,fps:FPS,tracks:[{id:'v1',name:'Visual',type:'visual'}],assets:[a,plain.d.asset],
  clips:[v],exportRange:{in:(START+19)/FPS,out:(START+22)/FPS}};
 const initial=await post('api/save',project);assert.ok(initial.status<300,JSON.stringify(initial));
 assert.equal((await post('api/mask-track',{...v,assetId:plain.d.asset.id,mode:'similarity'})).status,400);
 if(compact){
  const lost=await post('api/assets',fs.readFileSync(gap),'gap.mp4');
  assert.equal(lost.status,201);
  const refusal=await post('api/mask-track',{...v,assetId:lost.d.asset.id,mode:'similarity'});
  assert.equal(refusal.status,400);assert.equal(refusal.d.keys,undefined);
  const twins=await post('api/assets',fs.readFileSync(double),'duplicate.mp4');
  assert.equal(twins.status,201);
  const ambiguous=await post('api/mask-track',{...v,assetId:twins.d.asset.id,mode:'similarity'});
  assert.equal(ambiguous.status,400);assert.equal(ambiguous.d.keys,undefined);
  const small=path.join(c.store,'undersampled.mp4');
  execFileSync(ff,['-v','error','-i',vid,'-vf','scale=160:120','-an','-c:v','libx264','-threads','1',small]);
  thin=await post('api/assets',fs.readFileSync(small),'undersampled.mp4');
  assert.equal(thin.status,201);
  const noUpscale=await post('api/mask-track',{...v,assetId:thin.d.asset.id,mode:'similarity'});
  assert.equal(noUpscale.status,400);assert.equal(noUpscale.d.keys,undefined);
  assert.deepEqual(noUpscale.d.trackingFailure,{sample:null,phase:'preflight',reason:'seedResolution'});
 }
 await p.goto(c.info,{waitUntil:'networkidle0'});
 const open=async(projectId=id)=>{
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),projectId);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id=v]');
  await p.focus('.tl-clip[data-clip-id=v]');await p.keyboard.press('Enter');
 };
 const seek=async n=>{
  const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{const r=e.getBoundingClientRect(),z=Number(document.querySelector('#timeline-zoom').value);return [r.left+t*z,r.top+r.height/2];},n/FPS);
  await p.mouse.click(...xy);
 };
 const clip=()=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'))).clips[0];
 const save=async()=>{await p.click('#project-save');await p.waitForFunction(()=>/저장했어요|saved/i.test(document.querySelector('#project-status').textContent));};
 await open();await p.click('[data-mask-similarity=track]');
 await p.waitForFunction(()=>/마스크 추적을 적용했어요/.test(document.querySelector('#project-status').textContent)||document.querySelector('#project-status').dataset.state==='error',{timeout:25000});
 assert.match(await p.$eval('#project-status',n=>n.textContent),/마스크 추적을 적용했어요/);
 await save();
 const k=clip().maskSimilarity, pos=clip().maskKeys;
 assert.ok(k.length>=5);assert.ok(Math.abs(k.at(-1).angle-35)<5,JSON.stringify(k));
 assert.ok(Math.abs(k.at(-1).scale-1.43)<.11,JSON.stringify(k));assert.ok(Math.abs(pos.at(-1).x-end[0])<.025);
 const samples=compact?[[167,123],[198,147],[192,100],[233,178]]:[[166,124],[230,170],[225,82],[294,214]];
 const centers=samples.map(([x,y])=>[Math.round(2.25*x),Math.round(90+2.25*y)]);
 const expected=[true,true,false,false];
 const preview=()=>p.waitForFunction((s,e)=>{const z=document.querySelector('#viewer-canvas').getContext('2d');return s.every(([x,y],i)=>(z.getImageData(x,y,1,1).data[0]>120)===e[i]);},{timeout:10000},centers,expected);
 await seek(START+20);await preview();
 await open();await seek(START+20);await preview();
 const old=await p.$eval('#export-link',n=>n.getAttribute('href'));
 await p.click('#sequence-marks');await p.click('#range-png-sequence');
 await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old||document.querySelector('#project-status').dataset.state==='error';},{timeout:30000},old);
 if(await p.$eval('#export-link',n=>n.hidden))throw Error(await p.$eval('#project-status',n=>n.textContent));
 const zip=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
 const png=execFileSync(py,['-c','import sys,zipfile; z=zipfile.ZipFile(sys.argv[1]); sys.stdout.buffer.write(z.read(sorted(n for n in z.namelist() if n.endswith(".png"))[1]))',zip]);
 const rgba=execFileSync(ff,['-v','error','-c:v','png','-i','pipe:0','-pix_fmt','rgba','-f','rawvideo','pipe:1'],{input:png,maxBuffer:720*720*5});
 assert.deepEqual(centers.map(([x,y])=>rgba[4*(y*720+x)+3]),[255,255,0,0]);
 assert.equal((await post('api/exchange/edl/export',{...project,clips:[clip()]})).status,400);
 await p.select('#ui-language','en');
 assert.equal(await p.$eval('[data-mask-similarity=track]',n=>n.textContent),'Track rotation and scale');
 if(compact){
  for(const part of [
   {id:'too-small',asset:thin.d.asset,resize:{},reason:'seedResolution',label:/too few actual source pixels/i},
   {id:'too-close',asset:a,resize:{maskX:0},reason:'seedBoundary',label:/too close to the source edge/i},
  ]){
   const target={...project,id:part.id,name:part.id,assets:[part.asset],clips:[{...v,assetId:part.asset.id,...part.resize}]};
   assert.equal((await post('api/save',target)).status,200);
   const file=path.join(c.store,'projects',part.id+'.cutstudio.json');
   const before=fs.readFileSync(file);
   await open(part.id);
   const checking=p.waitForResponse(r=>r.url().endsWith('/api/mask-track')&&r.request().method()==='POST');
   await p.click('[data-mask-similarity=track]');const response=await checking;
   assert.equal(response.status(),400);
   const result=await response.json();
   assert.deepEqual(result.trackingFailure,{sample:null,phase:'preflight',reason:part.reason});
   assert.equal(result.keys,undefined);
   await p.waitForSelector('#mask-failure-frame');
   assert.match(await p.$eval('#mask-failure-frame',n=>n.textContent),part.label);
   assert.equal(await p.$('#mask-seek-failed'),null);
   assert.deepEqual(fs.readFileSync(file),before);
   await save();assert.deepEqual(JSON.parse(fs.readFileSync(file)),JSON.parse(before));
  }
 }
 assert.deepEqual(c.errors,[]);
 console.log(compact?'MSK-05 compact PASS:':'MSK-08 PASS:', 'rotation and scale retained in native reopen; Chrome and decoded ranged PNG same alpha geometry; textureless target rejected.',k.at(-1));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
