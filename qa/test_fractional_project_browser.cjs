'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const run=(tool,args,input)=>execFileSync(tool,['-v','error',...args],{input,maxBuffer:4*1024*1024,timeout:30000});
(async()=>{
 const lab=await launch(),p=lab.page;
 try{
  const w=320,h=180,n=32,g=i=>25+(i*37)%191;
  const original=path.join(lab.store,'native-2997.mp4'),raw=Buffer.alloc(w*h*3*n);
  for(let i=0;i<n;i++)raw.fill(g(i),i*w*h*3,(i+1)*w*h*3);
  run(ff,['-f','rawvideo','-pixel_format','rgb24','-s',w+'x'+h,'-r','30000/1001','-i','-',
   '-vf','setsar=1','-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-g','13','-bf','2',
   '-video_track_timescale','30000','-movie_timescale','30000','-color_range','tv','-colorspace','bt709',
   '-color_primaries','bt709','-color_trc','bt709','-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709','-movflags','+write_colr',original],raw);
  const sourceBytes=fs.readFileSync(original);
  const withSound=path.join(lab.store,'has-sound.mp4'),vfr=path.join(lab.store,'vfr.mp4');
  run(ff,['-i',original,'-f','lavfi','-i','anullsrc=r=44100:cl=stereo','-map','0:v','-map','1:a',
   '-c:v','copy','-c:a','aac','-shortest','-movflags','+write_colr',withSound]);
  run(ff,['-i',original,'-vf',"select='not(eq(n,8))'",'-fps_mode','vfr','-threads','1','-c:v','libx264',
   '-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709','-video_track_timescale','30000',
   '-movie_timescale','30000','-movflags','+write_colr',vfr]);
  const files=dir=>fs.readdirSync(dir).sort().map(f=>[f,fs.readFileSync(path.join(dir,f),'utf8')]);
  const ordinary=files(path.join(lab.store,'projects'));
  const exportsBefore=fs.readdirSync(path.join(lab.store,'exports')).sort();

  const post=(route,data,file)=>fetch(lab.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?data:JSON.stringify(data)});
  await p.goto(lab.info+'fractional-workbench.html',{waitUntil:'networkidle0'});
  assert.match(await p.title(),/29.97/);
  await p.select('#frac-language','en');assert.match(await p.$eval('h1',e=>e.textContent),/experimental editor/);
  await p.select('#frac-language','ko');
  await p.click('#frac-new');
  await p.waitForFunction(()=>document.querySelector('#frac-id').value.length===32);
  const id=await p.$eval('#frac-id',e=>e.value),open=()=>fetch(lab.info+'api/fractional/projects/'+id).then(r=>r.json()).then(x=>x.project);
  const blank=await open();
  assert.deepEqual(blank,{name:'29.97 fps',width:w,height:h,schema:'cut-studio-fractional-v1',id,frameRate:'30000/1001',revision:1,cuts:[]});
  assert.equal((await post('api/save',blank)).status,400);
  assert.equal((await post('api/save',{...blank,version:1,fps:29.97,tracks:[{id:'v',type:'visual'}],assets:[],clips:[]})).status,400);
  await (await p.$('#frac-upload')).uploadFile(original);
  await p.waitForFunction(()=>!document.querySelector('#frac-add').disabled);
  const edit=async(i,key,number)=>p.$$eval('#frac-cuts tr',(rows,[i,key,n])=>{
   const e=rows[i].querySelector('[data-field="'+key+'"]');e.value=String(n);e.dispatchEvent(new Event('input',{bubbles:true}));
  },[i,key,number]);
  await p.click('#frac-add');await edit(0,'sourceInFrame',1);await edit(0,'lengthFrames',7);
  await p.click('#frac-add');await edit(1,'sourceInFrame',13);await edit(1,'lengthFrames',9);
  assert.equal(await p.$eval('#frac-render',e=>e.disabled),true);
  assert.match(await p.$eval('#frac-cuts tr:nth-child(2) td:nth-child(2)',e=>e.textContent),/00:00:00;07/);
  const saveReply=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/fractional/save');
  await p.click('#frac-save');
  const saved=await saveReply;
  assert.ok(saved.ok(),await saved.text());
  const state=await open();
  assert.equal(state.revision,2);assert.equal(state.frameRate,'30000/1001');
  const assetId=state.cuts[0].assetId;
  assert.deepEqual(state.cuts,[{assetId,sourceInFrame:1,lengthFrames:7},{assetId,sourceInFrame:13,lengthFrames:9}]);
  for(const bad of [{...state,cuts:[{...state.cuts[0],effect:'blur'}]},{...state,cuts:[{...state.cuts[0],sourceInFrame:1.25}]},
   {...state,cuts:[{...state.cuts[0],sourceInFrame:31,lengthFrames:2}]},{...state,frameRate:'30/1'},{...state,revision:1},
   {...state,cuts:[{...state.cuts[0],assetId:'absent'}]}]){
   const refused=await post('api/fractional/save',bad);assert.equal(refused.status,400,await refused.clone().text());
  }
  for(const unsupported of [withSound,vfr]){
   const u=await post('api/assets',fs.readFileSync(unsupported),path.basename(unsupported));
   assert.ok(u.ok);const source=(await u.json()).asset;
   const refused=await post('api/fractional/save',{...state,cuts:[{assetId:source.id,sourceInFrame:0,lengthFrames:2}]});
   assert.equal(refused.status,400);
  }
  assert.deepEqual(await open(),state);
  await p.reload({waitUntil:'networkidle0'});assert.equal(await p.$eval('#frac-id',e=>e.value),id);
  await p.click('#frac-open');await p.waitForSelector('#frac-cuts tr:nth-child(2)');
  assert.deepEqual(await p.$$eval('#frac-cuts input:not([data-field=gapBeforeFrames])',rows=>rows.map(e=>e.valueAsNumber)),[1,7,13,9]);
  const rendered=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/fractional/render');
  await p.click('#frac-render');const result=await rendered;
  if(!result.ok())throw Error(await result.text());
  const out=path.join(lab.store,'roundtrip-fractional.mp4');fs.writeFileSync(out,await result.buffer());
  await p.waitForFunction(()=>{const v=document.querySelector('#frac-preview');return !v.hidden&&v.readyState>=2;});
  const browser=await p.$eval('#frac-preview',v=>({duration:v.duration,w:v.videoWidth,h:v.videoHeight}));
  assert.equal(browser.w,w);assert.equal(browser.h,h);assert.ok(Math.abs(browser.duration-16*1001/30000)<.001);
  assert.equal(await p.$eval('#frac-download',e=>e.hidden),false);
  const res=JSON.parse(run(fp,['-show_streams','-show_frames','-of','json',out]));
  assert.equal(res.streams.length,2);const [v,t]=res.streams;
  assert.deepEqual([t.codec_tag_string,t.duration_ts,t.tags.timecode],['tmcd',16016,'00:00:00;00']);
  assert.deepEqual([v.avg_frame_rate,v.time_base,v.duration_ts,v.nb_frames],['30000/1001','1/30000',16016,'16']);
  assert.deepEqual(res.frames.map(x=>[x.best_effort_timestamp,x.duration]),Array.from({length:16},(_,i)=>[i*1001,1001]));
  const decoded=run(ff,['-i',out,'-vf','format=rgb24,crop=1:1:160:90','-threads','1','-f','rawvideo','-']);
  const ids=[1,2,3,4,5,6,7,13,14,15,16,17,18,19,20,21];
  assert.equal(decoded.length,ids.length*3);
  ids.forEach((source,i)=>assert.ok(Math.abs(decoded[i*3]-g(source))<=4,[source,decoded[i*3],g(source)]));
  assert.deepEqual(fs.readFileSync(original),sourceBytes);assert.deepEqual(await open(),state);
  assert.equal((await post('api/fractional/render',{id,revision:1})).status,400);
  assert.deepEqual(lab.errors,[]);
  assert.deepEqual(files(path.join(lab.store,'projects')),ordinary);
  assert.deepEqual(fs.readdirSync(path.join(lab.store,'exports')).sort(),exportsBefore);
  console.log('Native fractional schema blank/edit/reopen verified; decoded 16 source IDs and exact consecutive 1001/30000 ticks; integer API refusal and stale/effect/missing source guard.');
 }finally{await lab.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
