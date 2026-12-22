const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const cp=require('node:child_process'),ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const two=process.env.CUT_STUDIO_QA_FCPXML_TWO_WAV==='1';
const count=two?2:1;
const run=args=>cp.execFileSync(ff,['-v','error','-nostdin','-xerror',...args],{timeout:30000,maxBuffer:2*1024**2});
(async()=>{
 const c=await launch(),p=c.page,confirmations=[];
 p.removeAllListeners('dialog');p.on('dialog',d=>{confirmations.push(d.message());void d.accept();});
 try{
  const video=path.join(c.store,'Source A.mp4'),wav=path.join(c.store,'Audio A.wav'),wavB=path.join(c.store,'Audio B.wav');
  run(['-f','lavfi','-i','color=c=red:s=1280x720:r=25:d=1','-c:v','libx264','-threads','1','-pix_fmt','yuv420p',video]);
  run(['-f','lavfi','-i','aevalsrc=0.2*sin(2*PI*431*t)+0.1*sin(2*PI*287*t*t)|0.2*sin(2*PI*719*t):s=48000:d=1','-c:a','pcm_s16le',wav]);
  if(two)run(['-f','lavfi','-i','aevalsrc=0.1*sin(2*PI*523*t)|0.1*sin(2*PI*827*t):s=48000:d=1','-c:a','pcm_s16le',wavB]);
  async function post(route,data,filename){
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',
     ...(filename?{'X-Filename':filename}:{})},body:filename?data:JSON.stringify(data)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const refs=[];
  for(const f of two?[video,wav,wavB]:[video,wav])refs.push((await post('api/assets',fs.readFileSync(f),encodeURIComponent(path.basename(f)))).asset);
  assert.deepEqual(refs[1].aafPcmSource,{samples:48000});
  const id='fcp-audio-portfolio';
  await post('api/save',{version:1,id,name:id,width:1280,height:720,fps:25,tracks:[{id:'v',name:'V',type:'visual'}],assets:refs,clips:[]});
  const beforePath=path.join(c.store,'projects',id+'.cutstudio.json'),before=fs.readFileSync(beforePath);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction((id,count)=>document.querySelector('#project-name').value===id&&document.querySelectorAll('.asset-card').length===count,{},id,refs.length);
  let orig=path.resolve(__dirname,'fixtures/fcpxml-connected-wav.fcpxml');
  if(two){
   const xml=fs.readFileSync(orig,'utf8').replace('</resources>',
     '<asset id="r4" name="Audio B.wav" start="3s" duration="1s" hasVideo="0" hasAudio="1" audioRate="48000" audioSources="1" audioChannels="2"><media-rep kind="original-media" src="file:///fixture/Audio%20B.wav"/></asset></resources>')
     .replace('</asset-clip>','<asset-clip ref="r4" name="Room" lane="-1" offset="224/25s" start="78/25s" duration="1/25s" srcEnable="audio"/></asset-clip>');
   orig=path.join(c.store,'two-anchors.fcpxml');fs.writeFileSync(orig,xml);
  }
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
    [['video',.08,.52,.48,0],['audio',.2,.24,.32,1],...(two?[['audio',.56,.04,.12,1]]:[])]);
  assert.deepEqual(imported.assets.map(a=>a.id).sort(),refs.map(a=>a.id).sort());
  assert.ok(confirmations.some(s=>s.includes('연결 WAV 컷: '+count)&&s.includes('원본 프로젝트는 그대로')));
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-kind=audio]');
  await p.$eval('#playback-toggle',n=>n.focus());await p.keyboard.press('Enter');
  await p.waitForFunction(()=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(640,360,1,1).data[0]>200);
  async function render(){
   await p.click('#export-format-open');await p.click('input[name=format][value=prores422]');
   await p.click('#export-format-form button[type=submit]');await p.waitForSelector('#export-format-dialog[open]',{hidden:true});
   const prior=await p.$eval('#export-link',n=>n.download);
   await p.click('#project-export');
   await p.waitForFunction(old=>{const a=document.querySelector('#export-link');return !a.hidden&&a.download!==old;},{timeout:45000},prior);
   const mov=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
   return {rgb:run(['-i',mov,'-an','-vf','scale=1:1','-pix_fmt','rgb24','-f','rawvideo','-']),
           pcm:run(['-i',mov,'-vn','-ac','2','-f','s16le','-'])};
  }
  const originalRender=await render();
  const downloaded=path.join(c.store,'downloads');fs.mkdirSync(downloaded);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloaded});
  // Actual browser menu click, confirmation and completed download, not an API-only approximation.
  const openExport=async action=>{
   await p.$eval('#exchange-menu summary',n=>n.focus());await p.keyboard.press('Enter');
   const button='[data-action="'+action+'"]';await p.waitForSelector(button);
   await p.$eval(button,n=>n.focus());await p.keyboard.press('Enter');
  };
  const waitDownload=async name=>{
   const file=path.join(downloaded,name);
   for(let i=0;i<200&&!fs.existsSync(file);i++)await new Promise(r=>setTimeout(r,50));
   assert.ok(fs.existsSync(file),name);return file;
  };
  const versionReq=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/exchange/fcpxml/export-with-wav');
  await openExport('export-fcpxml-wav');assert.equal((await versionReq).status(),200);
  const xml=await waitDownload('FCPXML PCM-cuts-wav.fcpxml');
  assert.ok(confirmations.some(s=>s.includes('연결 WAV 컷: '+count)&&s.includes('로컬 파일 주소')));
  const body=fs.readFileSync(xml,'utf8');
  assert.match(body,/<fcpxml version="1\.10">/);
  assert.match(body,/<asset-clip[^>]*lane="-1" offset="3\/5s" start="8\/25s" duration="6\/25s" srcEnable="audio"/);
  if(two)assert.match(body,/<asset-clip[^>]*lane="-1" offset="24\/25s" start="3\/25s" duration="1\/25s" srcEnable="audio"/);
  if(process.env.CUT_STUDIO_APPLE_FCPXML_DTD){
   cp.execFileSync('/usr/bin/xmllint',['--nonet','--noout','--dtdvalid',process.env.CUT_STUDIO_APPLE_FCPXML_DTD,xml]);
  }
  await openExport('export-fcpxml');
  const videoOnly=await waitDownload('FCPXML PCM-cuts.fcpxml');
  assert.match(fs.readFileSync(videoOnly,'utf8'),/<fcpxml version="1\.14">/);
  assert.doesNotMatch(fs.readFileSync(videoOnly,'utf8'),/lane="-1"/);
  assert.ok(confirmations.some(s=>s.includes('이미지·텍스트·오디오 클립: '+count)));
  assert.equal((await pick(xml)).status(),200);
  await p.waitForFunction(before=>localStorage.getItem('cutStudioLast')!==before,{},importedId);
  const rebuiltId=await p.evaluate(()=>localStorage.getItem('cutStudioLast')), rebuilt=JSON.parse(fs.readFileSync(path.join(c.store,'projects',rebuiltId+'.cutstudio.json')));
  const cutValues=p=>p.clips.map(x=>[x.kind,x.assetId,x.start,x.duration,x.sourceIn,x.volume]);
  assert.deepEqual(cutValues(rebuilt),cutValues(imported));
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-kind=audio]');
  const rebuiltRender=await render();
  assert.deepEqual(rebuiltRender,originalRender);
  assert.equal(rebuiltRender.rgb.length,15*3);assert.deepEqual([...rebuiltRender.rgb.subarray(0,6)],[0,0,0,0,0,0]);assert.ok(rebuiltRender.rgb[6]>200);
  const lead=9600,len=11520;
  assert.equal(rebuiltRender.pcm.length,28800*4);
  assert.deepEqual(rebuiltRender.pcm.subarray(0,lead*4),Buffer.alloc(lead*4));
  assert.ok(rebuiltRender.pcm.subarray(lead*4,(lead+len)*4).some(b=>b));
  const second=two?26880:28800;
  assert.deepEqual(rebuiltRender.pcm.subarray((lead+len)*4,second*4),Buffer.alloc((second-lead-len)*4));
  if(two){
   const body=rebuiltRender.pcm.subarray(second*4);assert.equal(body.length,1920*4);
   const source=run(['-i',wavB,'-vn','-ac','2','-f','s16le','-']);
   let delta=0;
   for(let i=0;i<3840;i++)delta=Math.max(delta,Math.abs(body.readInt16LE(i*2)-
       source.readInt16LE(5760*4+i*2)/.97));
   assert.ok(delta<=1.1,JSON.stringify({secondSampleDelta:delta}));
  }
  const bad=structuredClone(imported);bad.clips[1].volume=.5;
  const rejected=await fetch(c.info+'api/exchange/fcpxml/export-with-wav',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(bad)});
  assert.ok(rejected.status>=400);assert.ok(!(await rejected.json()).xml);
  assert.deepEqual(fs.readFileSync(beforePath),before);assert.deepEqual(c.errors,[]);
  console.log('Actual Mac download FCPXML 1.10 WAV / 1.14 video-only, DTD-valid, reimport exact timings and byte-identical 15 decoded video frames / stereo PCM'+(process.env.CUT_STUDIO_APPLE_FCPXML_DTD?' (Apple 1.10 DTD)':''));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
