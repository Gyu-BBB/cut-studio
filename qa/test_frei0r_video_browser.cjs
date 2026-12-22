// Mac disposable checkout, fixed already installed Frei0r only.
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',probe=ff.replace(/ffmpeg$/,'ffprobe'),py=process.env.PYTHON||'python3';
const repo=path.resolve(__dirname,'..'),reg=path.join(repo,'.frei0r-invert0r-v1');
const w=96,h=64,fps=30,n=12;
(async()=>{
 assert.ok(!fs.existsSync(reg),'Use a disposable checkout without existing checkpoint');
 let registered=false;
 const c=await launch(),p=c.page;
 try{
  const input=Buffer.alloc(w*h*n*3);
  for(let i=0;i<n;i++)for(let y=0;y<h;y++)for(let x=0;x<w;x++){
   const at=((i*h+y)*w+x)*3, left=x<w/2;
   input.set(left?[20+15*i,55,211]:[210,30+13*i,80],at);
  }
  const encode=async (name,colors,audio=true,vfr=false)=>{
   const file=path.join(c.store,name), a=audio?['-f','lavfi','-i','aevalsrc=0.1*sin(2*PI*431*t)|0.1*sin(2*PI*777*t):s=48000:d=0.4','-c:a','aac']:['-an'];
   const tags=colors?['-vf',(vfr?'setpts=PTS+floor(N/3),':'')+'setsar=1,setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709','-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709:fullrange=off']:[];
   execFileSync(ff,['-v','error','-f','rawvideo','-pix_fmt','rgb24','-s',w+'x'+h,'-r',String(fps),'-i','-',...a,...tags,
    '-c:v','libx264','-crf','12','-pix_fmt','yuv420p','-threads','1','-fps_mode','passthrough',file],{input});
   return fs.readFileSync(file);
  };
  const original=await encode('source.mp4',true),untagged=await encode('untagged.mp4',false),mute=await encode('mute.mp4',true,false),variable=await encode('variable.mp4',true,false,true);
  const send=async(route,value,name)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
    body:name?value:JSON.stringify(value)});
   return {status:r.status,data:await r.json()};
  };
  const add=async (bytes,name)=>{const r=await send('api/assets',bytes,name);assert.equal(r.status,201,JSON.stringify(r));return r.data.asset;};
  const a=await add(original,'source.mp4'),bad=await add(untagged,'untagged.mp4'),silent=await add(mute,'mute.mp4'),notCfr=await add(variable,'variable.mp4');
  const id='frei0r-video-proof';
  const project={version:1,id,name:id,width:1280,height:720,fps,tracks:[{id:'v',type:'visual',name:'Video'}],assets:[a,bad,silent,notCfr],clips:[]};
  assert.ok((await send('api/save',project)).status<300);
  const projectFile=path.join(c.store,'projects',id+'.cutstudio.json'),projectBefore=fs.readFileSync(projectFile);
  const media=()=>fs.readdirSync(path.join(c.store,'media')).sort(), before=media();
  const copy=(asset,fields={})=>send('api/native-tone-copy',{assetId:asset.id,mode:'invert0r',...fields});
  assert.equal((await copy(a)).data.reason,'externalUnavailable');
  assert.deepEqual(media(),before);
  execFileSync(py,['-B','frei0r_local.py','--register'],{cwd:repo});registered=true;
  assert.equal((await copy(bad)).data.reason,'externalVideo');
  assert.equal((await copy(notCfr)).data.reason,'externalVideo');
  assert.deepEqual(media(),before);
  assert.equal((await copy(a,{filter:'custom'})).data.reason,'mode');
  const direct=await copy(silent);
  assert.equal(direct.status,201,JSON.stringify(direct));assert.equal(direct.data.asset.hasAudio,false);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.$eval('[data-asset-id="'+a.id+'"] .asset-info',e=>e.click());
  await p.waitForSelector('#source-overlay[open]');await p.$eval('#native-tone-section summary',e=>e.click());
  await p.waitForFunction(()=>!document.querySelector('#native-tone-create').disabled);
  assert.equal(await p.$eval('#native-tone-mode',e=>e.value),'invert0r');
  assert.deepEqual(await p.$$eval('#native-tone-mode option',o=>o.filter(x=>!x.disabled).map(x=>x.value)),['invert0r']);
  const [response]=await Promise.all([p.waitForResponse(r=>new URL(r.url()).pathname==='/api/native-tone-copy'),p.click('#native-tone-create')]);
  const result=await response.json();assert.equal(response.status(),201,JSON.stringify(result));
  await p.waitForFunction(()=>/새 미디어를 추가|Added a new media item/.test(document.querySelector('#native-tone-status').textContent));
  const saved=path.join(c.store,'derived-check.mp4'),orig=path.join(c.store,'source.mp4');
  const download=async asset=>Buffer.from(await (await fetch(c.info.slice(0,-1)+asset.url)).arrayBuffer());
  fs.writeFileSync(saved,await download(result.asset));
  assert.deepEqual(await download(a),original);assert.deepEqual(fs.readFileSync(projectFile),projectBefore);
  const timing=file=>JSON.parse(execFileSync(probe,['-v','error','-select_streams','v:0','-show_packets','-show_streams',
    '-show_entries','stream=time_base,avg_frame_rate,duration_ts,start_pts,color_space,color_range,color_primaries,color_transfer:packet=pts,duration',
    '-of','json',file]));
  const timeA=timing(orig),timeB=timing(saved);
  assert.deepEqual(timeA.streams,timeB.streams);assert.equal(timeB.packets.length,n);
  const pts=o=>o.packets.slice().sort((x,y)=>x.pts-y.pts);
  assert.deepEqual(pts(timeA),pts(timeB));
  const decode=file=>execFileSync(ff,['-v','error','-i',file,'-an','-vf','scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb24',
    '-threads','1','-fps_mode','passthrough','-f','rawvideo','-']);
  const baseline=decode(orig), inverted=decode(saved);
  assert.equal(inverted.length,n*w*h*3);assert.equal(baseline.length,inverted.length);
  let max=0;
  for(let i=0;i<n;i++)for(const x of [20,74])for(let ch=0;ch<3;ch++){
   const offset=((i*h+30)*w+x)*3+ch;
   max=Math.max(max,Math.abs(inverted[offset]-(255-baseline[offset])));
  }
  assert.ok(max<=5,JSON.stringify({max}));
  const pcm=file=>execFileSync(ff,['-v','error','-i',file,'-map','0:a:0','-c:a','pcm_f32le','-f','f32le','-']);
  const sourceAudio=pcm(orig), outputAudio=pcm(saved);
  assert.ok(sourceAudio.some(x=>x));assert.deepEqual(outputAudio,sourceAudio);
  await p.$eval('#source-close',e=>e.click());await p.waitForFunction(()=>!document.querySelector('#source-overlay').open);
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await save;await p.reload({waitUntil:'networkidle0'});
  await p.$eval('[data-asset-id="'+result.asset.id+'"] .asset-add',e=>e.click());await p.waitForSelector('.tl-clip[data-kind=video]');
  assert.deepEqual(c.errors,[]);
  console.log('Frei0r video Mac:',{frames:n,keptPTS:pts(timeB).map(p=>p.pts),maxRgbCodeDifference:max,exactDecodedAudioBytes:outputAudio.length});
 }finally{
  try{await c.cleanup();}
  finally{if(registered){fs.unlinkSync(path.join(reg,'receipt.json'));fs.rmdirSync(reg);}}
 }
})().catch(e=>{console.error(e);process.exitCode=1;});
