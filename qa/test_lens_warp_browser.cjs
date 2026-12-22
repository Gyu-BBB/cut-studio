const {launch}=require('./test_audio_meter_browser.cjs');
const {execFileSync}=require('node:child_process'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3';
const W=1280,H=720, coords=[[640,360],[100,100],[640,40],[400,180],[720,500],[500,612],[800,219],[4,4],[1275,711]];
function grid(x,y){return (x%80<14||y%80<14)?215:35}
const raw=Buffer.alloc(W*H*4);
for(let y=0;y<H;y++)for(let x=0;x<W;x++){
 const v=grid(x,y),a=(x>=640&&x<650&&y>=360&&y<370)?0:255;raw.set([v,v,v,a],(y*W+x)*4);
}
function expected(x,y,amount){
 const dx=x+.5-W/2,dy=y+.5-H/2;
 const m=1+amount/100*4*(dx*dx+dy*dy)/(W*W+H*H);
 const a=Math.floor(W/2+dx*m),b=Math.floor(H/2+dy*m);
 if(a<0||a>=W||b<0||b>=H||(a>=640&&a<650&&b>=360&&b<370))return [0,0];
 return [grid(a,b),255];
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
 const img=path.join(c.store,'grid.png'),vid=path.join(c.store,'grid.mp4');
 execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgba','-video_size',W+'x'+H,'-i','-','-frames:v','1','-c:v','png','-threads','1',img],{input:raw});
 execFileSync(ff,['-v','error','-loop','1','-i',img,'-t','0.08','-r','30','-pix_fmt','yuv420p','-c:v','libx264','-crf','10',vid]);
 async function post(route,data,name){
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},body:name?data:JSON.stringify(data)});return {status:r.status,body:await r.json()};
 }
 const docs=[];
 for(const [kind,file] of [['image',img],['video',vid]]){
  const r=await post('api/assets',fs.readFileSync(file),path.basename(file));assert.equal(r.status,201);
  const a=r.body.asset,d={version:1,id:'lens-'+kind,name:'Lens '+kind,width:W,height:H,fps:30,tracks:[{id:'visual',name:'Visual',type:'visual'}],assets:[a],clips:[{id:'clip',kind,assetId:a.id,trackId:'visual',start:0,duration:2/30}],exportRange:{in:0,out:1/30}};
  assert.ok((await post('api/save',d)).status<300);docs.push(d);
 }
 await p.goto(c.info,{waitUntil:'networkidle0'});
 async function open(d){
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),d.id);await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(name=>document.querySelector('#project-name').value===name&&document.querySelector('.tl-clip'),{},d.name);
  await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');
 }
 async function render(button){
  const old=await p.$eval('#export-link',n=>n.getAttribute('href'));await p.click(button);
  await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old||document.querySelector('#project-status').dataset.state==='error';},{timeout:35000},old);
  if(await p.$eval('#export-link',n=>n.hidden))throw Error(await p.$eval('#project-status',n=>n.textContent));
  return path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
 }
 const sample=()=>p.evaluate(coords=>coords.map(([x,y])=>{const a=document.querySelector('#viewer-canvas').getContext('2d').getImageData(x,y,1,1).data;return [a[0],a[3]]}),coords);
 const near=(x,a,err=4)=>Math.abs(x-a)<=err;
 const matches=(picked,k,video=false,preview=false)=>coords.every(([x,y],i)=>{if(video&&i===0)return true;const [v,a]=expected(x,y,k);return near(picked[i][0],v,video?10:4)&&near(picked[i][1],video||preview?255:a);});
 const waitFrame=async(k,video=false)=>{
  for(let i=0;i<30;i++){const a=await sample();if(matches(a,k,video,true))return a;await new Promise(r=>setTimeout(r,100));}
  throw Error('unexpected frame '+JSON.stringify({k,video,read:await sample(),want:coords.map(([x,y])=>expected(x,y,k))}));
 };
 const setValue=n=>p.$eval('[data-fx-field=lensAmount]',(e,v)=>{e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}));},String(n));
 const add=async()=>{await p.select('#fx-type','lensWarp');await p.click('#fx-add');};
 function decode(file){const data=execFileSync(ff,['-v','error','-i',file,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:8*1024*1024});
  return coords.map(([x,y])=>[data[(y*W+x)*4],data[(y*W+x)*4+3]]);
 }
 await open(docs[0]);await waitFrame(0);await add();await setValue(30);const positive=await waitFrame(30);
 await setValue(-30);const negative=await waitFrame(-30);assert.ok(positive.some((a,i)=>a[0]!==negative[i][0]));
 await setValue(30);await p.click('#project-save');
 await p.waitForFunction(()=>/저장했어요|saved/i.test(document.querySelector('#project-status').textContent));
 const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects',docs[0].id+'.cutstudio.json')));
 assert.deepEqual(saved.clips[0].effects[0],{type:'lensWarp',enabled:true,lensAmount:30});
 assert.equal((await post('api/exchange/edl/export',saved)).status,400);
 await open(docs[0]);await waitFrame(30);
 await p.click('#sequence-marks');const zip=await render('#range-png-sequence'),png=path.join(c.store,'lens-out.png');
 execFileSync(py,['-c','import sys,pathlib,zipfile; pathlib.Path(sys.argv[2]).write_bytes(zipfile.ZipFile(sys.argv[1]).read("frame_00000000.png"))',zip,png]);
 const output=decode(png);assert.ok(matches(output,30),JSON.stringify(output));assert.equal(output[7][1],0);
 await setValue(0);await waitFrame(0);
 await open(docs[1]);await waitFrame(0,true);await add();await setValue(-30);await waitFrame(-30,true);
 await p.select('#ui-language','en');assert.equal(await p.$eval('[data-fx-type=lensWarp] legend',n=>n.textContent),'Lens distortion and correction');
 const rendered=decode(await render('#project-export'));assert.ok(matches(rendered,-30,true),JSON.stringify(rendered));
 assert.deepEqual(c.errors,[]);
 console.log('FX-14 verified analytic square-pixel grid, both directions, transparent/outside, bypass, save/reopen, PNG and MP4:',JSON.stringify({positive,negative,output,rendered}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
