// CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_animated_grain_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const {execFileSync}=require('node:child_process'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3',W=1280,H=720,fps=30,at=2,n=5,inFrame=3;
const coords=Array.from({length:64},(_,i)=>[320+i%16,330+(i>>4)]);
const seed=23,amount=80;
function expected(k,x,y){
 const t=(73*x+137*y+93*seed+307*k)%4093;
 return Math.floor(128+((t*(t+17)%4093)/4092*2-1)*24*amount/100+.5);
}
function close(a,b,max,tolerance){
 let errors=a.map((v,i)=>Math.abs(v-b[i]));
 assert.ok(errors.every(v=>v<=max),JSON.stringify({errors,a,b}));
 assert.ok(Math.sqrt(errors.reduce((s,e)=>s+e*e,0)/a.length)<=tolerance);
}
(async()=>{
 const c=await launch(), p=c.page;
 try{
  const vid=path.join(c.store,'plain.mp4');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=gray:s=1280x720:r=30:d=0.4','-c:v','libx264','-crf','10','-threads','1',vid]);
  const send=async(route,data,name)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},body:name?data:JSON.stringify(data)});
   return {status:r.status,data:await r.json()};
  };
  const r=await send('api/assets',fs.readFileSync(vid),'plain.mp4');assert.equal(r.status,201);
  const a=r.data.asset;
  const clip={id:'v',kind:'video',assetId:a.id,trackId:'v',start:at/fps,sourceIn:inFrame/fps,duration:n/fps,maskShape:'rectangle',maskX:.35,maskY:.5,maskWidth:.5,maskHeight:.8};
  const id='animated-grain',project={version:1,id,name:id,width:W,height:H,fps,tracks:[{id:'v',name:'Video',type:'visual'}],assets:[a],clips:[clip],exportRange:{in:(at+1)/fps,out:(at+4)/fps}};
  assert.ok((await send('api/save',project)).status<300);
  const open=async()=>{
   await p.evaluate(id=>{localStorage.setItem('cutStudioLast',id);},id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
   await p.waitForSelector('.tl-clip');await p.focus('.tl-clip');await p.keyboard.press('Enter');
  };
  const seek=async f=>{
   const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{const r=e.getBoundingClientRect();return [r.left+t*Number(document.querySelector('#timeline-zoom').value),r.top+r.height/2];},f/fps);
   await p.mouse.click(...xy);
  };
  const viewer=()=>p.evaluate(coords=>coords.map(([x,y])=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(x,y,1,1).data[0]),coords);
  const sample=async (k,phase=k)=>{
   await seek(at+k);
   const ref=coords.map(([x,y])=>expected(phase,x,y));
   let out;
   for(let i=0;i<100;i++){
    out=await viewer();
    if(out.every((v,j)=>Math.abs(v-ref[j])<=2))return out;
    await new Promise(r=>setTimeout(r,40));
   }
   close(out,ref,2,2);return out;
  };
  const render=async selector=>{
   const old=await p.$eval('#export-link',n=>n.getAttribute('href'));await p.click(selector);
   await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old||document.querySelector('#project-status').dataset.state==='error';},{timeout:45000},old);
   if(await p.$eval('#export-link',n=>n.hidden))throw Error(await p.$eval('#project-status',n=>n.textContent));
   return path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
  };
  await p.goto(c.info,{waitUntil:'networkidle0'});await open();await seek(at);
  await p.select('#fx-type','noiseGrain');await p.click('#fx-add');
  const set=(key,n)=>p.$eval('[data-fx-field='+key+']',(e,v)=>{e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}));},String(n));
  await set('noiseReduction',0);await set('grainAmount',amount);
  const fixed=await sample(0);assert.deepEqual(await sample(2,0),fixed);
  await p.click('[data-fx-field=grainAnimate]');
  assert.equal(await p.$eval('[data-fx-field=grainAnimate]',e=>e.checked),true);
  const stable=[];
  for(const k of [0,1,2,3,4,2,0])stable.push(await sample(k));
  assert.notDeepEqual(stable[0],stable[1]);assert.deepEqual(stable[2],stable[5]);assert.deepEqual(stable[0],stable[6]);
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await save;
  const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  assert.equal(saved.clips[0].effects[0].grainAnimate,true);
  for(const invalid of [
   {...saved,clips:[{...saved.clips[0],ratePercent:75}]},
   {...saved,fps:25},
  ]){const result=await send('api/save',invalid);assert.equal(result.status,400);assert.match(result.data.error,/프레임마다 변하는 그레인/u);}
  await open();assert.equal(await p.$eval('[data-fx-field=grainAnimate]',e=>e.checked),true);
  assert.deepEqual(await sample(3),stable[3]);
  const full=await render('#project-export');
  const fullRgba=execFileSync(ff,['-v','error','-i',full,'-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:64*1024*1024});
  assert.equal(fullRgba.length,(at+n)*W*H*4);
  for(let k=0;k<n;k++)close(coords.map(([x,y])=>fullRgba[((at+k)*W*H+y*W+x)*4]),stable[k],25,8);
  await p.click('#sequence-marks');const zip=await render('#range-png-sequence');
  const names=JSON.parse(execFileSync(py,['-c','import sys,zipfile,json; print(json.dumps(sorted(n for n in zipfile.ZipFile(sys.argv[1]).namelist() if n.endswith(".png"))))',zip]));
  assert.equal(names.length,3);
  for(let i=0;i<names.length;i++){
   const png=execFileSync(py,['-c','import sys,zipfile; sys.stdout.buffer.write(zipfile.ZipFile(sys.argv[1]).read(sys.argv[2]))',zip,names[i]]);
   const rgba=execFileSync(ff,['-v','error','-i','-','-pix_fmt','rgba','-f','rawvideo','-'],{input:png,maxBuffer:8*1024*1024});
   close(coords.map(([x,y])=>rgba[(y*W+x)*4]),stable[i+1],2,2);
   assert.equal(rgba[3],0);assert.equal(rgba[(330*W+320)*4+3],255);
  }
  assert.deepEqual(c.errors,[]);
  console.log('FX-10 animated grain: 5 deterministic local frames, fixed default, save/reopen, actual H.264 and 3 in/out PNG alpha frames.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
