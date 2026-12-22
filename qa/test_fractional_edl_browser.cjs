'use strict';
const {execFileSync}=require('node:child_process'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const run=(tool,args,input)=>execFileSync(tool,['-v','error',...args],{input,maxBuffer:9*1024*1024,timeout:15000});
const pattern=[
 'TITLE: Private test label','FCM: DROP FRAME','',
 '001  CAMERA V C 00:10:00;00 00:10:00;04 00:00:59;28 00:01:00;04',
 '002  CAMERA V C 00:10:00;07 00:10:00;10 00:01:00;04 00:01:00;07','',
].join('\r\n');
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const source=path.join(c.store,'private-input.mp4'),w=320,h=180,n=16,shade=i=>24+i*13;
  const raw=Buffer.alloc(w*h*3*n);
  for(let i=0;i<n;i++)raw.fill(shade(i),i*w*h*3,(i+1)*w*h*3);
  run(ff,['-f','rawvideo','-pixel_format','rgb24','-s',w+'x'+h,'-r','30000/1001','-i','-','-vf','setsar=1',
   '-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-bf','2','-video_track_timescale','30000','-movie_timescale','30000',
   '-color_range','tv','-colorspace','bt709','-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709',
   '-movflags','+write_colr','-timecode','00:09:59;28',source],raw);
  const original=fs.readFileSync(source);
  const edl=path.join(c.store,'private-source.edl');fs.writeFileSync(edl,pattern);
  const downloads=path.join(c.store,'qa-downloads');fs.mkdirSync(downloads);
  const cdp=await p.browser().target().createCDPSession();
  await cdp.send('Browser.setDownloadBehavior',{behavior:'allowAndName',downloadPath:downloads,eventsEnabled:true});
  const post=async(route,body)=>fetch(c.info+'api/fractional/'+route,{method:'POST',headers:{'Content-Type':'application/json','X-Cut-Studio':'local'},body:JSON.stringify(body)});
  const read=id=>fetch(c.info+'api/fractional/projects/'+id).then(r=>r.json()).then(x=>x.project);
  const status=ms=>new Promise(r=>setTimeout(r,ms));
  async function upload(selector,file){await (await p.$(selector)).uploadFile(file);}
  async function newProject(){
   const [res]=await Promise.all([p.waitForResponse(x=>x.url().endsWith('/api/fractional/new')),p.click('#frac-new')]);
   assert.equal(res.status(),201,await res.text());
   const {project}=await res.json();
   await p.waitForFunction(id=>document.querySelector('#frac-id').value===id,{},project.id);
   return project;
  }
  async function importEdl(file){
   const wait=p.waitForResponse(x=>x.url().endsWith('/api/fractional/edl-preview'));
   await upload('#frac-edl-input',file);const r=await wait;assert.equal(r.status(),200,await r.text());
   const plan=await r.json();
   await p.waitForFunction(()=>!document.querySelector('#frac-edl-apply').disabled);
   return plan;
  }
  async function save(){
   const [r]=await Promise.all([p.waitForResponse(x=>x.url().endsWith('/api/fractional/save')),p.click('#frac-save')]);
   assert.equal(r.status(),200,await r.text());
   return (await r.json()).project;
  }
  await p.goto(c.info+'fractional-workbench.html',{waitUntil:'networkidle0'});
  const project=await newProject();assert.equal(project.frameRate,'30000/1001');
  await upload('#frac-upload',source);
  await p.waitForFunction(()=>!document.querySelector('#frac-edl-input').disabled);
  const plan=await importEdl(edl),aid=plan.cuts[0].assetId;
  assert.deepEqual(plan,{reel:'CAMERA',sourceStartTimecode:'00:09:59;28',startTimecode:'00:00:59;28',
    cuts:[{assetId:aid,sourceInFrame:2,lengthFrames:4},{assetId:aid,sourceInFrame:9,lengthFrames:3}]});
  assert.deepEqual(await read(project.id),project);
  assert.equal(await p.$$eval('#frac-cuts tr',x=>x.length),0);
  for(const bad of [
   pattern.replace('00:01:00;04 00:01:00;07','00:01:00;05 00:01:00;08'),
   pattern.replace('002  CAMERA','002  OTHER'),
   pattern.replace('00:10:00;07 00:10:00;10','00:10:00;17 00:10:00;20'),
   pattern.replace('FCM: DROP FRAME','FCM: NON-DROP FRAME'),
   pattern+'* MOTION EFFECT 2X\r\n',
   pattern+'* CUT STUDIO SOURCE ORIGIN: 00:09:59;27\r\n',
  ]){
   const r=await post('edl-preview',{id:project.id,revision:1,assetId:aid,edl:bad});assert.equal(r.status,400);
  }
  // Same CFR frames without the genuine tmcd track may not borrow the EDL's clock.
  const untagged=path.join(c.store,'untagged.mp4');
  run(ff,['-i',source,'-map','0:v:0','-map_metadata','-1','-metadata:s:v:0','timecode=','-write_tmcd','0','-c:v','copy',untagged]);
  const mediaReply=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':'application/octet-stream','X-Filename':'untagged.mp4'},body:fs.readFileSync(untagged)});
  assert.equal(mediaReply.status,201,await mediaReply.clone().text());
  const missingClock=(await mediaReply.json()).asset;
  const noClock=await post('edl-preview',{id:project.id,revision:1,assetId:missingClock.id,edl:pattern});
  assert.equal(noClock.status,400);assert.match((await noClock.json()).error,/DF 타임코드 트랙/);
  await p.click('#frac-edl-apply');assert.deepEqual(await read(project.id),project);
  assert.equal(await p.$$eval('#frac-cuts tr',x=>x.length),2);
  assert.equal(await p.$eval('#frac-edl-export',e=>e.disabled),true);
  await p.$eval('#frac-cuts tr:nth-child(2) input[data-field=sourceInFrame]',e=>{e.value=8;e.dispatchEvent(new Event('input',{bubbles:true}));});
  const saved=await save();assert.deepEqual(saved.cuts.map(c=>[c.sourceInFrame,c.lengthFrames]),[[2,4],[8,3]]);
  // Verify the downloaded bytes, not an API-only projection of the EDL.
  let guid,state;
  cdp.on('Browser.downloadWillBegin',e=>{if(e.suggestedFilename==='cut-studio-2997-native.edl')guid=e.guid;});
  cdp.on('Browser.downloadProgress',e=>{if(guid===e.guid)state=e.state;});
  await p.focus('#frac-edl-export');await p.keyboard.press('Enter');
  for(let i=0;i<140&&state!=='completed';i++)await status(50);
  assert.equal(state,'completed');
  const artifact=path.join(downloads,guid),text=fs.readFileSync(artifact,'utf8');
  assert.match(text,/001  CAMERA V +C +00:10:00;00 00:10:00;04 00:00:59;28 00:01:00;04/);
  assert.match(text,/002  CAMERA V +C +00:10:00;06 00:10:00;09 00:01:00;04 00:01:00;07/);
  assert.doesNotMatch(text,/private|\.mp4|\/\//i);
  const copied=artifact+'.edl';fs.renameSync(artifact,copied);
  await p.reload({waitUntil:'networkidle0'});await p.click('#frac-open');await p.waitForSelector('#frac-cuts tr:nth-child(2)');
  assert.equal(await p.$eval('#frac-start-tc',e=>e.value),'00:00:59;28');
  const copy=await newProject();await upload('#frac-upload',source);
  await p.waitForFunction(()=>!document.querySelector('#frac-edl-input').disabled);
  const retry=await importEdl(copied);
  assert.equal(retry.startTimecode,saved.startTimecode);
  assert.deepEqual(retry.cuts.map(({sourceInFrame,lengthFrames})=>[sourceInFrame,lengthFrames]),[[2,4],[8,3]]);
  await p.click('#frac-edl-apply');const reopened=await save();
  assert.equal(reopened.id,copy.id);assert.deepEqual(await read(project.id),saved);
  const response=await post('render',{id:reopened.id,revision:reopened.revision});
  assert.equal(response.status,200,await response.clone().text());
  const output=path.join(c.store,'actual-rational.mp4');fs.writeFileSync(output,Buffer.from(await response.arrayBuffer()));
  const {streams}=JSON.parse(run(fp,['-show_streams','-of','json',output]));
  assert.deepEqual(streams.map(s=>[s.codec_type,s.avg_frame_rate,s.time_base,s.duration_ts]),[
   ['video','30000/1001','1/30000',7007],['data','30000/1001','1/30000',7007],
  ]);
  assert.equal(streams[1].tags.timecode,'00:00:59;28');
  const px=run(ff,['-i',output,'-map','0:v:0','-vf','crop=2:2,format=rgb24','-f','rawvideo','-']);
  assert.equal(px.length,7*12);
  for(let i=0;i<7;i++)assert.ok(Math.abs(px[i*12]-shade([2,3,4,5,8,9,10][i]))<=4);
  assert.deepEqual(fs.readFileSync(source),original);assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome 29.97 DF EDL: one verified native source, two exact cuts across sequence minute/source ten minute, edit/save/reopen/download/reimport, actual seven decoded frames and tmcd.');
 }finally{await c.cleanup();}
})().then(()=>process.exit(0)).catch(e=>{console.error(e);process.exit(1);});
