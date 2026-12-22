const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  async function post(endpoint,body,file){
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
     'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},
     body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const n=9600,wav=Buffer.alloc(44+n*4);
  wav.write('RIFF',0);wav.writeUInt32LE(36+n*4,4);wav.write('WAVEfmt ',8);
  wav.writeUInt32LE(16,16);wav.writeUInt16LE(1,20);wav.writeUInt16LE(2,22);
  wav.writeUInt32LE(48000,24);wav.writeUInt32LE(48000*4,28);wav.writeUInt16LE(4,32);
  wav.writeUInt16LE(16,34);wav.write('data',36);wav.writeUInt32LE(n*4,40);
  // Deliberate pulses just outside the half-open trim must never bleed through.
  const inRange=[[3200,1000,-1300],[4799,-1600,2300],[7999,5600,740]];
  for(const [sample,l,r] of [[3199,31000,-31000],...inRange,[8000,-32000,32000]]){
   wav.writeInt16LE(l,44+sample*4);wav.writeInt16LE(r,46+sample*4);
  }
  const name='private-synthetic-pcm.wav',asset=(await post('assets',wav,name)).asset;
  assert.equal(asset.nativeWavSamples,9600);
  const project={id:'pcm-placement-native-qa',version:1,name:'PCM Placement Native QA',width:1280,height:720,fps:30,
   clips:[],assets:[asset],tracks:[{id:'a1',name:'Private sound lane',type:'audio'}]};
  await post('save',project);
  const folder=path.join(c.store,'projects'),file=path.join(folder,project.id+'.cutstudio.json');
  fs.chmodSync(folder,0o700);
  const original=fs.readFileSync(file);
  const wire=execFileSync(py,['-B','qa/test_mcp_pcm_placement.py','--browser-bridge',c.store,project.id],
     {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf-8'});
  for(const redacted of [asset.id,name,c.store,'Private sound lane'])assert.ok(!wire.includes(redacted),redacted);
  const result=JSON.parse(wire);
  const after=JSON.parse(fs.readFileSync(path.join(folder,result.projectId+'.cutstudio.json')));
  assert.deepEqual(after.clips,[{id:result.createdClipId,kind:'audio',trackId:'a1',assetId:asset.id,
    start:2/30,duration:.1,sourceIn:3200/48000}]);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),result.projectId);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===1);
  await p.click('#export-format-open');await p.click('#export-wav');
  await p.waitForFunction(()=>!document.querySelector('#export-link').hidden,{timeout:25000});
  const out=path.join(c.store,'exports',await p.$eval('#export-link',x=>x.download));
  assert.ok(out.endsWith('.wav'));
  const info=JSON.parse(execFileSync('/opt/homebrew/bin/ffprobe',['-v','error','-show_streams','-of','json',out]));
  assert.deepEqual(info.streams.map(a=>[a.codec_name,a.sample_rate,a.channels,a.duration_ts]),
                   [['pcm_s24le','48000',2,8000]]);
  const pcm=execFileSync(ff,['-v','error','-i',out,'-map','0:a:0','-f','s24le','pipe:1'],{timeout:7000});
  assert.equal(pcm.length,8000*6);
  assert.deepEqual(pcm.subarray(0,3200*6),Buffer.alloc(3200*6));
  const actual=[];
  for(let n=3200;n<8000;n++){
   const l=pcm.readIntLE(n*6,3),r=pcm.readIntLE(n*6+3,3);
   if(l||r)actual.push([n,l,r]);
  }
  assert.deepEqual(actual.map(x=>x[0]),inRange.map(x=>x[0]),actual);
  actual.forEach(([n,l,r],i)=>{
   const scale=256/.97; // Native master limiter keeps its established normalization.
   assert.ok(Math.abs(l-inRange[i][1]*scale)<6&&Math.abs(r-inRange[i][2]*scale)<6,[n,l,r]);
  });
  assert.deepEqual(fs.readFileSync(file),original);
  assert.deepEqual(c.errors,[]);
  console.log('PASS official MCP approved PCM placement reopened in isolated Mac Chrome: actual 8,000-sample WAV, exact stereo pulses at samples 3200/4799/7999, outside samples excluded, original unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
