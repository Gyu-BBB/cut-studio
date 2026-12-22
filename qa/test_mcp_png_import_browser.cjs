'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const run=(...args)=>execFileSync(py,['-B','qa/test_mcp_png_import.py',...args],
  {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:35000});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const w=1280,h=720, downloads=path.join(c.store,'downloads');
  fs.mkdirSync(downloads);
  const cdp=await p.createCDPSession();await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  for(const d of ['projects','media'])fs.chmodSync(path.join(c.store,d),0o700);
  const staged=path.join(c.store,'mcp-media-import');fs.mkdirSync(staged,{mode:0o700});
  const bg=path.join(c.store,'bg.png');run('--fixture','0',bg);
  const before=fs.readdirSync(path.join(c.store,'media')).sort();
  const rejected=path.join(staged,'4'.repeat(32)+'.png');fs.copyFileSync(bg,rejected);fs.chmodSync(rejected,0o600);
  assert.equal(JSON.parse(run('--register',c.store,'4'.repeat(32))),null);
  assert.deepEqual(fs.readdirSync(path.join(c.store,'media')).sort(),before);
  const cases=[];
  for(const n of [1,2]){
   const token=String(n).repeat(32), src=path.join(staged,token+'.png');run('--fixture',String(n),src);fs.chmodSync(src,0o600);
   const bytes=fs.readFileSync(src);
   const a=JSON.parse(run('--register',c.store,token));
   assert.deepEqual([a.width,a.height],[w,h]);
   const native=path.join(c.store,'media',a.id+'.png');
   assert.equal(fs.statSync(native).mode&0o777,0o600);
   assert.deepEqual(fs.readFileSync(native),bytes);assert.deepEqual(fs.readFileSync(src),bytes);
   cases.push({n,src,a});
  }
  await p.goto(c.info,{waitUntil:'networkidle0'});
  function post(type,id){
   return fetch(c.info+'api/assets/attach-approved-'+type,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
    body:JSON.stringify({assetId:id})});
  }
  assert.equal((await post('video',cases[0].a.id)).status,404);
  async function newProject(name){
   await p.click('#project-new');await p.waitForSelector('#new-overlay[open]');
   await p.$eval('#new-project-form [name=name]',(e,name)=>e.value=name,name);
   await p.select('#new-project-form [name=profile]','1280x720');
   await p.click('#new-project-form button[type=submit]');
   await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},name);
  }
  async function upload(file){
   const before=await p.$$eval('.asset-card',n=>n.map(e=>e.dataset.assetId));
   const response=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/assets');
   await (await p.$('#media-input')).uploadFile(file);
   assert.equal((await response).status(),201);
   await p.waitForFunction(old=>[...document.querySelectorAll('.asset-card')].some(e=>!old.includes(e.dataset.assetId)),{},before);
   return p.$$eval('.asset-card',(n,old)=>n.find(e=>!old.includes(e.dataset.assetId)).dataset.assetId,before);
  }
  async function place(id,track){
   const sel='.asset-card[data-asset-id="'+id+'"] .asset-add';
   await p.waitForSelector(sel);
   await p.click('.tl-track[data-track-id="'+track+'"] .tl-track-name');
   await p.$eval(sel,e=>e.click());
   await p.waitForSelector('.tl-track[data-track-id="'+track+'"] .tl-clip[data-kind=image]');
  }
  const decode=file=>execFileSync(ff,['-v','error','-threads','1','-i',file,'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],{maxBuffer:w*h*5,timeout:10000});
  async function frame(){
   for(const n of fs.readdirSync(downloads))if(n.endsWith('.png'))fs.unlinkSync(path.join(downloads,n));
   await p.click('#export-frame-png');
   for(let i=0;i<200;i++){
    const f=fs.readdirSync(downloads).find(n=>n.endsWith('.png'));
    if(f)return decode(path.join(downloads,f));
    await sleep(50);
   }
   throw new Error('PNG download not completed');
  }
  const pixel=(bytes,x,y)=>Array.from(bytes.subarray((y*w+x)*4,(y*w+x)*4+4));
  for(const {src,a,n} of cases){
   const color=n===1?[210,25,31]:[15,65,240], alpha=n===1?96:172;
   const name='MCP PNG Alpha '+n;
   await newProject(name);
   await place(await upload(bg),'v1');
   await p.click('#attach-approved-video');await p.waitForSelector('#attach-approved-dialog[open]');
   await p.select('#attach-approved-kind','image');await p.type('#attach-approved-id',a.id);
   await p.click('#attach-approved-submit');await place(a.id,'v2');
   const saving=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');assert.equal((await saving).status(),200);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(name=>document.querySelector('#project-name').value===name&&document.querySelectorAll('.tl-clip[data-kind=image]').length===2,{},name);
   const oracle=color.map((x,i)=>(x*alpha+[32,210,80][i]*(255-alpha))/255);
   await p.waitForFunction(expected=>{
    const c=document.querySelector('#viewer-canvas').getContext('2d');
    const outside=Array.from(c.getImageData(20,20,1,1).data), mid=Array.from(c.getImageData(640,360,1,1).data);
    return outside.slice(0,3).every((x,i)=>Math.abs(x-[32,210,80][i])<=2)
      && mid.slice(0,3).every((x,i)=>Math.abs(x-expected[i])<=2);
   },{timeout:12000},oracle);
   const mcp=await frame();
   assert.deepEqual(pixel(mcp,20,20),[32,210,80,255]);
   const mixed=pixel(mcp,640,360);
   assert.equal(mixed[3],255);
   assert.ok(mixed.slice(0,3).every((x,i)=>Math.abs(x-(color[i]*alpha+[32,210,80][i]*(255-alpha))/255)<=2),JSON.stringify(mixed));
   await p.click('.tl-track[data-track-id="v1"] .tl-track-mute');
   const transparent=await frame();
   assert.equal(pixel(transparent,20,20)[3],0);
   assert.equal(pixel(transparent,640,360)[3],alpha);
   await p.click('.tl-track[data-track-id="v1"] .tl-track-mute');
   await newProject('Ordinary PNG Alpha '+n);
   await place(await upload(bg),'v1');await place(await upload(src),'v2');
   assert.deepEqual(await frame(),mcp);
   await p.click('.tl-track[data-track-id="v1"] .tl-track-mute');
   assert.deepEqual(await frame(),transparent);
  }
  assert.deepEqual(c.errors,[]);
  console.log('MED-02: two approved RGBA PNGs kept bytes, actual Chrome save/reopen and background alpha; all decoded PNG pixels matched ordinary import.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
