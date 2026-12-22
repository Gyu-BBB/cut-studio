// Run with PUPPETEER_CORE=/path/to/puppeteer-core node qa/sampled_blur_browser.cjs
const {spawn,execFileSync}=require('node:child_process');
const assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const puppeteer=require(process.env.PUPPETEER_CORE||'puppeteer-core');
const APP=path.resolve(__dirname,'..'),tmp=fs.mkdtempSync(path.join(os.tmpdir(),'cs-sampled-blur-'));
const dl=path.join(tmp,'downloads'), data=path.join(tmp,'data'), W=1280,H=720;
fs.mkdirSync(dl);
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const server=spawn('python3',[path.join(APP,'server.py'),'--port','0'],{cwd:APP,env:{...process.env,CUT_STUDIO_DATA:data,TMPDIR:tmp,PYTHONDONTWRITEBYTECODE:'1'}});
const url=new Promise((resolve,reject)=>{
 let out='';
 const timer=setTimeout(()=>reject(new Error('Cut Studio startup timeout')),15000);
 server.on('exit',code=>{clearTimeout(timer);reject(new Error('server exited '+code));});
 server.on('error',err=>{clearTimeout(timer);reject(err);});
 server.stderr.on('data',d=>process.stderr.write(d));
 server.stdout.on('data',d=>{out+=d.toString();const m=out.match(/http:\/\/127\.0\.0\.1:\d+\//);if(m){clearTimeout(timer);resolve(m[0]);}});
});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function fixture(filename){
 const src=Buffer.alloc(W*H*4);
 const box=(left,top,right,bottom,rgba)=>{for(let y=top;y<bottom;y++)for(let x=left;x<right;x++)src.set(rgba,(y*W+x)*4);};
 box(373,290,400,353,[40,245,30,0]); // invisible green must never pollute a red edge
 box(400,300,424,328,[242,18,22,128]);box(898,345,927,375,[242,18,22,180]);
 execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgba','-video_size',W+'x'+H,'-i','-',
   '-frames:v','1','-c:v','png',filename],{input:src});
}
function pixels(file){
 const raw=execFileSync(ff,['-v','error','-i',file,'-frames:v','1','-vf','format=rgba','-f','rawvideo','-'],{maxBuffer:W*H*5});
 assert.equal(raw.length,W*H*4);
 return (x,y)=>[...raw.subarray((y*W+x)*4,(y*W+x+1)*4)];
}
function trace(px,x,y,lo=12){
 const p=px(x,y);assert.ok(p[3]>=lo&&p[3]<200&&p[0]>200&&p[1]<60&&p[2]<60,JSON.stringify({x,y,p,lo}));
}
function clear(px,x,y){
 assert.ok(px(x,y)[3]<4,JSON.stringify({x,y,p:px(x,y)}));
}
let browser;
(async()=>{try{
 const base=await url, picture=path.join(tmp,'fixture.png');fixture(picture);
 browser=await puppeteer.launch({headless:true,userDataDir:path.join(tmp,'chrome'),
  executablePath:process.env.CHROME||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  args:['--disable-background-networking','--enable-unsafe-swiftshader']});
 const p=await browser.newPage(), errors=[];
 p.on('pageerror',e=>errors.push(e.message));
 await p.setViewport({width:1450,height:960});
 const cdp=await p.createCDPSession();
 await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dl,eventsEnabled:true});
 const post=async(route,body,filename)=>fetch(base+route,{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},
   body:filename?body:JSON.stringify(body)});
 const added=await post('api/assets',fs.readFileSync(picture),'fixture.png');assert.equal(added.status,201);
 const {asset}=await added.json(),fixtureId='sampled-blur-proof';
 const saved=await post('api/save',{version:1,id:fixtureId,name:fixtureId,width:W,height:H,fps:30,
   tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],
   clips:[{id:'image',kind:'image',assetId:asset.id,trackId:'v',start:0,duration:.5}]});assert.ok(saved.ok);
 await p.goto(base,{waitUntil:'networkidle0'});
 await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),fixtureId);await p.reload({waitUntil:'networkidle0'});
 await p.waitForSelector('.tl-clip');await p.focus('.tl-clip');await p.keyboard.press('Enter');
 await p.waitForSelector('#fx-add',{timeout:5000}).catch(e=>{throw Error(JSON.stringify({errors,cause:String(e)}));});
 const num=async (selector,value)=>{
   await p.$eval(selector,(el,v)=>{el.value=String(v);el.dispatchEvent(new Event('change',{bubbles:true}));},value);
 };
 await num('[data-clip-field="duration"]',.5);
 const add=async (kind)=>{await p.select('#fx-type',kind);await p.click('#fx-add');await p.waitForSelector('.fx-row[data-fx-type="'+kind+'"]');};
 const set=async(kind,key,value)=>num('.fx-row[data-fx-type="'+kind+'"] [data-fx-field="'+key+'"]',value);
 const download=async click=>{
   const before=new Set(fs.readdirSync(dl));
   await click();
   for(let i=0;i<250;i++){
     const name=fs.readdirSync(dl).find(f=>!before.has(f)&&!f.endsWith('.crdownload')&&!f.startsWith('.'));
     if(name)return path.join(dl,name);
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
   const file=await download(()=>p.click('#export-link'));
   const meta=JSON.parse(execFileSync(probe,['-v','error','-select_streams','v','-show_streams','-of','json',file])).streams[0];
   assert.equal(meta.codec_tag_string,'ap4h');assert.match(meta.pix_fmt,/^yuva444p/);
   return pixels(file);
 };
 await add('directionalBlur');
 await set('directionalBlur','length',48);
 const horizP=await png(), horizM=await mov();
 for(const px of [horizP,horizM]){trace(px,387,315);clear(px,412,288);clear(px,10,10);}
 await set('directionalBlur','angle',90);
 const vert=await png();
 trace(vert,412,288);clear(vert,387,315);
 await p.click('.fx-row[data-fx-type="directionalBlur"] [data-fx-action="remove"]');
 await add('radialBlur');await set('radialBlur','strength',45);
 const radP=await png(),radM=await mov();
 for(const px of [radP,radM]){trace(px,1000,360);clear(px,880,360);clear(px,10,10);}
 await set('radialBlur','centerX',90);
 const center=await png();trace(center,803,360);clear(center,1000,360);
 await p.click('#project-save');
 await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
 const id=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
 const doc=JSON.parse(fs.readFileSync(path.join(data,'projects',id+'.cutstudio.json'),'utf8'));
 assert.deepEqual(doc.clips[0].effects,[{type:'radialBlur',enabled:true,centerX:90,centerY:50,strength:45}]);
 const preset=await p.evaluate(async doc=>{
   const post=async(url,body)=>await (await fetch(url,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(body)})).json();
   const exported=await post('/api/preset/export',{clip:doc.clips[0],name:'blur'});
   return await post('/api/preset/apply',exported.preset);
 },doc);
 assert.deepEqual(preset.patch.effects,doc.clips[0].effects);
 await p.select('#ui-language','en');
 assert.match(await p.$eval('.fx-row[data-fx-type="radialBlur"] legend',e=>e.textContent),/Radial blur/);
 // Radius 272 around (640,360): ±30° should move along the arc,
 // unlike zoom's straight horizontal ray. Center adjustment breaks symmetry.
 await p.click('.fx-row[data-fx-type="radialBlur"] [data-fx-action="remove"]');
 await add('spinBlur');await set('spinBlur','spinDegrees',60);
 const spun=await png(), spunMovie=await mov();
 for(const px of [spun,spunMovie]){
   trace(px,876,224);trace(px,876,496);
   clear(px,1000,360);clear(px,874,360);clear(px,10,10);
 }
 for(const [x,y] of [[876,224],[876,496]])assert.ok(Math.abs(spun(x,y)[3]-spunMovie(x,y)[3])<=3);
 await p.click('#project-save');
 await p.waitForFunction(()=>/저장했어요|[Ss]aved/.test(document.querySelector('#project-status').textContent));
 const spinDoc=JSON.parse(fs.readFileSync(path.join(data,'projects',id+'.cutstudio.json'),'utf8'));
 assert.deepEqual(spinDoc.clips[0].effects,[{type:'spinBlur',enabled:true,centerX:50,centerY:50,spinDegrees:60}]);
 await p.reload({waitUntil:'domcontentloaded'});await p.waitForSelector('.tl-clip');await p.focus('.tl-clip');await p.keyboard.press('Enter');await p.waitForSelector('.fx-row[data-fx-type=spinBlur]');
 assert.deepEqual((await png())(876,224),spun(876,224));
 await set('spinBlur','centerX',75);
 const movedSpin=await png();clear(movedSpin,876,224);
 await set('spinBlur','spinDegrees',0);
 const bypass=await png();clear(bypass,876,224);trace(bypass,912,360,150);
 console.log('Spin blur arc matches alpha MOV and PNG:',{upper:spun(876,224),lower:spun(876,496),mov:spunMovie(876,224)});
 assert.deepEqual(errors,[]);
 console.log('PASS real Cut Studio selections, PNG alpha and red edges / angles / radial center movement, ProRes 4444 RGBA direction and zoom, preset roundtrip.',{horizP:horizP(387,315),horizM:horizM(387,315),radP:radP(1000,360),radM:radM(1000,360),moved:center(803,360)});
}finally{
 if(browser)await browser.close();
 if(server.exitCode===null){const done=new Promise(r=>server.once('exit',r));server.kill('SIGINT');await done;}
 fs.rmSync(tmp,{recursive:true,force:true});
}})().catch(err=>{console.error(err);process.exitCode=1});
