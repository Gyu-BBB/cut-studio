// Mac: PUPPETEER_CORE=/path/to/puppeteer-core node qa/sdr_grade_browser.cjs
const {spawn,execFileSync}=require('node:child_process');
const assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const puppeteer=require(process.env.PUPPETEER_CORE||'puppeteer-core');
const APP=path.resolve(__dirname,'..'),tmp=fs.mkdtempSync(path.join(os.tmpdir(),'cs-grade-qa-'));
const dl=path.join(tmp,'downloads'),data=path.join(tmp,'data'),W=1280,H=720;
fs.mkdirSync(dl);
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const server=spawn('python3',[path.join(APP,'server.py'),'--port','0'],{cwd:APP,
 env:{...process.env,CUT_STUDIO_DATA:data,TMPDIR:tmp,PYTHONDONTWRITEBYTECODE:'1'}});
const url=new Promise((resolve,reject)=>{
 let out='';const timer=setTimeout(()=>reject(new Error('Cut Studio startup timeout')),20000);
 server.on('exit',code=>{clearTimeout(timer);reject(new Error('server exited '+code));});
 server.on('error',err=>{clearTimeout(timer);reject(err);});
 server.stderr.on('data',d=>process.stderr.write(d));
 server.stdout.on('data',d=>{out+=d.toString();const m=out.match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);resolve(m[0]);}});
});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const expectedPatch=[[200,360,[64,64,64,255]],[390,360,[128,128,128,180]],[580,360,[192,192,192,255]],
                     [770,360,[222,222,222,255]],[960,360,[80,130,160,255]]];
