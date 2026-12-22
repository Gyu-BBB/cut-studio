const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const cp=require('node:child_process'),ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const run=args=>cp.execFileSync(ff,['-v','error','-nostdin','-xerror',...args],{timeout:30000,maxBuffer:2*1024**2});
(async()=>{
 const c=await launch(),p=c.page,confirmations=[];
 p.removeAllListeners('dialog');p.on('dialog',d=>{confirmations.push(d.message());void d.accept();});
 try{
  const video=path.join(c.store,'Source A.mp4'),wav=path.join(c.store,'Audio A.wav');
  run(['-f','lavfi','-i','color=c=red:s=1280x720:r=25:d=1','-c:v','libx264','-threads','1','-pix_fmt','yuv420p',video]);
  run(['-f','lavfi','-i','aevalsrc=0.2*sin(2*PI*431*t)+0.1*sin(2*PI*287*t*t)|0.2*sin(2*PI*719*t):s=48000:d=1','-c:a','pcm_s16le',wav]);
  async function post(route,data,filename){
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',
     ...(filename?{'X-Filename':filename}:{})},body:filename?data:JSON.stringify(data)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const refs=[];
  for(const f of [video,wav])refs.push((await post('api/assets',fs.readFileSync(f),encodeURIComponent(path.basename(f)))).asset);
  assert.deepEqual(refs[1].aafPcmSource,{samples:48000});
  const id='fcp-audio-portfolio';
  await post('api/save',{version:1,id,name:id,width:1280,height:720,fps:25,tracks:[{id:'v',name:'V',type:'visual'}],assets:refs,clips:[]});
  const beforePath=path.join(c.store,'projects',id+'.cutstudio.json'),before=fs.readFileSync(beforePath);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(id=>document.querySelector('#project-name').value===id&&document.querySelectorAll('.asset-card').length===2,{},id);
  const orig=path.resolve(__dirname,'fixtures/fcpxml-connected-wav.fcpxml');
  const wrong=path.join(c.store,'different-source.fcpxml');
  fs.writeFileSync(wrong,fs.readFileSync(orig,'utf8').replace('Audio%20A.wav','Missing.wav'));
  const pick=async filename=>{
   const req=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/exchange/fcpxml/import');
   await (await p.$('#exchange-menu input[accept^=".fcpxml"]')).uploadFile(filename);
   return req;
  };
  assert.ok((await pick(wrong)).status()>=400);
  assert.equal(await p.evaluate(()=>localStorage.getItem('cutStudioLast')),id);
  assert.equal((await pick(orig)).status(),200);
  await p.waitForSelector('.tl-clip[data-kind=audio]');
  assert.equal(await p.$$eval('.tl-clip[data-kind=video]',x=>x.length),1);
  const importedId=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));assert.notEqual(importedId,id);
  const imported=JSON.parse(fs.readFileSync(path.join(c.store,'projects',importedId+'.cutstudio.json')));
  assert.deepEqual(imported.clips.map(x=>[x.kind,x.start,x.duration,x.sourceIn,x.volume]),
    [['video',.08,.52,.48,0],['audio',.2,.24,.32,1]]);
  assert.deepEqual(imported.assets.map(a=>a.id).sort(),refs.map(a=>a.id).sort());
  assert.ok(confirmations.some(s=>s.includes('연결 WAV 컷: 1')&&s.includes('원본 프로젝트는 그대로')));
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-kind=audio]');
  await p.$eval('#playback-toggle',n=>n.focus());await p.keyboard.press('Enter');
  await p.waitForFunction(()=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(640,360,1,1).data[0]>200);
  await p.click('#export-format-open');await p.click('input[name=format][value=prores422]');
  await p.click('#export-format-form button[type=submit]');await p.waitForSelector('#export-format-dialog[open]',{hidden:true});
  await p.click('#project-export');await p.waitForSelector('#export-link:not([hidden])',{timeout:45000});
  const mov=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
  const rgb=run(['-i',mov,'-an','-vf','scale=1:1','-pix_fmt','rgb24','-f','rawvideo','-']);
  assert.equal(rgb.length,15*3);assert.deepEqual([...rgb.subarray(0,6)],[0,0,0,0,0,0]);assert.ok(rgb[6]>200);
  const pcm=f=>run(['-i',f,'-vn','-ac','2','-f','s16le','-']);
  const actual=pcm(mov),source=pcm(wav),lead=9600,from=15360,len=11520;
  assert.equal(actual.length,28800*4);
  assert.deepEqual(actual.subarray(0,lead*4),Buffer.alloc(lead*4));
  assert.deepEqual(actual.subarray((lead+len)*4),Buffer.alloc((28800-lead-len)*4));
  // Normal export's limiter has 0.97 ceiling and automatic makeup gain.
  // The fixture is entirely below the threshold; only the constant 1/.97 is expected.
  let maxDelta=0;
  for(let i=0;i<len*2;i++){
   const expected=source.readInt16LE((from*2+i)*2)/.97;
   maxDelta=Math.max(maxDelta,Math.abs(actual.readInt16LE((lead*2+i)*2)-expected));
  }
  assert.ok(maxDelta<=2,JSON.stringify({maxDelta,lead,from,len}));
  assert.deepEqual(fs.readFileSync(beforePath),before);assert.deepEqual(c.errors,[]);
  console.log({fps:25,videoFrames:rgb.length/3,lead,from,len,pcmDelta:maxDelta});
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
