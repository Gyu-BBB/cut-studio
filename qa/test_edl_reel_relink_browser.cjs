'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {launch}=require('./test_audio_meter_browser.cjs'),{execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const titles=['SOURCE_A','SOURCE_B'];
const edl=['TITLE: Renamed reel media','FCM: NON-DROP FRAME',
  '* CUT STUDIO FPS: 25','* CUT STUDIO RECORD ORIGIN: 10:00:00:00','* CUT STUDIO SOURCE ORIGIN: 01:00:00:00',
  '001  CAM_A V C 01:00:00:03 01:00:00:08 10:00:00:00 10:00:00:05',
  '* FROM FILE: /unavailable/old-camera-a.mp4',
  '002  CAM_B V C 01:00:00:07 01:00:00:12 10:00:00:07 10:00:00:12',
  '* FROM FILE: /unavailable/old-camera-b.mp4',''].join('\r\n');
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const post=async(route,body,filename)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},body:filename?body:JSON.stringify(body)});
   return [r.status,await r.json()];
  };
  const assets=[];
  for(const [i,name] of titles.entries()){
   const file=path.join(c.store,name+'.mp4');
   execFileSync(ff,['-v','error','-f','lavfi','-i','color='+(i?'blue':'red')+':s=320x180:r=25:d=1',
     '-c:v','libx264','-threads','1',file]);
   const [status,r]=await post('api/assets',fs.readFileSync(file),path.basename(file));
   assert.equal(status,201);assets.push(r.asset);
  }
  const base='edl-relink-source';
  const [status]=await post('api/save',{version:1,id:base,name:base,width:1280,height:720,fps:25,
    tracks:[{id:'v',type:'visual'}],assets,clips:[]});
  assert.equal(status,200);
  const pfile=id=>path.join(c.store,'projects',id+'.cutstudio.json');
  const original=fs.readFileSync(pfile(base));
  const f=path.join(c.store,'rename.edl');fs.writeFileSync(f,edl);
  const dl=path.join(c.store,'downloads');fs.mkdirSync(dl);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dl});
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),base);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},base);
  const load=async file=>{
   await p.click('#exchange-menu summary');await p.click('[data-action=import-edl]');
   await (await p.$('#exchange-menu input[accept=".edl,text/plain"]')).uploadFile(file);
   await p.waitForSelector('#edl-import-dialog[open]');
  };
  const submit=()=>p.click('#edl-import-dialog button[type=submit]');
  const readLast=()=>p.evaluate(()=>localStorage.getItem('cutStudioLast'));
  const issue='#edl-import-dialog [role=status]';
  await load(f);await submit();
  await p.waitForFunction(s=>document.querySelector(s).textContent.includes('먼저 가져오세요'),{},issue);
  assert.equal(await readLast(),base);
  await p.click('#edl-link-reels');
  await p.waitForSelector('#edl-reel-fields select[data-reel="CAM_B"]');
  assert.deepEqual(await p.$$eval('#edl-reel-fields select',es=>es.map(e=>[e.dataset.reel,e.value,e.options.length])),
   [['CAM_A','',3],['CAM_B','',3]]);
  const control=reel=>'#edl-reel-fields select[data-reel="'+reel+'"]';
  await p.select(control('CAM_A'),assets[0].id);
  await p.select(control('CAM_B'),assets[0].id);
  await submit();
  await p.waitForFunction(s=>document.querySelector(s).textContent.includes('등록 영상이 올바르지 않아요'),{},issue);
  assert.equal(await readLast(),base);
  await p.select(control('CAM_B'),assets[1].id);
  await submit();
  await p.waitForFunction(id=>localStorage.getItem('cutStudioLast')!==id&&document.querySelectorAll('.tl-clip[data-kind=video]').length===2,{},base);
  const resultId=await readLast(),result=JSON.parse(fs.readFileSync(pfile(resultId)));
  const timing=d=>d.clips.map(x=>[x.assetId,x.start,x.duration,x.sourceIn]);
  assert.deepEqual(timing(result),[[assets[0].id,0,.2,.12],[assets[1].id,.28,.2,.28]]);
  assert.deepEqual(result.edlExchange,{fps:25,recordOrigin:'10:00:00:00',sourceOrigin:'01:00:00:00',
    reels:{[assets[0].id]:'CAM_A',[assets[1].id]:'CAM_B'}});
  assert.ok(fs.readFileSync(pfile(base)).equals(original));
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind=video]').length===2);
  await p.click('#project-export');
  await p.waitForFunction(()=>!document.querySelector('#export-link').hidden,{timeout:30000});
  const output=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  const dec=execFileSync(ff,['-v','error','-i',output,'-an','-vf','scale=1:1','-pix_fmt','rgb24','-f','rawvideo','-']);
  assert.equal(dec.length,36);
  assert.ok([...Array(5)].every((_,i)=>dec[3*i]>240&&dec[3*i+2]<15));
  assert.ok(dec.subarray(5*3,7*3).every(n=>n<=1),'preserved two black gap frames');
  assert.ok([...Array(5)].every((_,i)=>dec[3*(7+i)+2]>240&&dec[3*(7+i)]<15));
  await p.keyboard.press('Escape');
  await p.click('#exchange-menu summary');await p.click('[data-action=export-edl]');
  let exported;for(let i=0;i<75&&!exported;i++){
   exported=fs.readdirSync(dl).find(x=>x.endsWith('.edl'));
   if(!exported)await new Promise(r=>setTimeout(r,80));
  }
  assert.ok(exported);
  const generated=path.join(dl,exported),normalized=fs.readFileSync(generated,'utf8');
  assert.match(normalized,/001\s+CAM_A\s+V\s+C\s+01:00:00:03/);
  assert.match(normalized,/002\s+CAM_B\s+V\s+C\s+01:00:00:07/);
  assert.ok(!normalized.includes('/unavailable/'));
  await load(generated);await submit();
  await p.waitForFunction(id=>localStorage.getItem('cutStudioLast')!==id,{},resultId);
  const second=JSON.parse(fs.readFileSync(pfile(await readLast())));
  assert.deepEqual(timing(second),timing(result));
  assert.deepEqual(second.edlExchange,result.edlExchange);
  const common={edl,fps:25,recordOrigin:'10:00:00:00',sourceOrigin:'01:00:00:00',assetIds:assets.map(a=>a.id)};
  const reject=async(changes)=>{
   const [status,result]=await post('api/exchange/edl/import',{...common,...changes});assert.equal(status,400,JSON.stringify(result));
  };
  await reject({reelAssets:{CAM_A:'not-local'}});
  await reject({reelAssets:{CAM_C:assets[0].id}});
  await reject({edl:edl.replace('old-camera-a.mp4','SOURCE_B.mp4'),reelAssets:{CAM_A:assets[0].id,CAM_B:assets[1].id}});
  await reject({edl:edl.replace('01:00:00:03 01:00:00:08','01:00:01:03 01:00:01:08'),reelAssets:{CAM_A:assets[0].id,CAM_B:assets[1].id}});
  await p.select('#ui-language','en');
  await load(f);
  assert.equal(await p.$eval('#edl-link-reels',e=>e.textContent),'Link reels to registered videos');
  await p.keyboard.press('Escape');
  assert.ok(fs.readFileSync(f,'utf8')===edl);
  assert.deepEqual(c.errors,[]);
  console.log('EDL NDF manual reel link, actual MP4 5 red + 2 black + 5 blue, local registry only, immutable inputs and native/EDL reopen.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