function makePicture(filename){
 const raw=Buffer.alloc(W*H*4);
 for(const [cx,cy,rgba] of expectedPatch)
 for(let y=cy-70;y<cy+70;y++)for(let x=cx-70;x<cx+70;x++)raw.set(rgba,(y*W+x)*4);
 execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgba','-video_size',W+'x'+H,'-i','-',
  '-frames:v','1','-c:v','png',filename],{input:raw});
}
function pixels(file){
 const raw=execFileSync(ff,['-v','error','-i',file,'-frames:v','1','-vf','format=rgba','-f','rawvideo','-'],{maxBuffer:W*H*5});
 assert.equal(raw.length,W*H*4);
 return (x,y)=>[...raw.subarray((y*W+x)*4,(y*W+x+1)*4)];
}
function near(actual,want,tol=3){
 assert.ok(actual.every((v,i)=>Math.abs(v-want[i])<=tol),JSON.stringify({actual,want,tol}));
}
// Independent exposure prediction uses the standard sRGB EOTF/OETF at patch codes.
function evPatch(code,ev){
 const n=code/255,lin=n<=.04045?n/12.92:Math.pow((n+.055)/1.055,2.4);
 const x=Math.min(1,lin*Math.pow(2,ev));
 return Math.round(255*(x<=.0031308?12.92*x:1.055*Math.pow(x,1/2.4)-.055));
}
let browser;
(async()=>{try{
 const base=await url,picture=path.join(tmp,'grade-fixture.png');makePicture(picture);
 browser=await puppeteer.launch({headless:true,userDataDir:path.join(tmp,'chrome'),
  executablePath:process.env.CHROME||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  args:['--disable-background-networking','--enable-unsafe-swiftshader']});
 const p=await browser.newPage(),errors=[];p.on('pageerror',e=>errors.push(e.message));
 await p.setViewport({width:1490,height:960});
 const cdp=await p.createCDPSession();
 await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dl,eventsEnabled:true});
 await p.goto(base,{waitUntil:'networkidle0'});
 await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
 await (await p.$('#media-input')).uploadFile(picture);
 await p.waitForFunction(()=>document.querySelector('.asset-name')?.textContent==='grade-fixture.png');
 await p.click('.asset-add');await p.waitForSelector('#fx-add');
 const num=(size,value)=>p.$eval(size,(n,v)=>{n.value=String(v);n.dispatchEvent(new Event('change',{bubbles:true}));},value);
 await num('[data-clip-field=duration]',.5);
 const selectFx=async k=>{await p.select('#fx-type',k);await p.click('#fx-add');await p.waitForSelector('.fx-row[data-fx-type="'+k+'"]');};
 const grade=(k,v)=>num('.fx-row[data-fx-type=sdrGrade] [data-fx-field="'+k+'"]',v);
 const saved=async()=>{
   await p.click('#project-save');
   await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
   const id=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
   return JSON.parse(fs.readFileSync(path.join(data,'projects',id+'.cutstudio.json'),'utf8'));
 };
 const download=async action=>{
   const before=new Set(fs.readdirSync(dl));await action();
   for(let i=0;i<250;i++){
     const file=fs.readdirSync(dl).find(f=>!before.has(f)&&!f.endsWith('.crdownload')&&!f.startsWith('.'));
     if(file)return path.join(dl,file);
     if(i>8&&await p.$eval('#project-status',n=>n.dataset.state==='error'))throw Error(await p.$eval('#project-status',n=>n.textContent));
     await sleep(85);
   }
   throw Error(await p.$eval('#project-status',n=>n.textContent));
 };
 const png=async()=>{const f=await download(()=>p.click('#export-frame-png'));try{return pixels(f)}finally{fs.unlinkSync(f);}};
 const mov=async()=>{
   await p.click('#export-format-open');await p.click('input[value="prores4444Alpha"]');await p.click('#export-format-form button[type=submit]');
   await p.click('#project-export');
   await p.waitForFunction(()=>!document.querySelector('#export-link').hidden||document.querySelector('#project-status').dataset.state==='error',{timeout:45000});
   if(await p.$eval('#export-link',e=>e.hidden))throw Error(await p.$eval('#export-status',e=>e.textContent));
   const f=await download(()=>p.click('#export-link'));
   const meta=JSON.parse(execFileSync(probe,['-v','error','-select_streams','v','-show_streams','-of','json',f])).streams[0];
   assert.equal(meta.codec_tag_string,'ap4h');
   return pixels(f);
 };
 const baseline=await png();
 for(const [x,y,rgba] of expectedPatch)near(baseline(x,y),rgba,2);
 assert.equal(baseline(10,10)[3],0);
 await selectFx('sdrGrade');
 const zero=await png();
 for(const [x,y] of expectedPatch)near(zero(x,y),baseline(x,y),0);
 await grade('exposure',1);
 const eP=await png(),eF=await mov();
 for(const [x,y,[r,g,b,a]] of expectedPatch){
   const want=[evPatch(r,1),evPatch(g,1),evPatch(b,1),a];
   near(eP(x,y),want,3);near(eF(x,y),want,4);
 }
 assert.equal(eF(10,10)[3],0);
 await grade('exposure',0);await grade('temperature',75);
 const warm=await png();let mid=warm(390,360);
 assert.ok(mid[0]>mid[1]+15&&mid[1]>mid[2]+12,JSON.stringify(mid));
 await grade('temperature',0);await grade('tint',75);
 const tint=await png();mid=tint(390,360);
 assert.ok(mid[0]>mid[1]+18&&Math.abs(mid[0]-mid[2])<=2,JSON.stringify(mid));
 await grade('tint',0);await grade('highlights',-80);
 const high=await png();
 near(high(200,360),baseline(200,360),1);
 assert.ok(high(770,360)[0]<baseline(770,360)[0]-24,JSON.stringify(high(770,360)));
 await p.click('.fx-row[data-fx-type=sdrGrade] .fx-enabled');
 const off=await png();
 for(const [x,y] of expectedPatch)near(off(x,y),baseline(x,y),0);
 await p.click('.fx-row[data-fx-type=sdrGrade] .fx-enabled');
 await grade('highlights',0);await grade('temperature',75);
 // Reorder a noncommuting effect after saving; four poster levels vs warm combinations.
 await selectFx('posterize');
 await num('.fx-row[data-fx-type=posterize] [data-fx-field=levels]',4);
 const gradeFirst=await png();
 await p.click('.fx-row[data-fx-type=posterize] [data-fx-action=up]');
 const posterFirst=await png();
 assert.ok(Math.abs(gradeFirst(960,360)[2]-posterFirst(960,360)[2])>12);
 const doc=await saved();
 assert.equal(doc.clips[0].effects[0].type,'posterize');
 assert.equal(doc.clips[0].effects[1].temperature,75);
 await p.locator('.fx-row[data-fx-type=posterize] [data-fx-action=remove]').setTimeout(6000).click();
 const withoutLut=await png();
 const media=await saved();
 // Real 2³ imported LUT swaps red and blue and precedes the effect stack.
 let cube='LUT_3D_SIZE 2\n';
 for(const b of [0,1])for(const g of [0,1])for(const r of [0,1])cube+=b+' '+g+' '+r+'\n';
 const post=async(route,payload)=>{
   const r=await fetch(base+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(payload)});
   const doc=await r.json();assert.ok(r.ok,JSON.stringify(doc));return doc;
 };
 const lut=await post('api/lut',{name:'Swap red and blue',cube});
 media.clips[0].lutId=lut.id;media.clips[0].lutName=lut.name;
 await post('api/save',media);
 await p.reload({waitUntil:'networkidle0'});
 await p.waitForSelector('.tl-clip.kind-image');
 await p.click('.tl-clip.kind-image');
 await p.waitForSelector('.fx-row[data-fx-type=sdrGrade]');
 assert.equal(await p.$eval('.fx-row[data-fx-type=sdrGrade] [data-fx-field=temperature]',n=>n.value),'75');
 const lutFirst=await png(),lutMov=await mov();
 assert.ok(lutFirst(960,360)[0]>withoutLut(960,360)[0]+60);
 assert.ok(lutFirst(960,360)[0]>lutFirst(960,360)[2]+100,JSON.stringify(lutFirst(960,360)));
 near(lutFirst(960,360),lutMov(960,360),5);
 near(lutFirst(390,360),lutMov(390,360),5);
 await p.select('#ui-language','en');
 assert.match(await p.$eval('.fx-row[data-fx-type=sdrGrade] legend',n=>n.textContent),/Basic color correction/);
 assert.deepEqual(errors,[]);
 console.log('PASS SDR grade: real Chrome PNG and ProRes exposure patches, relative warm/tint, highlight selectivity, alpha, bypass, effect order, saved/reopened LUT before grade.',{expoP:eP(390,360),expoMOV:eF(390,360),lutP:lutFirst(960,360),lutMOV:lutMov(960,360),high:high(770,360)});
}finally{
 if(browser)await browser.close();
 if(server.exitCode===null){const close=new Promise(r=>server.once('exit',r));server.kill('SIGINT');await close;}
 fs.rmSync(tmp,{recursive:true,force:true});
}})().catch(e=>{console.error(e);process.exitCode=1});
