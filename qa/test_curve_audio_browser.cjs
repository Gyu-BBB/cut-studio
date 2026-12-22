'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const run=(...args)=>execFileSync(ff,['-v','error',...args],{maxBuffer:8*1024*1024,timeout:45000});
(async()=>{
 const lab=await launch(),p=lab.page;
 try{
  const src=path.join(lab.store,'stereo-curve.mp4'),frames=72,w=96,h=54,projectId='curve-audio';
  const bytes=Buffer.alloc(w*h*3*frames);
  const grey=i=>25+(i*37)%191;
  for(let i=0;i<frames;i++)bytes.fill(grey(i),i*w*h*3,(i+1)*w*h*3);
  execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgb24','-s',w+'x'+h,'-r','30','-i','-',
   '-f','lavfi','-i','aevalsrc=0.18*sin(2*PI*440*t)|0.09*sin(2*PI*673*t):s=48000:d=2.4',
   '-t','2.4','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-threads','1',src],{input:bytes});
  const call=(route,data,file)=>fetch(lab.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?data:JSON.stringify(data)});
  const original=fs.readFileSync(src),uploaded=await call('api/assets',original,'stereo-curve.mp4');
  assert.ok(uploaded.ok,await uploaded.clone().text());const {asset}=await uploaded.json();
  assert.equal(asset.reverseAudioSamples,115200);
  const first=3,offset=13,n=36,start=137,fps=30;
  const duration=n/fps,clip={id:'clip',kind:'video',trackId:'v',assetId:asset.id,start:first/fps,sourceIn:offset/fps,duration};
  const project={version:1,id:projectId,name:projectId,width:1280,height:720,fps,
   tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],clips:[clip],
   exportRange:{in:(first+8)/fps,out:(first+24)/fps}};
  assert.ok((await call('api/save',project)).ok);
  for(const bad of [{curveAudio:true},{speedCurve:'linear-custom-137',curveAudio:'true'},
       {speedCurve:'linear-custom-137',curveAudio:true,curveHold:{frame:8,frames:3}}]){
   const invalid=await call('api/save',{...project,clips:[{...clip,...bad}]});assert.equal(invalid.status,400,await invalid.clone().text());
  }
  await p.goto(lab.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),projectId);
  async function reopen(){
   await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
   await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');
  }
  await reopen();await p.click('#clip-retime');await p.select('#clip-retime-mode','linear-custom');
  await p.$eval('#clip-curve-custom-start',(e,n)=>{e.value=String(n);e.dispatchEvent(new Event('input',{bubbles:true}));},start);
  assert.equal(await p.$eval('#clip-curve-audio',e=>e.checked),false);
  await p.click('#clip-curve-audio');assert.match(await p.$eval('#clip-retime-dialog',e=>e.textContent),/음높이도 변해요/);
  assert.equal(await p.$eval('#clip-retime-apply',e=>e.disabled),false);await p.click('#clip-retime-apply');
  const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await saved;
  const disk=JSON.parse(fs.readFileSync(path.join(lab.store,'projects',projectId+'.cutstudio.json')));
  assert.deepEqual(disk.clips.map(c=>[c.start,c.sourceIn,c.duration,c.speedCurve,c.curveAudio]),[[first/fps,offset/fps,duration,'linear-custom-137',true]]);
  await reopen();await p.click('#clip-retime');assert.ok(await p.$eval('#clip-curve-audio',e=>e.checked));await p.click('#clip-retime-close');
  async function exportFile(selector){
   const previous=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click(selector);await p.waitForFunction(prev=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==prev;},{timeout:40000},previous);
   const file=path.join(lab.store,'exports',await p.$eval('#export-link',e=>e.download));
   await p.keyboard.press('Escape');return file;
  }
  const video=await exportFile('#project-export');
  const rgb=run('-i',video,'-an','-vf','format=rgb24,crop=1:1:640:360','-threads','1','-f','rawvideo','-');
  assert.equal(rgb.length,(first+n)*3);
  for(let j=0;j<n;j++){
   const expected=offset+Math.floor((start*n*j+(100-start)*j*j)/(100*n));
   assert.ok(Math.abs(rgb[(first+j)*3]-grey(expected))<=5,[j,expected,rgb[(first+j)*3]]);
  }
  await p.click('#export-format-open');
  const wav=await exportFile('#export-wav');
  const pcm=run('-i',wav,'-f','f32le','-');
  assert.equal(pcm.length,(first+n)*1600*8);
  assert.ok(pcm.subarray(0,first*1600*8).every(x=>x===0));
  function frequency(data,channel,t){
   const pos=Math.round((first/fps+t)*48000),half=1920,cross=[];
   for(let i=pos-half;i<pos+half;i++){
    const a=data.readFloatLE((i*2+channel)*4),b=data.readFloatLE(((i+1)*2+channel)*4);
    if(a<0&&b>=0)cross.push(i-a/(b-a));
   }
   assert.ok(cross.length>12);
   return 48000*(cross.length-1)/(cross.at(-1)-cross[0]);
  }
  const peaks=[];
  const videoAudio=run('-i',video,'-vn','-f','f32le','-');
  for(const data of [pcm,videoAudio])for(const [channel,tone] of [440,673].entries())for(const t of [.15,.6,1.05]){
   const measured=frequency(data,channel,t),expected=tone*(1.37-.74*t/duration);
   assert.ok(Math.abs(measured-expected)<5,{measured,expected,channel,t});peaks.push(+measured.toFixed(2));
  }
  await p.click('#sequence-marks');const ranged=await exportFile('#range-export-wav');
  const rangePcm=run('-i',ranged,'-f','f32le','-');
  assert.deepEqual(rangePcm,pcm.subarray((first+8)*1600*8,(first+24)*1600*8));
  const member=(zip,name)=>execFileSync('/usr/bin/unzip',['-p',zip,name]);
  const floatWav=input=>execFileSync(ff,['-v','error','-f','wav','-i','pipe:0','-f','f32le','-'],{input});
  await p.click('#export-format-open');await p.click('#export-stems-master');
  const stems=await exportFile('#export-stems');
  const stemFloat=floatWav(member(stems,'track-01.wav'));
  assert.equal(stemFloat.length,pcm.length);
  assert.deepEqual(floatWav(member(stems,'master-reference.wav')),pcm);
  await p.click('#sequence-marks');
  const rangeStems=await exportFile('#range-export-stems');
  assert.deepEqual(floatWav(member(rangeStems,'track-01.wav')),stemFloat.subarray((first+8)*1600*8,(first+24)*1600*8));
  await p.click('#clip-retime');
  await p.click('#clip-curve-audio');await p.click('#clip-retime-apply');
  await p.click('#export-format-open');const silent=await exportFile('#export-wav');
  assert.ok(run('-i',silent,'-f','f32le','-').every(x=>x===0));
  assert.deepEqual(Buffer.from(await (await fetch(lab.info.replace(/\/$/,'')+asset.url)).arrayBuffer()),original);
  assert.deepEqual(lab.errors,[]);
  console.log('Mac Chrome curve resample: exact 36 frame IDs, full 62400 stereo samples (4800 silent lead), identical range; WAV + AAC measured frequencies',peaks);
 }finally{await lab.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
