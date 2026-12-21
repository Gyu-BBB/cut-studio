// Mac: PUPPETEER_CORE=/path/to/puppeteer-core node qa/vector_histogram_browser.cjs
const {spawn,execFileSync}=require('node:child_process');
const assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const puppeteer=require(process.env.PUPPETEER_CORE||'puppeteer-core');
const APP=path.resolve(__dirname,'..'),tmp=fs.mkdtempSync(path.join(os.tmpdir(),'cs-vectors-qa-'));
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', W=1280,H=720;
const server=spawn('python3',[path.join(APP,'server.py'),'--port','0'],{cwd:APP,
 env:{...process.env,CUT_STUDIO_DATA:path.join(tmp,'data'),TMPDIR:tmp,PYTHONDONTWRITEBYTECODE:'1'}});
const url=new Promise((resolve,reject)=>{
 let out='';const timer=setTimeout(()=>reject(new Error('Cut Studio startup timeout')),15000);
 server.on('exit',code=>{clearTimeout(timer);reject(new Error('server exited '+code));});
 server.on('error',err=>{clearTimeout(timer);reject(err);});
 server.stderr.on('data',d=>process.stderr.write(d));
 server.stdout.on('data',d=>{out+=d.toString();const m=out.match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);resolve(m[0]);}});
});
const A=[40,110,212], B=[224,146,30], C=[156,156,156], D=[20,220,36];
function png(patches){
 const raw=Buffer.alloc(W*H*3);
 for(let y=0;y<H;y++)for(let x=0;x<W;x++){
  const sw=patches.find(([end])=>x<end)[1];raw.set(sw,(y*W+x)*3);
 }
 return execFileSync(ff,['-v','error','-f','rawvideo','-pix_fmt','rgb24','-s',W+'x'+H,'-i','-',
  '-frames:v','1','-c:v','png','-f','image2pipe','-'],{input:raw,maxBuffer:W*H*4});
}
let browser;
(async()=>{try{
 const base=await url;
 const request=async(route,body,filename)=>{
   const r=await fetch(base+route,{method:'POST',headers:{'X-Cut-Studio':'local',
      'Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},
      body:filename?body:JSON.stringify(body)});
   const doc=await r.json();assert.ok(r.ok,JSON.stringify(doc));return doc;
 };
 const upload=async(name,patches)=>(await request('api/assets',png(patches),name+'.png')).asset;
 const left=await upload('scope-patches',[[640,A],[1066,B],[1280,C]]);
 const next=await upload('second-frame',[[1280,D]]);
 await request('api/save',{version:1,width:W,height:H,fps:30,id:'scope-patches-project',name:'Scope patches QA',
  tracks:[{id:'v1',name:'Patches',type:'visual',muted:false}],assets:[left,next],clips:[
   {id:'first',trackId:'v1',kind:'image',assetId:left.id,start:0,duration:1.1},
   {id:'second',trackId:'v1',kind:'image',assetId:next.id,start:1.1,duration:1.8}
  ]});
 browser=await puppeteer.launch({headless:true,userDataDir:path.join(tmp,'chrome'),
  executablePath:process.env.CHROME||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  args:['--disable-background-networking','--disable-component-update']});
 const p=await browser.newPage(), errors=[];
 p.on('pageerror',e=>errors.push(e.message));
 await p.setViewport({width:1400,height:950});
 await p.goto(base,{waitUntil:'networkidle0'});
 await p.evaluate(()=>localStorage.setItem('cutStudioLast','scope-patches-project'));
 await p.reload({waitUntil:'networkidle0'});
 await p.waitForFunction(()=>document.querySelector('#project-name').value==='Scope patches QA');
 assert.ok(await p.$eval('#cs-scopes',e=>e.hidden));
 await p.click('#cs-scopes-toggle');
 assert.equal(await p.$eval('#cs-scopes-plot',e=>e.getAttribute('aria-label')),'휘도 파형');
 const waitText=async str=>p.waitForFunction(s=>document.querySelector('#cs-scopes-summary').textContent===s,{timeout:8000},str);
 // Existing waveform stops are exact display percentages for these particular patches.
 await waitText('휘도 분포: 하위 1% 40%, 상위 1% 61%');
 await p.select('#cs-scopes-mode','rgb');
 assert.equal(await p.$eval('#cs-scopes-plot',e=>e.getAttribute('aria-label')),'RGB 퍼레이드');
 const occupied=async(x,y,w=1,h=1)=>p.$eval('#cs-scopes-plot',(n,[x,y,w,h])=>{
   const d=n.getContext('2d').getImageData(x,y,w,h).data;return Array.from({length:w*h},(_,k)=>[d[k*4],d[k*4+1],d[k*4+2]]);
 },[x,y,w,h]);
 const select=async(name)=>p.select('#cs-scopes-mode',name);
 await select('hist');
 assert.equal(await p.$eval('#cs-scopes-plot',e=>e.getAttribute('aria-label')),'RGB 히스토그램');
 await waitText('빈 최고값: R 40 · G 110 · B 212');
 // Code values 0..255 are evenly distributed across x=35..502. The channel
 // occupying half the input should extend to the top; a third cannot reach that height.
 const hist=(code)=>Math.floor(35+(code+.5)*(502-35)/256);
 const red=(rgb)=>rgb[0]>128&&rgb[0]>rgb[1]*1.35&&rgb[0]>rgb[2]*1.25;
 const green=(rgb)=>rgb[1]>128&&rgb[1]>rgb[0]*1.35;
 const blue=(rgb)=>rgb[2]>128&&rgb[2]>rgb[0]*1.35;
 assert.ok((await occupied(hist(A[0]),29)).some(red));
 assert.ok((await occupied(hist(A[1]),29)).some(green));
 assert.ok((await occupied(hist(A[2]),29)).some(blue));
 assert.ok(!(await occupied(hist(B[0]),29)).some(red));
 assert.ok((await occupied(hist(B[0]),61)).some(red));
 assert.ok(!(await occupied(hist(77),65)).some(red));
 await select('vector');
 assert.equal(await p.$eval('#cs-scopes-plot',e=>e.getAttribute('aria-label')),'벡터스코프');
 await waitText('중성에 가까운 표본: 16.7%');
 const isTrace=rgb=>rgb[0]>160&&rgb[1]>190&&rgb[2]>194;
 // Independently compute signed chroma with a 3x3 BT.709 full-range matrix:
 // Cb = -.114572 R - .385428 G + .5 B, Cr = .5 R - .454153 G - .045847 B.
 const projected=([r,g,b])=>[110+182*(-.114572*r-.385428*g+.5*b)/255,
                            110-182*(.5*r-.454153*g-.045847*b)/255];
 for(const rgb of [A,B,C]){
   const [x,y]=projected(rgb);
   assert.ok((await occupied(Math.floor(x)-2,Math.floor(y)-2,5,5)).some(isTrace),JSON.stringify({rgb,x,y}));
 }
 // The 75% green reference is a green frame at the independently derived location.
 const [gx,gy]=projected([0,.75*255,0]);
 assert.ok((await occupied(Math.floor(gx)-5,Math.floor(gy)-5,11,11)).some(green));
 const [x0,y0]=projected(D);
 assert.ok(!(await occupied(Math.floor(x0)-2,Math.floor(y0)-2,5,5)).some(isTrace));
 const [pw,ph]=await p.$eval('#cs-scopes-plot',n=>{const r=n.getBoundingClientRect();return [r.width,r.height]});
 assert.ok(Math.abs(pw-ph)<=1);
 await p.click('#playback-toggle');
 await waitText('중성에 가까운 표본: 0.0%');
 assert.ok((await occupied(Math.floor(x0)-2,Math.floor(y0)-2,5,5)).some(isTrace));
 await p.click('#playback-toggle');
 await p.select('#ui-language','en');
 assert.equal(await p.$eval('#cs-scopes-mode option[value=hist]',e=>e.textContent),'RGB histogram');
 assert.equal(await p.$eval('#cs-scopes-plot',e=>e.getAttribute('aria-label')),'Vectorscope');
 await waitText('Near-neutral samples: 0.0%');
 await p.click('#seek-start');
 await waitText('Near-neutral samples: 16.7%');
 await p.setViewport({width:1024,height:720});
 assert.equal(await p.$eval('#cs-scopes-toggle',e=>e.getAttribute('aria-expanded')),'true');
 await p.click('#cs-scopes-toggle');assert.ok(await p.$eval('#cs-scopes',e=>e.hidden));
 assert.deepEqual(errors,[]);
 console.log('PASS real Mac Chrome composite patches: RGB bin x/background/shared height; BT.709 vector/sign/neutral and independent 75% reference; live playback, paused seek, languages, prior waveform/parade, and closed state.');
}finally{
 if(browser)await browser.close();
 if(server.exitCode===null){const close=new Promise(r=>server.once('exit',r));server.kill('SIGINT');await close;}
 fs.rmSync(tmp,{recursive:true,force:true});
}})().catch(e=>{console.error(e);process.exitCode=1});
