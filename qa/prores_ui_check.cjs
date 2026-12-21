// Run on Mac with PUPPETEER_CORE=/path/to/node_modules/puppeteer-core node qa/prores_ui_check.cjs
const {spawn,execFileSync}=require('node:child_process');
const assert=require('node:assert/strict');
const fs=require('node:fs'), os=require('node:os'), path=require('node:path');
const puppeteer=require(process.env.PUPPETEER_CORE||'puppeteer-core');
const verticalFps=process.env.CUT_STUDIO_QA_VERTICAL_FPS;
if(verticalFps&&!['30','60'].includes(verticalFps))throw new Error('Expected CUT_STUDIO_QA_VERTICAL_FPS=30 or 60.');
const cwd=path.resolve(__dirname,'..'), tmp=fs.mkdtempSync(path.join(os.tmpdir(),'cs-prores-qa-'));
const data=path.join(tmp,'data'), profile=path.join(tmp,'chrome'), downloads=path.join(tmp,'downloads');
fs.mkdirSync(downloads);
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const server=spawn('python3',[path.join(cwd,'server.py'),'--port','0'],{cwd,
    env:{...process.env,CUT_STUDIO_DATA:data,TMPDIR:tmp,PYTHONDONTWRITEBYTECODE:'1'}});
let browser;
const url=new Promise((resolve,reject)=>{
  let stdout='';
  const timer=setTimeout(()=>reject(new Error('Cut Studio server timed out')),15000);
  server.on('exit',code=>{clearTimeout(timer);reject(new Error('server exited '+code));});
  server.on('error',err=>{clearTimeout(timer);reject(err);});
  server.stderr.on('data',data=>process.stderr.write(data));
  server.stdout.on('data',data=>{
    stdout+=data.toString();const m=stdout.match(/http:\/\/127\.0\.0\.1:\d+\//);
    if(m){clearTimeout(timer);resolve(m[0]);}
  });
});
(async()=>{
 try{
  const base=await url;
  const clip=path.join(tmp,'generated.mp4');
  execFileSync(ff,['-nostdin','-v','error','-f','lavfi','-i','color=c=purple:s=640x360:r=30:d=2',
     '-f','lavfi','-i','sine=frequency=997:sample_rate=48000:duration=2','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-shortest',clip]);
  browser=await puppeteer.launch({headless:true,userDataDir:profile,executablePath:process.env.CHROME||
     '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',args:['--disable-background-networking','--disable-component-update']});
  const p=await browser.newPage(), errors=[];
  p.on('pageerror',e=>errors.push(e.message));
  await p.setViewport({width:1344,height:900});
  const cdp=await p.createCDPSession();
  await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads,eventsEnabled:true});
  await p.goto(base,{waitUntil:'networkidle0'});
  await p.click('#project-new');
  await p.select('#new-project-form [name=profile]',verticalFps?'2160x3840':'1280x720');
  if(verticalFps)await p.select('#new-project-form [name=fps]',verticalFps);
  await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(clip);
  await p.waitForFunction(()=>document.querySelector('.asset-name')?.textContent==='generated.mp4');
  await p.click('.asset-card .asset-add');
  await p.waitForSelector('.tl-clip.kind-video');
  if(verticalFps)await p.$eval('[data-clip-field=duration]',e=>{e.value='0.5';e.dispatchEvent(new Event('change',{bubbles:true}));});
  const head=()=>p.$eval('#project-export',e=>e.getAttribute('aria-label'));
  assert.equal(await head(),'MP4 내보내기');
  const choice=async mode=>{
   await p.click('#export-format-open');
   await p.waitForSelector('#export-format-dialog[open]');
   await p.click('#export-format-form input[value="'+mode+'"]');
   await p.click('#export-format-form button[type=submit]');
   assert.equal(await p.$eval('#export-format-dialog',e=>e.open),false);
  };
  const saveAs=async(id, ext, mime, duration, hevc=false)=>{
   const before=new Set(fs.readdirSync(downloads));
   await p.click(id);
   await p.waitForFunction(()=>!document.querySelector('#export-link').hidden||document.querySelector('#project-status')?.dataset.state==='error',{timeout:60000});
   if(await p.$eval('#export-link',e=>e.hidden))throw new Error(await p.$eval('#export-status',e=>e.textContent));
   const info=await p.$eval('#export-link',async e=>{
    const response=await fetch(e.href,{method:'HEAD'});
    return {name:e.download,type:response.headers.get('Content-Type'),disposition:response.headers.get('Content-Disposition'),ok:response.ok};
   });
   assert.ok(info.ok);assert.ok(info.name.endsWith(ext));assert.equal(info.type,mime);assert.match(info.disposition,/^attachment;/);
   await p.click('#export-link');
   const dest=path.join(downloads,info.name);
   for(let n=0;n<200&&!fs.existsSync(dest);n++)await sleep(50);
   assert.ok(fs.existsSync(dest)&&!before.has(info.name));
   const metadata=JSON.parse(execFileSync(probe,['-v','error','-show_streams','-show_format','-of','json',dest]));
   const v=metadata.streams.find(s=>s.codec_type==='video'), a=metadata.streams.find(s=>s.codec_type==='audio');
   assert.ok(v&&a);
   assert.equal(v.width,verticalFps?2160:1280);
   assert.equal(v.height,verticalFps?3840:720);
   assert.equal(v.avg_frame_rate,(verticalFps||'30')+'/1');
   assert.equal(Number(v.nb_frames),Number(verticalFps||'30')*duration);
   assert.ok(Math.abs(Number(metadata.format.duration)-duration)<0.06,metadata.format.duration);
   if(hevc)assert.match(info.name,/ · HEVC/);
   const actual=hevc?['hevc','Main','hvc1','yuv420p','aac']:ext==='.mov'?['prores','Standard','apcn','yuv422p10le','pcm_s24le']:['h264','High','avc1','yuv420p','aac'];
   assert.deepEqual([v.codec_name,v.profile,v.codec_tag_string,v.pix_fmt,a.codec_name],actual);
   assert.equal(a.sample_rate,'48000');assert.equal(a.channels,2);
   execFileSync(ff,['-v','error','-xerror','-i',dest,'-f','null','-']);
   const sample=execFileSync(ff,['-v','error','-i',dest,'-vn','-t','0.09','-c:a','pcm_s16le','-f','s16le','-']);
   assert.ok(sample.some(byte=>byte!==0),'expected non-silent decoded output');
   console.log('Output OK',ext,id,v.codec_name,v.profile,v.pix_fmt,a.codec_name,metadata.format.duration);
  };
  if(verticalFps){
   await saveAs('#project-export','.mp4','video/mp4',0.5);
   assert.deepEqual(errors,[]);
   console.log('PASS 2160x3840 '+verticalFps+'fps');
   return;
  }
  await saveAs('#project-export','.mp4','video/mp4',2);
  await choice('prores422');assert.equal(await head(),'MOV 내보내기');
  assert.equal(await p.$eval('#export-link',e=>e.textContent),'MP4 열기');
  await p.select('#ui-language','en');assert.equal(await head(),'Export MOV');
  const language=await p.$eval('#export-format-open',e=>e.getAttribute('aria-label'));assert.equal(language,'Export format');
  await saveAs('#project-export','.mov','video/quicktime',2);
  await choice('hevc');assert.equal(await head(),'Export HEVC');
  await saveAs('#project-export','.mp4','video/mp4',2,true);
  await choice('mp4');assert.equal(await head(),'Export MP4');
  await p.click('#seek-start');
  for(let i=0;i<15;i++)await p.keyboard.press('ArrowRight');
  await p.click('#sequence-marks');await p.click('#range-in');await p.click('#marks-close');
  await p.click('#seek-end');
  for(let i=0;i<15;i++)await p.keyboard.press('ArrowLeft');
  await p.click('#sequence-marks');await p.click('#range-out');
  await saveAs('#range-export','.mp4','video/mp4',1);
  await choice('prores422');await p.click('#sequence-marks');
  assert.equal(await p.$eval('#range-export',e=>e.textContent),'Export range to MOV');
  await saveAs('#range-export','.mov','video/quicktime',1);
  await choice('hevc');await p.click('#sequence-marks');
  assert.equal(await p.$eval('#range-export',e=>e.textContent),'Export range to HEVC');
  await saveAs('#range-export','.mp4','video/mp4',1,true);
  const invalidStatus=await p.evaluate(async()=>{
    await fetch('/api/health');
    const action=document.querySelector('#project-save');
    action.click();
    // A bad choice with an otherwise valid project must not be treated as a default MP4.
    await new Promise(r=>setTimeout(r,500));
    const projects=await(await fetch('/api/projects')).json();
    const the=projects.projects.find(x=>x.id!=='first-cut');
    const dto=(await(await fetch('/api/project/'+the.id)).json()).project;
    return (await fetch('/api/render',{method:'POST',headers:{'Content-Type':'application/json','X-Cut-Studio':'local'},
      body:JSON.stringify({...dto,exportFormat:'prores4444'})})).status;
  });
  assert.equal(invalidStatus,400);
  assert.deepEqual(errors,[]);
  await p.reload({waitUntil:'networkidle0'});assert.equal(await head(),'Export HEVC');
  console.log('PASS real Chrome H.264 MP4, ProRes MOV, HEVC MP4, full/range, rejected unknown export, preference and no JS errors.');
 }finally{
  if(browser)await browser.close();
  if(server.exitCode===null){const closed=new Promise(r=>server.once('exit',r));server.kill('SIGINT');await closed;}
  fs.rmSync(tmp,{recursive:true,force:true});
 }
})().catch(e=>{console.error(e);process.exitCode=1});
