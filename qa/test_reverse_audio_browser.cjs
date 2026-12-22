// Mac: CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_reverse_audio_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const ffout=(...args)=>execFileSync(ff,['-v','error',...args]);
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const src=path.join(c.store,'reverse-audio-source.mp4'),w=96,h=54,fps=30,srcLen=60;
  const pixels=Buffer.alloc(w*h*3*srcLen);
  for(let i=0;i<srcLen;i++)pixels.fill(25+((i*37)%191),i*w*h*3,(i+1)*w*h*3);
  const audioExpr='aevalsrc=0.08*sin(2*PI*431*t)+0.06*sin(2*PI*911*t*t)|0.11*sin(2*PI*571*t)-0.06*sin(2*PI*213*t*t):s=48000:d=2';
  execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgb24','-s',w+'x'+h,'-r','30','-i','-',
   '-f','lavfi','-i',audioExpr,'-t','2','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-threads','1',src],{input:pixels});
  const call=async(route,body,file)=>{
    const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?body:JSON.stringify(body)});
    return r;
  };
  const original=fs.readFileSync(src),upload=await call('api/assets',original,'known-stereo.mp4');
  assert.ok(upload.ok,await upload.clone().text());const {asset}=await upload.json();
  assert.equal(asset.reverseAudioSamples,96000);
  const id='reverse-with-source-audio',start=2,sourceIn=37,count=18;
  const clip={id:'clip',kind:'video',trackId:'v',assetId:asset.id,start:start/fps,sourceIn:sourceIn/fps,duration:count/fps};
  const project={version:1,id,name:id,width:1280,height:720,fps,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],clips:[clip]};
  assert.ok((await call('api/save',project)).ok);
  for(const patch of [{reverseAudio:true},{reverseAudio:false,reverseVideo:true},{reverseAudio:true,reverseVideo:true,audioFadeIn:.1}]){
   const invalid=await call('api/save',{...project,clips:[{...clip,...patch}]});assert.equal(invalid.status,400,await invalid.clone().text());
  }
  const read=()=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'))).clips[0];
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  const open=async()=>{await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');};
  await open();await p.click('#clip-retime');await p.select('#clip-retime-mode','reverse-audio');
  assert.equal(await p.$eval('#clip-retime-apply',n=>n.disabled),false);
  assert.match(await p.$eval('#clip-retime-status',n=>n.textContent),/54 → 37.*내보내기/);
  assert.match(await p.$eval('#clip-retime-dialog form',n=>n.textContent),/미리보기에서 이 클립은 무음/);
  await p.click('#clip-retime-apply');
  const save=async()=>{const pending=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');await p.click('#project-save');await pending;};
  await save();assert.equal(read().reverseAudio,true);
  await open();await p.click('#clip-retime');assert.equal(await p.$eval('#clip-retime-mode',e=>e.value),'reverse-audio');
  await p.click('#clip-retime-close');await p.click('#export-format-open');
  await p.click('#export-format-form [value=prores422]');await p.click('#export-format-form button[type=submit]');
  const render=async(selector='#project-export')=>{
   const old=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click(selector);
   await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==old;},{timeout:40000},old);
   return path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  };
  const file=await render(), out=ffout('-i',file,'-vf','format=rgb24,crop=1:1:640:360','-threads','1','-f','rawvideo','-');
  assert.equal(out.length,(start+count)*3);
  for(let i=0;i<count;i++)assert.ok(Math.abs(out[(start+i)*3]-(25+(((sourceIn+count-1-i)*37)%191)))<=6,[i,out[(start+i)*3]].join(':'));
  const decoded=ffout('-i',src,'-vn','-f','f32le','-'), result=ffout('-i',file,'-vn','-f','s24le','-');
  const step=1600, temporal=start*step, first=sourceIn*step, samples=count*step;
  assert.equal(result.length,(temporal+samples)*6);
  assert.ok(result.subarray(0,temporal*6).every(x=>x===0));
  let maxDelta=0;
  for(let k=0;k<samples;k++)for(let channel=0;channel<2;channel++){
    const ref=decoded.readFloatLE(((first+samples-1-k)*2+channel)*4)*2**23/.97;
    const actual=result.readIntLE(((temporal+k)*2+channel)*3,3);
    maxDelta=Math.max(maxDelta,Math.abs(ref-actual));
  }
  assert.ok(maxDelta<2,JSON.stringify({maxDelta,firstSample:result.readIntLE(temporal*6,3)}));
  const rangeStart=start+3,rangeEnd=start+11;
  const ranged={...project,clips:[{...clip,reverseVideo:true,reverseAudio:true}],exportRange:{in:rangeStart/fps,out:rangeEnd/fps}};
  assert.ok((await call('api/save',ranged)).ok);
  await open();await p.click('#sequence-marks');
  const range=await render('#range-export');
  const rangePCM=ffout('-i',range,'-vn','-f','s24le','-');
  assert.deepEqual(rangePCM,result.subarray(rangeStart*step*6,rangeEnd*step*6));
  let rangeVideo=ffout('-i',range,'-vf','format=rgb24,crop=1:1:640:360','-threads','1','-f','rawvideo','-');
  assert.equal(rangeVideo.length,(rangeEnd-rangeStart)*3);
  for(let i=0;i<rangeVideo.length;i++)assert.ok(Math.abs(rangeVideo[i]-out[rangeStart*3+i])<=3);
  await p.click('#export-format-open');await p.click('#export-stems-master');
  const stems=await render('#export-stems');
  const bytes=(file,name)=>execFileSync('/usr/bin/unzip',['-p',file,name]);
  const floatPCM=(file)=>execFileSync(ff,['-v','error','-f','wav','-i','pipe:0','-f','f32le','-'],
                                      {input:bytes(file,'track-01.wav')});
  const masterPCM=(file)=>execFileSync(ff,['-v','error','-f','wav','-i','pipe:0','-f','s24le','-'],
                                       {input:bytes(file,'master-reference.wav')});
  const floatFull=floatPCM(stems);
  assert.equal(floatFull.length,(temporal+samples)*8);
  assert.ok(floatFull.subarray(0,temporal*8).every(x=>x===0));
  for(let k=0;k<samples;k++)for(let ch=0;ch<2;ch++){
   assert.equal(floatFull.readFloatLE((temporal+k)*8+4*ch),decoded.readFloatLE((first+samples-1-k)*8+4*ch));
  }
  await p.click('#export-format-open');
  const fullWAV=await render('#export-wav');
  assert.deepEqual(masterPCM(stems),ffout('-i',fullWAV,'-f','s24le','-'));
  await p.click('#sequence-marks');await p.click('#range-stems-master');
  const rangeStems=await render('#range-export-stems');
  assert.deepEqual(floatPCM(rangeStems),floatFull.subarray(rangeStart*step*8,rangeEnd*step*8));
  await p.click('#sequence-marks');
  const rangeWAV=await render('#range-export-wav');
  assert.deepEqual(masterPCM(rangeStems),ffout('-i',rangeWAV,'-f','s24le','-'));
  assert.deepEqual(masterPCM(rangeStems),masterPCM(stems).subarray(rangeStart*step*6,rangeEnd*step*6));
  const before=fs.readdirSync(path.join(c.store,'exports')).sort();
  for(const patch of [{reverseAudio:true,reverseVideo:false},{audioFadeIn:.1},{sourceIn:1.6}]){
   const denied=await call('api/render',{...ranged,clips:[{...ranged.clips[0],...patch}],exportFormat:'wavTrackStems',stemsMasterReference:true});
   assert.equal(denied.status,400);
  }
  assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')).sort(),before);
  await p.keyboard.press('Escape');
  await p.click('#clip-retime');await p.select('#clip-retime-mode','reverse');await p.click('#clip-retime-apply');
  const silent=await render();
  assert.deepEqual(ffout('-i',silent,'-vf','format=rgb24,crop=1:1:640:360','-threads','1','-f','rawvideo','-'),out);
  assert.ok(ffout('-i',silent,'-vn','-f','s24le','-').every(x=>x===0));await save();assert.equal(read().reverseAudio,undefined);
  assert.deepEqual(Buffer.from(await (await fetch(c.info.replace(/\/$/,'')+asset.url)).arrayBuffer()),original);
  assert.deepEqual(c.errors,[]);
  console.log('CUT-21 explicit reverse audio: 18 original video frames and 28,800 stereo source samples in exact reverse order; 3,200 preceding samples stay silent; eight-frame In/Out PCM exactly matches the full MOV crop; stems exact reverse Float32 samples and full/range master PCM24 parity; max PCM 24-bit delta '+maxDelta+'.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
