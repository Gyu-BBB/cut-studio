const {launch}=require('./test_audio_meter_browser.cjs');
const {execFileSync}=require('node:child_process'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3',W=1280,H=720;
const coords=Array.from({length:16},(_,i)=>[400+i,100]).concat([[639,100],[640,100],[320,350],[320,351],[319,349],[0,0]]);
const inDetail=(x,y)=>x>=390&&x<500&&y>=195&&y<240;
const cleanValue=(x,y)=>inDetail(x,y)?(x%2===0?42:205):(x>=640?180:95);
const flatRegion=Array.from({length:16*16},(_,i)=>[400+i%16,100+(i>>4)]);
const detailRegion=Array.from({length:16*16},(_,i)=>[408+i%16,205+(i>>4)]);
const raw=Buffer.alloc(W*H*4);
for(let y=0;y<H;y++)for(let x=0;x<W;x++){
 const clean=cleanValue(x,y);
 const v=inDetail(x,y)?clean:(x===320&&y===350)?240:clean+((x+y)%2===0?12:-12);
 raw.set([v,v,v,(x<10&&y<10)?0:255],(y*W+x)*4);
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
 const img=path.join(c.store,'noisy.png'),vid=path.join(c.store,'noisy.mp4');
 execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgba','-video_size',W+'x'+H,'-i','-','-frames:v','1','-c:v','png','-threads','1',img],{input:raw});
 execFileSync(ff,['-v','error','-loop','1','-i',img,'-t','0.07','-r','30','-pix_fmt','yuv420p','-c:v','libx264','-crf','10',vid]);
 async function post(route,data,name){
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},body:name?data:JSON.stringify(data)});return {status:r.status,body:await r.json()};
 }
 const docs=[];
 for(const [kind,file] of [['image',img],['video',vid]]){
  const r=await post('api/assets',fs.readFileSync(file),path.basename(file));assert.equal(r.status,201);
  const a=r.body.asset,d={version:1,id:'grain-'+kind,name:'Noise '+kind,width:W,height:H,fps:30,tracks:[{id:'visual',name:'Visual',type:'visual'}],assets:[a],clips:[{id:'clip',kind,assetId:a.id,trackId:'visual',start:0,duration:2/30}],exportRange:{in:0,out:1/30}};
  assert.ok((await post('api/save',d)).status<300);docs.push(d);
 }
 await p.goto(c.info,{waitUntil:'networkidle0'});
 async function open(d){
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),d.id);await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(name=>document.querySelector('#project-name').value===name&&document.querySelector('.tl-clip'),{},d.name);
  await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');
  await p.waitForFunction(()=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(400,100,1,1).data[0]>65);
 }
 async function render(button){
  const old=await p.$eval('#export-link',n=>n.getAttribute('href'));await p.click(button);
  await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old||document.querySelector('#project-status').dataset.state==='error';},{timeout:45000},old);
  if(await p.$eval('#export-link',n=>n.hidden))throw Error(await p.$eval('#project-status',n=>n.textContent));
  return path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
 }
 const get=()=>p.evaluate(coords=>coords.map(([x,y])=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(x,y,1,1).data[0]),coords);
 async function wait(cond){for(let i=0;i<30;i++){const a=await get();if(cond(a))return a;await new Promise(r=>setTimeout(r,50));}throw Error(JSON.stringify(await get()));}
 const setValue=(key,n)=>p.$eval('[data-fx-field='+key+']',(e,v)=>{e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}));},String(n));
 const add=async()=>{await p.select('#fx-type','noiseGrain');await p.click('#fx-add');};
 const amp=a=>Math.sqrt(a.slice(0,16).reduce((s,x)=>s+(x-95)**2,0)/16);
 function decode(file){return execFileSync(ff,['-v','error','-i',file,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:8*1024*1024});}
 const values=b=>coords.map(([x,y])=>b[(y*W+x)*4]);
 function decodeVideo(file){
  return execFileSync(ff,['-v','error','-xerror','-i',file,'-an','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:12*1024*1024});
 }
 function score(buffer,region,frame){
  return Math.sqrt(region.reduce((sum,[x,y])=>{
   const luma=buffer[(frame*W*H+y*W+x)*4];return sum+(luma-cleanValue(x,y))**2;
  },0)/region.length);
 }
 async function getPng(name){
  if(!(await p.$eval("#marks-dialog",n=>n.open)))await p.click("#sequence-marks");
  const zip=await render('#range-png-sequence'),png=path.join(c.store,name+'.png');
  execFileSync(py,['-c','import sys,pathlib,zipfile; pathlib.Path(sys.argv[2]).write_bytes(zipfile.ZipFile(sys.argv[1]).read("frame_00000000.png"))',zip,png]);
  return decode(png);
 }
 await open(docs[0]);const baseline=await get();assert.equal(amp(baseline),12);await add();
 const reduced=await wait(a=>amp(a)<=7);
 assert.equal(amp(reduced),6);assert.equal(reduced[18],240);
 assert.ok(reduced[17]-reduced[16]>=70);
 await p.click('#sequence-marks');const denoise=values(await getPng('denoise'));assert.deepEqual(denoise,reduced);
 await setValue('noiseReduction',0);await wait(a=>amp(a)===12);await setValue('grainAmount',80);
 const grain=await wait(a=>a.some((x,i)=>i<16&&Math.abs(x-baseline[i])>10));
 assert.ok(amp(grain)>10);
 const [receipt]=await Promise.all([p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save'),p.click('#project-save')]);
 assert.ok(receipt.ok());
 await p.waitForFunction(()=>/저장했어요|saved/i.test(document.querySelector('#project-status').textContent));
 const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects',docs[0].id+'.cutstudio.json')));
 assert.deepEqual(saved.clips[0].effects[0],{type:'noiseGrain',enabled:true,noiseReduction:0,grainAmount:80,grainSeed:23});
 assert.equal((await post('api/exchange/edl/export',saved)).status,400);
 const a=await getPng('again1'),b=await getPng('again2');
 assert.ok(a.equals(b));assert.equal(a[3],0);
 assert.ok(values(a).every((v,i)=>Math.abs(v-grain[i])<=1));
 await setValue('grainSeed',24);await wait(v=>v.some((x,i)=>i<16&&Math.abs(x-grain[i])>10));
 await open(docs[0]);const reopened=await wait(v=>v.every((x,i)=>x===grain[i]));assert.deepEqual(reopened,grain);
 await open(docs[1]);
 const videoBase=decodeVideo(await render('#project-export'));
 assert.equal(videoBase.length,W*H*4*2);
 await add();
 const videoPreview=await wait(a=>amp(a)<=8);
 const videoDenoise=decodeVideo(await render('#project-export'));
 const previewError=Math.max(...values(videoDenoise).slice(0,16).map((v,i)=>Math.abs(v-videoPreview[i])));
 assert.ok(previewError<=8,JSON.stringify({previewError,videoPreview}));
 assert.equal(videoDenoise.length,videoBase.length);
 const audit=[0,1].map(frame=>({
  before:score(videoBase,flatRegion,frame), after:score(videoDenoise,flatRegion,frame),
  detailBefore:score(videoBase,detailRegion,frame), detailAfter:score(videoDenoise,detailRegion,frame),
 }));
 for(const row of audit) {
  assert.ok(row.before>=8 && row.after<=row.before*.70,JSON.stringify(row));
  assert.ok(row.detailBefore<=5 && row.detailAfter<=row.detailBefore+2,JSON.stringify(row));
 }
 await setValue('noiseReduction',0);await setValue('grainAmount',80);
 await p.select('#ui-language','en');assert.equal(await p.$eval('[data-fx-type=noiseGrain] legend',n=>n.textContent),'Noise reduction and film grain');
 const videoGrainA=decodeVideo(await render('#project-export')), videoGrainB=decodeVideo(await render('#project-export'));
 assert.equal(videoGrainA.length,videoBase.length);
 assert.ok(videoGrainA.equals(videoGrainB),'Same seed must produce identical decoded MP4 pixels, both frames');
 const out=values(videoGrainA),preview=await get();
 assert.ok(out.slice(0,16).every((v,i)=>Math.abs(v-preview[i])<=10),JSON.stringify({out,preview}));
 assert.deepEqual(c.errors,[]);
 console.log('FX-10 verified:',JSON.stringify({rmsBefore:amp(baseline),rmsAfter:amp(reduced),edgeAfter:reduced[17]-reduced[16],detailAfter:reduced[18],rmsGrain:amp(grain),deterministic:a.equals(b),videoDenoise: audit, fixedSeedDecodedMp4: videoGrainA.equals(videoGrainB),videoDenoisePreviewMaxDifference:previewError}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
