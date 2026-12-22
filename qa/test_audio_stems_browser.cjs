'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const run=(args,options={})=>execFileSync(ff,['-v','error','-nostdin','-xerror',...args],{timeout:15000,...options});
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const vid=path.join(c.store,'fixture-private-video.mp4'),wav=path.join(c.store,'fixture-private-wav.wav');
  run(['-f','lavfi','-i','color=blue:s=160x90:r=25:d=1.2','-f','lavfi','-i',
       'aevalsrc=0.18*sin(2*PI*500*t)|0.12*sin(2*PI*750*t):s=48000:d=1.2','-c:v','libx264',
       '-threads','1','-pix_fmt','yuv420p','-c:a','aac','-shortest',vid]);
  run(['-f','lavfi','-i','aevalsrc=0.58*sin(2*PI*875*t)|0.12*sin(2*PI*625*t):s=48000:d=1.2',
       '-c:a','pcm_s16le','-threads','1',wav]);
  const originals=[vid,wav].map(f=>fs.readFileSync(f));
  async function post(route,body,name){
   return fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',
    ...(name?{'X-Filename':name}:{})},body:name?body:JSON.stringify(body)});
  }
  const assets=[];
  for(const [i,f] of [vid,wav].entries()){
   const r=await post('api/assets',originals[i],path.basename(f));assert.equal(r.status,201,await r.clone().text());
   assets.push((await r.json()).asset);
  }
  const id='qa-stems-routing',clip=(id,trackId,a,start,end,volume,extra={})=>(
   {id,trackId,assetId:assets[a].id,kind:a?'audio':'video',start,duration:end-start,sourceIn:.12,volume,...extra});
  const project={id,name:id,version:1,width:1280,height:720,fps:25,assets,
   exportRange:{in:4/25,out:10/25},
   tracks:[{id:'v',type:'visual',name:'Embedded / tone',audioGainDb:-6},{id:'a',type:'audio',name:'Main PCM'},
           {id:'m',type:'audio',name:'Muted PCM',muted:true},{id:'tail',type:'audio',name:'Tail float headroom'}],
   clips:[clip('v','v',0,.08,.44,1,{audioFadeIn:.04}),clip('a','a',1,.24,.56,.20),
          clip('m','m',1,0,.8,1),clip('t1','tail',1,.68,.88,1),clip('t2','tail',1,.68,.88,1)]};
  const saved=await post('api/save',project);assert.equal(saved.status,200,await saved.clone().text());
  const savedFile=path.join(c.store,'projects',id+'.cutstudio.json'),before=fs.readFileSync(savedFile);
  const exports=path.join(c.store,'exports'),download=path.join(c.store,'stems-downloads');fs.mkdirSync(download);
  const cdp=await p.createCDPSession();await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:download});
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===5);
  async function formatAction(action,ext){
   const prior=await p.$eval('#export-link',x=>x.download);
   await action();
   await p.waitForFunction(old=>{const x=document.querySelector('#export-link');return !x.hidden&&x.download!==old;},{timeout:30000},prior);
   const name=await p.$eval('#export-link',x=>x.download);assert.ok(name.endsWith(ext),name);
   return path.join(exports,name);
  }
  const file=await formatAction(async()=>{await p.click('#export-format-open');await p.click('#export-stems');},'.zip');
  const served=await fetch(c.info+(await p.$eval('#export-link',x=>x.getAttribute('href'))).slice(1));
  assert.equal(served.status,200);assert.match(served.headers.get('Content-Type'),/application\/zip/);
  assert.deepEqual(Buffer.from(await served.arrayBuffer()),fs.readFileSync(file));
  await p.click('#export-link');
  const local=path.join(download,path.basename(file));
  for(let i=0;!fs.existsSync(local)&&i<80;i++)await sleep(50);
  assert.deepEqual(fs.readFileSync(local),fs.readFileSync(file));
  function entry(archive,name){return execFileSync('/usr/bin/unzip',['-p',archive,name],{maxBuffer:2*1024*1024});}
  function manifest(archive){
   const names=execFileSync('/usr/bin/unzip',['-Z','-1',archive],{encoding:'utf8'}).trim().split('\n');
   assert.deepEqual(names,['track-01.wav','track-02.wav','track-03.wav','track-04.wav','manifest.json']);
   const data=entry(archive,'manifest.json').toString();
   assert.doesNotMatch(data,/fixture-private|file:\/\/|var\/folders/);
   return JSON.parse(data);
  }
  function stream(archive,n){
   return run(['-f','wav','-i','pipe:0','-map','0:a','-c:a','pcm_f32le','-f','f32le','-'],
              {input:entry(archive,'track-0'+n+'.wav')});
  }
  const full=manifest(local);assert.deepEqual(
   [full.sampleRate,full.sampleFormat,full.channels,full.timelineStartSample,full.timelineEndExclusiveSample,
    full.samplesPerChannel,full.masterLimiterApplied],[48000,'float32le',2,0,42240,42240,false]);
  assert.deepEqual(full.tracks.map(t=>[t.trackIndex,t.routing]),[[1,'preserved'],[2,'preserved'],[3,'muted'],[4,'preserved']]);
  const arrays=[1,2,3,4].map(n=>stream(local,n));for(const data of arrays)assert.equal(data.length,42240*8);
  const silence=(x,a,b)=>{for(let i=a;i<b;i++)assert.equal(Math.abs(x.readFloatLE(i*8)),0);};
  silence(arrays[0],0,3840);silence(arrays[1],0,11520);silence(arrays[2],0,42240);silence(arrays[3],0,32640);
  function amplitude(buf,hz,ch,from,to){
   let re=0,im=0;
   for(let i=from;i<to;i++){
    const x=buf.readFloatLE(i*8+ch*4),ph=2*Math.PI*hz*i/48000;
    re+=x*Math.cos(ph);im+=x*Math.sin(ph);
   }
   return 2*Math.hypot(re,im)/(to-from);
  }
  const amp1=amplitude(arrays[0],500,0,13440,19200),amp2=amplitude(arrays[1],875,0,13440,19200);
  assert.ok(Math.abs(amp1-.18*10**(-6/20))<.008,amp1);
  assert.ok(Math.abs(amp2-.58*.2)<.003,amp2);
  assert.ok(Math.abs(amplitude(arrays[0],875,0,13440,19200))<.008);
  assert.ok(Math.abs(amplitude(arrays[1],500,0,13440,19200))<.006);
  assert.ok(amplitude(arrays[3],875,0,33600,39360)>1.14,'float stem must retain >1.0 un-limited peak');
  const range=await formatAction(async()=>{await p.click('#sequence-marks');await p.click('#range-export-stems');},'.zip');
  const slice=manifest(range);assert.deepEqual([slice.timelineStartSample,slice.timelineEndExclusiveSample,slice.samplesPerChannel],
                                              [7680,19200,11520]);
  for(let n=1;n<=4;n++)assert.deepEqual(stream(range,n),arrays[n-1].subarray(7680*8,19200*8));
  const mix=await formatAction(async()=>{await p.click('#export-format-open');await p.click('#export-wav');},'.wav');
  const program=run(['-i',mix,'-map','0:a','-c:a','pcm_f32le','-f','f32le','-']);
  let delta=0;
  for(let i=13440*8;i<18100*8;i+=4){
   delta=Math.max(delta,Math.abs(program.readFloatLE(i)-(arrays[0].readFloatLE(i)+arrays[1].readFloatLE(i))/.97));
  }
  assert.ok(delta<3e-7,delta);
  const solo=structuredClone(project);solo.tracks[1].audioSolo=true;
  let r=await post('api/render',{...solo,exportFormat:'wavTrackStems'});assert.equal(r.status,202,await r.clone().text());
  const task=(await r.json()).id;
  let item;
  for(let i=0;i<80;i++){
   item=await (await fetch(c.info+'api/render/'+task)).json();
   if(item.state==='complete'||item.state==='failed')break;
   await sleep(100);
  }
  assert.equal(item.state,'complete',JSON.stringify(item));
  const soloZip=path.join(exports,item.filename);
  assert.deepEqual(manifest(soloZip).tracks.map(x=>x.routing),['excludedBySolo','preserved','muted','excludedBySolo']);
  for(const n of [1,3,4])silence(stream(soloZip,n),0,42240);
  assert.deepEqual(stream(soloZip,2),arrays[1]);
  const expectedMaster={file:'master-reference.wav',sampleFormat:'pcm_s24le',masterLimiterApplied:true,purpose:'finalProgramMix'};
  function pcm24(data){
   return run(['-f','wav','-i','pipe:0','-map','0:a','-c:a','pcm_s24le','-f','s24le','-'],{input:data});
  }
  assert.equal(full.masterReference,undefined);
  async function compareMaster(archive,normal,reference,extent){
   const names=execFileSync('/usr/bin/unzip',['-Z','-1',archive],{encoding:'utf8'}).trim().split('\n');
   assert.deepEqual(names,['track-01.wav','track-02.wav','track-03.wav','track-04.wav','master-reference.wav','manifest.json']);
   const master=pcm24(entry(archive,'master-reference.wav'));
   assert.equal(master.length,extent*6);
   assert.deepEqual(master,pcm24(fs.readFileSync(normal)));
   for(let n=1;n<=4;n++)assert.deepEqual(stream(archive,n),stream(reference,n));
   const data=JSON.parse(entry(archive,'manifest.json'));
   const {masterReference,...others}=data;
   assert.deepEqual(masterReference,expectedMaster);
   assert.deepEqual(others,manifest(reference));
  }
  const fullWithMaster=await formatAction(async()=>{
   await p.click('#export-format-open');await p.click('#export-stems-master');await p.click('#export-stems');
  },'.zip');
  await compareMaster(fullWithMaster,mix,local,42240);
  const rangeMix=await formatAction(async()=>{await p.click('#sequence-marks');await p.click('#range-export-wav');},'.wav');
  const rangeWithMaster=await formatAction(async()=>{
   await p.click('#sequence-marks');await p.click('#range-stems-master');await p.click('#range-export-stems');
  },'.zip');
  await compareMaster(rangeWithMaster,rangeMix,range,11520);
  const noMaster=await formatAction(async()=>{
   await p.click('#export-format-open');await p.click('#export-stems-master');await p.click('#export-stems');
  },'.zip');
  assert.deepEqual(manifest(noMaster),full);
  const baseline=fs.readdirSync(exports).sort();
  const long=structuredClone(project);long.clips[0].start=31;
  for(const extra of [{...long},{outputSize:'1920x1080'},{loudnessTarget:-16},{videoBitrateKbps:1000}]){
   r=await post('api/render',{...project,...extra,exportFormat:'wavTrackStems'});assert.equal(r.status,400);
  }
  for(const [exportFormat,stemsMasterReference] of [['wavTrackStems','false'],['wavTrackStems',{}],['wavPcm24',true]]){
   r=await post('api/render',{...project,exportFormat,stemsMasterReference});assert.equal(r.status,400);
  }
  assert.deepEqual(fs.readdirSync(exports).sort(),baseline);
  assert.deepEqual(fs.readFileSync(savedFile),before);
  assert.deepEqual([vid,wav].map(f=>fs.readFileSync(f)),originals);
  assert.deepEqual(c.errors,[]);
  console.log('Chrome full/range stereo float stems ZIP, exact clocks, track gain/solo/mute/silence, >1.0 headroom preserved, optional full/range PCM24 reference exact against normal WAV, unchanged pre-master stems.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
