// Run with PUPPETEER_CORE=/path/to/node_modules/puppeteer-core node qa/prores_alpha_check.cjs
const {spawn,execFileSync}=require('node:child_process');
const assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const puppeteer=require(process.env.PUPPETEER_CORE||'puppeteer-core');
const cwd=path.resolve(__dirname,'..'),tmp=fs.mkdtempSync(path.join(os.tmpdir(),'cs-alpharender-qa-'));
const data=path.join(tmp,'data'), downloads=path.join(tmp,'downloads');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const W=1280,H=720,sleep=ms=>new Promise(r=>setTimeout(r,ms));
fs.mkdirSync(downloads);
const server=spawn('python3',[path.join(cwd,'server.py'),'--port','0'],{cwd,env:{...process.env,CUT_STUDIO_DATA:data,TMPDIR:tmp,PYTHONDONTWRITEBYTECODE:'1'}});
let browser;
const url=new Promise((resolve,reject)=>{
 let out='';
 const timer=setTimeout(()=>reject(new Error('Cut Studio server timeout')),15000);
 server.on('exit',code=>{clearTimeout(timer);reject(new Error('server exited '+code));});
 server.on('error',error=>{clearTimeout(timer);reject(error);});
 server.stderr.on('data',chunk=>process.stderr.write(chunk));
 server.stdout.on('data',chunk=>{
   out+=chunk.toString();const m=out.match(/http:\/\/127\.0\.0\.1:\d+\//);
   if(m){clearTimeout(timer);resolve(m[0]);}
 });
});
function png(boxes) {
 const pixels=Buffer.alloc(W*H*4);
 for(const [x1,y1,x2,y2,color] of boxes)
   for(let y=y1;y<y2;y++)for(let x=x1;x<x2;x++)pixels.set(color,(y*W+x)*4);
 return execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgba','-video_size',W+'x'+H,'-i','-',
   '-frames:v','1','-c:v','png','-f','image2pipe','-'],{input:pixels,maxBuffer:W*H*5});
}
function frame(file, time){
 const rgba=execFileSync(ff,['-v','error','-ss',String(time),'-i',file,'-frames:v','1','-vf','format=rgba','-f','rawvideo','-'],
   {maxBuffer:W*H*5});
 assert.equal(rgba.length,W*H*4);
 return (x,y)=>Array.from(rgba.subarray((y*W+x)*4,(y*W+x+1)*4));
}
const alpha=(px,i,j,target,tol=4)=>assert.ok(Math.abs(px(i,j)[3]-target)<=tol,JSON.stringify({i,j,target,actual:px(i,j)}));
(async()=>{
try{
 const base=await url;
 const request=async(route,body,filename)=>{
   const r=await fetch(base+route,{method:'POST',headers:{'X-Cut-Studio':'local',
      'Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},
      body:filename?body:JSON.stringify(body)});
   const d=await r.json();assert.ok(r.ok,JSON.stringify(d));return d;
 };
 const upload=async(name,boxes)=>(await request('api/assets',png(boxes),name+'.png')).asset;
 const lower=await upload('blue',[[140,400,270,570,[20,80,220,255]]]);
 const upper=await upload('key-red-mask',[
   [75,40,235,185,[0,255,0,255]],[365,50,560,170,[230,20,30,128]],
   [830,68,1000,160,[245,245,245,255]], [145,418,255,552,[230,20,30,128]]
 ]);
 const old=await upload('wipe-old',[[210,230,350,470,[240,10,10,128]]]);
 const next=await upload('wipe-new',[[90,230,1180,470,[20,240,40,128]]]);
 const common={version:1,width:W,height:H,fps:30,tracks:[{id:'v1',name:'Lower',type:'visual',muted:false},{id:'v2',name:'Upper',type:'visual',muted:false}]};
 const clip=(id,assetId,trackId,start,length,extra={})=>({id,assetId,trackId,kind:'image',start,duration:length,...extra});
 const alphaProject={...common,id:'alpha-frames',name:'Alpha Frames QA',assets:[lower,upper],
   clips:[clip('lower',lower.id,'v1',0,1.6),clip('upper',upper.id,'v2',0,1.6,{fadeIn:.4,
     effects:[{type:'chromaKey',enabled:true,keyColor:'#00ff00',tolerance:10,softness:0,spill:0}],
     maskShape:'rectangle',maskX:.4,maskY:.5,maskWidth:.72,maskHeight:.92})],
   exportRange:{in:.4,out:1.2}};
 const transitionProject={...common,id:'alpha-wipe',name:'Alpha Wipe QA',assets:[old,next],
   clips:[clip('old',old.id,'v1',0,1.4),clip('new',next.id,'v1',.6,1.4,{transition:{kind:'wipeLeft',fromId:'old',duration:.8}})]};
 const dipProject={...transitionProject,id:'alpha-dip',name:'Unsupported Alpha Dip QA',clips:[
   transitionProject.clips[0],{...transitionProject.clips[1],transition:{kind:'dipWhite',fromId:'old',duration:.8}}]};
 const cancelProject={...alphaProject,id:'alpha-cancel',name:'Cancel Alpha QA',exportRange:{},
   clips:alphaProject.clips.map(clip=>({...clip,duration:32}))};
 for(const doc of [alphaProject,transitionProject,dipProject,cancelProject])await request('api/save',doc);
 browser=await puppeteer.launch({headless:true,userDataDir:path.join(tmp,'chrome'),executablePath:process.env.CHROME||
   '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',args:['--disable-background-networking','--disable-component-update']});
 const p=await browser.newPage(), errors=[];
 p.on('pageerror',e=>errors.push(e.message));
 await p.setViewport({width:1344,height:900});
 const cdp=await p.createCDPSession();
 await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads,eventsEnabled:true});
 await p.goto(base,{waitUntil:'networkidle0'});
 const open=async (id,title)=>{
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(t=>document.querySelector('#project-name').value===t,{},title);
 };
 const choose=async mode=>{
   await p.click('#export-format-open');
   await p.click('#export-format-form input[value="'+mode+'"]');
   await p.click('#export-format-form button[type=submit]');
 };
 const output=async (trigger,dur,format)=>{
   const before=new Set(fs.readdirSync(downloads));
   await p.click(trigger);
   await p.waitForFunction(()=>!document.querySelector('#export-link').hidden||document.querySelector('#project-status').dataset.state==='error',{timeout:90000});
   if(await p.$eval('#export-link',e=>e.hidden))throw Error(await p.$eval('#export-status',e=>e.textContent));
   const name=await p.$eval('#export-link',e=>e.download);
   assert.ok(name.endsWith('.mov'));
   await p.click('#export-link');
   const file=path.join(downloads,name);
   for(let i=0;i<100&&!fs.existsSync(file);i++)await sleep(80);
   assert.ok(fs.existsSync(file)&&!before.has(name));
   const report=JSON.parse(execFileSync(probe,['-v','error','-show_streams','-show_format','-of','json',file]));
   const v=report.streams.find(s=>s.codec_type==='video'),a=report.streams.find(s=>s.codec_type==='audio');
   assert.equal(v.codec_name,'prores');assert.equal(v.profile,format);
   assert.equal(v.codec_tag_string,format==='4444'?'ap4h':'apcn');
   assert.ok(format==='4444'?/^yuva444p(10|12|16)le$/.test(v.pix_fmt):v.pix_fmt==='yuv422p10le',v.pix_fmt);
   assert.equal(a.codec_name,'pcm_s24le');assert.equal(a.sample_rate,'48000');assert.equal(a.channels,2);
   assert.ok(Math.abs(Number(report.format.duration)-dur)<.06,report.format.duration);
   execFileSync(ff,['-v','error','-xerror','-i',file,'-f','null','-']);
   return file;
 };
 await open(alphaProject.id,alphaProject.name);
 await choose('prores4444Alpha');
 assert.equal(await p.$eval('#project-export',e=>e.getAttribute('aria-label')),'투명 MOV 내보내기');
 await p.select('#ui-language','en');
 assert.equal(await p.$eval('#project-export',e=>e.getAttribute('aria-label')),'Export transparent MOV');
 const full=await output('#project-export',1.6,'4444');
 const px=frame(full,.8);
 alpha(px,20,20,0);             // uncovered backdrop
 alpha(px,140,100,0);           // solid green keyed away inside the mask
 alpha(px,420,100,128);         // straight alpha source patch
 alpha(px,900,100,255);         // opaque material inside the mask
 alpha(px,990,100,0);           // the same material cut by the mask
 alpha(px,190,480,255);         // semi-transparent source over blue
 const mix=px(190,480), straight=px(420,100);
 assert.ok(straight[0]>210&&straight[1]<40&&straight[2]<45,JSON.stringify(straight));
 assert.ok(Math.abs(mix[0]-125)<14&&Math.abs(mix[1]-50)<14&&Math.abs(mix[2]-125)<14,JSON.stringify(mix));
 alpha(frame(full,.2),420,100,64,8); // existing opacity fade multiplies source alpha
 await p.click('#sequence-marks');
 const ranged=await output('#range-export',.8,'4444');
 alpha(frame(ranged,0),420,100,128);
 await choose('prores422');const opaque=await output('#project-export',1.6,'Standard');
 const opaquePx=frame(opaque,.8);
 alpha(opaquePx,20,20,255);
 assert.ok(Math.max(...opaquePx(20,20).slice(0,3))<10);
 await open(transitionProject.id,transitionProject.name);
 await choose('prores4444Alpha');
 const wig=await output('#project-export',2,'4444');
 const mid=frame(wig,1), after=frame(wig,1.6);
 alpha(mid,150,345,128);alpha(mid,980,345,0);alpha(mid,265,345,192,8);alpha(after,980,345,128);
 assert.ok(mid(150,345)[1]>210);
 await open(dipProject.id,dipProject.name);
 const files=fs.readdirSync(path.join(data,'exports')).length;
 await p.click('#project-export');
 await p.waitForFunction(()=>document.querySelector('#project-status').dataset.state==='error',{timeout:30000});
 assert.match(await p.$eval('#export-status',e=>e.textContent),/cannot use dip to black or white/i);
 assert.equal(fs.readdirSync(path.join(data,'exports')).length,files);
 assert.ok(await p.$eval('#export-link',e=>e.hidden));
 await open(cancelProject.id,cancelProject.name);
 await p.click('#project-export');
 await p.waitForSelector('#export-cancel:not([hidden])');
 await p.click('#export-cancel');
 await p.waitForFunction(()=>document.querySelector('#export-status').textContent==='Export cancelled.',{timeout:30000});
 assert.equal(fs.readdirSync(path.join(data,'exports')).length,files);
 assert.ok(await p.$eval('#export-link',e=>e.hidden));
 assert.deepEqual(errors,[]);
 console.log('PASS Chrome MOV full/range: true alpha, source-over, keying, mask, fade, same-track wipe and explicit dip rejection, and cancellation. ProRes 422 stays opaque.',{straight,mix});
}finally{
 if(browser)await browser.close();
 if(server.exitCode===null){const closed=new Promise(r=>server.once('exit',r));server.kill('SIGINT');await closed;}
 fs.rmSync(tmp,{recursive:true,force:true});
}
})().catch(e=>{console.error(e);process.exitCode=1});
