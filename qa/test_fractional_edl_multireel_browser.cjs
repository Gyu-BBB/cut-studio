'use strict';
const {execFileSync}=require('node:child_process'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const run=(tool,args,input)=>execFileSync(tool,['-v','error',...args],{input,maxBuffer:9*1024*1024,timeout:15000});
const pattern=[
 'TITLE: Private test label','FCM: DROP FRAME','',
 '001  CAMERA_A V C 00:10:00;00 00:10:00;02 00:00:59;28 00:01:00;02',
 '002  CAMERA_B V C 00:20:00;00 00:20:00;03 00:01:00;02 00:01:00;05',
 '003  CAMERA_A V C 00:10:00;03 00:10:00;05 00:01:00;05 00:01:00;07',
 '','* CUT STUDIO REEL CAMERA_A ORIGIN: 00:09:59;28',
 '* CUT STUDIO REEL CAMERA_B ORIGIN: 00:19:59;29','',
].join('\r\n');
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const fixtures=[{name:'private-first.mp4',clock:'00:09:59;28',shade:i=>24+i*7},
    {name:'private-second.mp4',clock:'00:19:59;29',shade:i=>195-i*5}];
  const w=320,h=180,n=16;
  for(const fixture of fixtures){
   fixture.file=path.join(c.store,fixture.name);
   const raw=Buffer.alloc(w*h*3*n);
   for(let i=0;i<n;i++)raw.fill(fixture.shade(i),i*w*h*3,(i+1)*w*h*3);
   run(ff,['-f','rawvideo','-pixel_format','rgb24','-s',w+'x'+h,'-r','30000/1001','-i','-','-vf','setsar=1',
    '-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-bf','2','-video_track_timescale','30000','-movie_timescale','30000',
    '-color_range','tv','-colorspace','bt709','-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709',
    '-movflags','+write_colr','-timecode',fixture.clock,fixture.file],raw);
   fixture.original=fs.readFileSync(fixture.file);
  }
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
  async function register(){
   const aids=[];
   for(const f of fixtures){
    const proof=p.waitForResponse(r=>r.url().endsWith('/api/fractional/source'));
    await upload('#frac-upload',f.file);const result=await proof;
    assert.equal(result.status(),200,await result.text());
    const {source}=await result.json();assert.equal(source.startTimecode,f.clock);
    aids.push(source.assetId);
    await p.waitForFunction(()=>!document.querySelector('#frac-edl-input').disabled);
   }
   return aids;
  }
  async function inspect(file,aids){
   await upload('#frac-edl-input',file);
   await p.waitForSelector('#frac-edl-picks select[data-reel=CAMERA_B]',{visible:true});
   assert.ok(await p.$eval('#frac-edl-check-bindings',e=>e.disabled));
   assert.equal(await p.$eval('#frac-edl-picks select[data-reel=CAMERA_A]',e=>e.value),'');
   await p.select('#frac-edl-picks select[data-reel=CAMERA_A]',aids[0]);
   await p.select('#frac-edl-picks select[data-reel=CAMERA_B]',aids[0]);
   assert.ok(await p.$eval('#frac-edl-check-bindings',e=>e.disabled));
   await p.select('#frac-edl-picks select[data-reel=CAMERA_B]',aids[1]);
   const checking=p.waitForResponse(r=>r.url().endsWith('/api/fractional/edl-preview'));
   await p.click('#frac-edl-check-bindings');const r=await checking;
   assert.equal(r.status(),200,await r.text());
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
  const project=await newProject(), aids=await register();
  const plan=await inspect(edl,aids);
  assert.deepEqual(plan.sourceClocks,[{reel:'CAMERA_A',clock:fixtures[0].clock},{reel:'CAMERA_B',clock:fixtures[1].clock}]);
  assert.deepEqual(plan.cuts.map(c=>[c.assetId,c.sourceInFrame,c.lengthFrames]),[[aids[0],2,2],[aids[1],1,3],[aids[0],5,2]]);
  assert.deepEqual(await read(project.id),project);
  for(const bad of [{CAMERA_A:aids[0]},{CAMERA_A:aids[0],CAMERA_B:aids[0]},{CAMERA_A:aids[1],CAMERA_B:aids[0]}]){
   const r=await post('edl-preview',{id:project.id,revision:1,sources:bad,edl:pattern});
   assert.equal(r.status,400,await r.text());
  }
  await p.click('#frac-edl-apply');assert.deepEqual(await read(project.id),project);
  await p.$eval('#frac-cuts tr:nth-child(2) input[data-field=sourceInFrame]',e=>{e.value='2';e.dispatchEvent(new Event('input',{bubbles:true}));});
  const saved=await save();assert.deepEqual(saved.edlReels,{[aids[0]]:'CAMERA_A',[aids[1]]:'CAMERA_B'});
  await p.reload({waitUntil:'networkidle0'});await p.click('#frac-open');await p.waitForSelector('#frac-cuts tr:nth-child(3)');
  assert.equal(await p.$eval('#frac-start-tc',e=>e.value),'00:00:59;28');
  let guid,state;
  cdp.on('Browser.downloadWillBegin',e=>{if(e.suggestedFilename==='cut-studio-2997-native.edl')guid=e.guid;});
  cdp.on('Browser.downloadProgress',e=>{if(guid===e.guid)state=e.state;});
  await p.focus('#frac-edl-export');await p.keyboard.press('Enter');
  for(let i=0;i<140&&state!=='completed';i++)await status(50);
  assert.equal(state,'completed');
  const artifact=path.join(downloads,guid),text=fs.readFileSync(artifact,'utf8');
  assert.match(text,/REEL CAMERA_A ORIGIN: 00:09:59;28/);
  assert.match(text,/REEL CAMERA_B ORIGIN: 00:19:59;29/);
  assert.match(text,/001  CAMERA_A V +C +00:10:00;00 00:10:00;02 00:00:59;28 00:01:00;02/);
  assert.match(text,/002  CAMERA_B V +C +00:20:00;01 00:20:00;04 00:01:00;02 00:01:00;05/);
  assert.match(text,/003  CAMERA_A V +C +00:10:00;03 00:10:00;05 00:01:00;05 00:01:00;07/);
  assert.doesNotMatch(text,/private|\.mp4|\/\//i);
  const copied=artifact+'.edl';fs.renameSync(artifact,copied);
  const copy=await newProject(),copyIds=await register();
  const retry=await inspect(copied,copyIds);
  assert.equal(retry.startTimecode,saved.startTimecode);
  assert.deepEqual(retry.cuts.map(c=>[c.assetId,c.sourceInFrame,c.lengthFrames]),
    [[copyIds[0],2,2],[copyIds[1],2,3],[copyIds[0],5,2]]);
  await p.click('#frac-edl-apply');const reopened=await save();
  assert.equal(reopened.id,copy.id);assert.deepEqual(await read(project.id),saved);
  const response=await post('render',{id:reopened.id,revision:reopened.revision});
  assert.equal(response.status,200,await response.clone().text());
  const output=path.join(c.store,'multi-reel-rational.mp4');fs.writeFileSync(output,Buffer.from(await response.arrayBuffer()));
  const {streams}=JSON.parse(run(fp,['-show_streams','-of','json',output]));
  assert.deepEqual(streams.map(s=>[s.codec_type,s.avg_frame_rate,s.time_base,s.duration_ts]),[
   ['video','30000/1001','1/30000',7007],['data','30000/1001','1/30000',7007],
  ]);
  assert.equal(streams[1].tags.timecode,'00:00:59;28');
  const px=run(ff,['-i',output,'-map','0:v:0','-vf','crop=2:2,format=rgb24','-f','rawvideo','-']);
  assert.equal(px.length,7*12);
  const expected=[[0,2],[0,3],[1,2],[1,3],[1,4],[0,5],[0,6]];
  expected.forEach(([source,i],j)=>assert.ok(Math.abs(px[j*12]-fixtures[source].shade(i))<=4));
  fixtures.forEach(f=>assert.deepEqual(fs.readFileSync(f.file),f.original));assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome 29.97 DF multi-reel: explicit A/B/A original binding, saved labels and source clocks, edited reel B, downloaded after reopening and reimported to exact seven decoded frame signatures at 30000/1001 and DF tmcd.');
 }finally{await c.cleanup();}
})().then(()=>process.exit(0)).catch(e=>{console.error(e);process.exit(1);});
