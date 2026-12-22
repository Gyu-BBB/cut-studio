// macOS, from the checkout root: CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_offline_transparent_psd_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',w=1280,h=720;
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const fixture=path.join(c.store,'synthetic-layer.png'),raw=Buffer.alloc(w*h*4), color=[32,144,224,128];
  for(let y=300;y<420;y++)for(let x=560;x<720;x++)raw.set(color,(y*w+x)*4);
  execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgba','-video_size',w+'x'+h,'-i','-','-frames:v','1','-threads','1',fixture],{input:raw});
  const downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
  const session=await p.createCDPSession();await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  const newProject=async name=>{
   await p.click('#project-new');await p.waitForSelector('#new-overlay[open]');
   await p.$eval('#new-project-form [name=name]',(n,value)=>{n.value=value;},name);
   await p.select('#new-project-form [name=profile]','1280x720');
   await p.click('#new-project-form button[type=submit]');
   await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},name);
  };
  const downloaded=async ext=>{
   for(let i=0;i<150;i++){
    const files=fs.readdirSync(downloads).filter(f=>f.endsWith(ext));
    if(files.length)return path.join(downloads,files.sort().at(-1));
    await sleep(50);
   }
   throw Error('Download did not finish: '+ext);
  };
  const rgba=async file=>{
   const bytes=execFileSync(ff,['-v','error','-i',file,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:w*h*5});
   assert.equal(bytes.length,w*h*4);
   const sample=(x,y)=>[...bytes.subarray((x+y*w)*4,(x+y*w)*4+4)];
   for(const [x,y] of [[560,300],[640,360],[719,419]]){
    const px=sample(x,y);
    assert.equal(px[3],128);
    assert.ok(px.slice(0,3).every((n,i)=>Math.abs(n-color[i])<=1),JSON.stringify(px));
   }
   for(const [x,y] of [[559,300],[720,420],[1,1]])assert.equal(sample(x,y)[3],0);
  };
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector(c.emptyStart?'.tl-ruler .tl-line':'.tl-clip');
  await newProject('Offline transparency');
  await (await p.$('#media-input')).uploadFile(fixture);
  await p.waitForSelector('.asset-card .asset-add');await p.$eval('.asset-card .asset-add',e=>e.click());
  await p.waitForSelector('.tl-clip[data-kind=image]');
  await p.click('#export-frame-png');const png=await downloaded('.png');await rgba(png);
  await p.click('#psd-layered-export');const psd=await downloaded('.psd');// The embedded composite is intentionally RGB; check the separate editable layer.
  const parsed=JSON.parse(execFileSync(process.env.PYTHON||'python3',['-B','-c',
   'import json,sys; from pathlib import Path; from psd_layers import rasterize; root=Path(sys.argv[2]); layers=rasterize(Path(sys.argv[1]).read_bytes(),root,2); print(json.dumps([{"bounds":l["bounds"],"path":str(l["path"])} for l in layers]))',psd,c.store],{encoding:'utf8'}));
  assert.equal(parsed.length,1);
  assert.deepEqual(parsed[0].bounds,[560,300,160,120]);
  await rgba(parsed[0].path);
  await newProject('Offline PSD reopen');
  await (await p.$('#psd-layers-input')).uploadFile(psd);
  await p.waitForSelector('.psd-import-report[open]');
  await p.click('.psd-report-actions button:last-child');
  await p.waitForSelector('.tl-clip[data-kind=image]');
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await save;
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='Offline PSD reopen'&&document.querySelectorAll('.tl-clip[data-kind=image]').length===1);
  fs.unlinkSync(png);
  await p.click('#export-frame-png');await rgba(await downloaded('.png'));
  assert.deepEqual(c.errors,[]);
  console.log('QA-04 transparency: actual PNG and layer PSD downloads, RGB tolerance ±1 and exact alpha 0/128, PSD imported as editable layer, save/reopen and re-export unchanged');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
