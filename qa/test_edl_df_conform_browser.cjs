// Synthetic 29.97 original, independently pre-conformed 1:1, actual Mac editor cut round trip.
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',probe=ff.replace(/ffmpeg$/,'ffprobe');
const run=(exe,args)=>execFileSync(exe,args,{timeout:30000,maxBuffer:24*1024**2});
const frames=10;
const opts=['-c:v','libx264','-crf','0','-threads','1','-pix_fmt','yuv420p','-an'];
const decode=f=>run(ff,['-v','error','-i',f,'-pix_fmt','gray','-threads','1','-f','rawvideo','-']);
const peek=f=>JSON.parse(run(probe,['-v','error','-select_streams','v:0','-show_streams','-show_packets','-show_entries',
    'stream=avg_frame_rate,time_base:packet=pts,duration','-of','json',f]));
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const original=path.join(c.store,'original-2997.mp4'),conformed=path.join(c.store,'conform-30.mp4');
  run(ff,['-v','error','-f','lavfi','-i','nullsrc=s=160x96:r=30000/1001,geq=lum=\'30+20*N\':cb=128:cr=128','-frames:v',String(frames),...opts,original]);
  run(ff,['-v','error','-i',original,'-vf','settb=1/30000,setpts=N*1000','-r','30','-fps_mode','cfr',...opts,conformed]);
  const a0=peek(original),a1=peek(conformed);
  assert.equal(a0.streams[0].avg_frame_rate,'30000/1001');assert.equal(a1.streams[0].avg_frame_rate,'30/1');
  assert.deepEqual(decode(original),decode(conformed));assert.equal(a1.packets.length,frames);
  assert.equal(a0.packets.length,frames);
  const call=(route,data,name)=>fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
   body:name?data:JSON.stringify(data)});
  const add=async file=>{const r=await call('api/assets',fs.readFileSync(file),path.basename(file));assert.equal(r.status,201);return (await r.json()).asset;};
  const wrong=await add(original),right=await add(conformed),id='df-conform-intake';
  const seed={id,name:id,version:1,width:1280,height:720,fps:25,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[wrong,right],clips:[]};
  assert.ok((await call('api/save',seed)).ok);
  const files=path.join(c.store,'projects'),seedPath=path.join(files,id+'.cutstudio.json'),before=fs.readFileSync(seedPath),initialFiles=fs.readdirSync(files).sort();
  const headers='TITLE: 29.97 DF hard cuts\nFCM: DROP FRAME\n* CUT STUDIO FPS: 30000/1001\n* CUT STUDIO SOURCE ORIGIN: 00:00:59;27\n* CUT STUDIO RECORD ORIGIN: 00:09:59;28\n';
  const edl=headers+'001 R1 V C 00:00:59;29 00:01:00;04 00:09:59;29 00:10:00;02\n'+
                    '002 R1 V C 00:01:00;05 00:01:00;07 00:10:00;03 00:10:00;05\n';
  const file=path.join(c.store,'conform.edl');fs.writeFileSync(file,edl);
  const request={conform29df:true,fps:30,width:1280,height:720,edl,recordOrigin:'00:09:59;28',sourceOrigin:'00:00:59;27',
                 assetIds:[wrong.id,right.id],reelAssets:{R1:wrong.id}};
  const rejected=await call('api/exchange/edl/import',request);
  assert.equal(rejected.status,400);assert.match((await rejected.json()).error,/30fps 프레임 순서를 검증/);
  assert.deepEqual(fs.readdirSync(files).sort(),initialFiles);
  const noAttestation=await call('api/exchange/edl/import',{...request,conform29df:false});
  assert.equal(noAttestation.status,400);
  await p.goto(c.info,{waitUntil:'domcontentloaded'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'domcontentloaded'});
  await p.waitForFunction(id=>document.querySelector('#project-name')?.value===id,{},id);
  const upload=async input=>{
   await p.click('#exchange-menu summary');await p.click('[data-action=import-edl]');
   await (await p.$('#exchange-menu input[accept=".edl,text/plain"]')).uploadFile(input);
   await p.waitForSelector('#edl-df-report[open]');await p.waitForFunction(()=>!document.querySelector('#edl-df-conform-open').disabled);
   await p.click('#edl-df-conform-open');await p.waitForSelector('#edl-import-dialog[open]');
  };
  const apply = async previous=>{
   await p.click('#edl-df-conform-confirm');
   await p.click('#edl-import-dialog button[type=submit]');
   await p.waitForFunction(id=>localStorage.getItem('cutStudioLast')!==id,{timeout:10000},previous);
   return p.evaluate(()=>localStorage.getItem('cutStudioLast'));
  };
  await upload(file);await p.click('#edl-import-dialog button[type=submit]');
  assert.equal(await p.evaluate(()=>localStorage.getItem('cutStudioLast')),id);
  assert.equal(await p.$eval('#edl-import-dialog select[name=fps]',n=>n.value),'30');
  await p.click('#edl-link-reels');
  await p.waitForSelector('#edl-reel-fields select[data-reel=R1]');
  await p.select('#edl-reel-fields select[data-reel=R1]',right.id);
  const imported=await apply(id);
  const disk=path.join(files,imported+'.cutstudio.json'),fresh=()=>JSON.parse(fs.readFileSync(disk));
  const conformedMeta={fps:30,recordOrigin:'00:09:59;28',sourceOrigin:'00:00:59;27',reels:{[right.id]:'R1'},dfConform:true};
  assert.deepEqual(fresh().edlExchange,conformedMeta);
  const indices=p=>p.clips.map(c=>[c.start,c.duration,c.sourceIn].map(t=>Math.round(t*30)));
  assert.deepEqual(indices(fresh()),[[1,3,2],[5,2,6]]);
  // Edit a source in by one actual frame, keeping duration and record cut.
  const target=fresh().clips[0].id;
  await p.focus('.tl-clip[data-clip-id="'+target+'"]');await p.keyboard.press('Enter');
  await p.$eval('[data-clip-field=sourceIn]',e=>{e.value='0.100';e.dispatchEvent(new Event('change',{bubbles:true}));});
  const save=p.waitForResponse(r=>r.request().method()==='POST'&&r.ok()&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await save;
  assert.deepEqual(indices(fresh()),[[1,3,3],[5,2,6]]);
  assert.deepEqual(fresh().edlExchange,conformedMeta);
  const cdp=await p.createCDPSession(),dl=path.join(c.store,'download');fs.mkdirSync(dl);
  await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dl});
  p.removeAllListeners('dialog');let approvals=0;
  p.on('dialog',d=>{assert.match(d.message(),/29\.97 DF/);approvals++;return d.accept();});
  await p.click('#exchange-menu summary');await p.click('[data-action=export-edl]');
  let exported;
  for(let i=0;i<100&&!exported;i++){
    exported=fs.readdirSync(dl).find(x=>x.endsWith('-df-cuts.edl'));
    if(!exported)await new Promise(r=>setTimeout(r,50));
  }
  assert.ok(exported);assert.equal(approvals,1);
  const out=path.join(dl,exported),written=fs.readFileSync(out,'utf8');
  assert.match(written,/FCM: DROP FRAME/);
  assert.match(written,/00:01:00;02 00:01:00;05 00:09:59;29 00:10:00;02/);
  await upload(out);const roundtrip=await apply(imported);
  const reopened=JSON.parse(fs.readFileSync(path.join(files,roundtrip+'.cutstudio.json')));
  assert.deepEqual(indices(reopened),indices(fresh()));assert.deepEqual(reopened.edlExchange,conformedMeta);
  await p.click('#project-export');await p.waitForFunction(()=>!document.querySelector('#export-link').hidden,{timeout:30000});
  const picture=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download)),pix=decode(picture);
  assert.equal(pix.length,1280*720*7);
  const raw=decode(conformed),center=360*1280+640;
  for(const [i,frame] of [null,3,4,5,null,6,7].entries()){
   const expected=frame===null?0:raw[frame*160*96+48*160+80];
   const actual=pix[i*1280*720+center];
   assert.ok(Math.abs(actual-expected)<=3,JSON.stringify({i,frame,actual,expected}));
  }
  const withEffect={...reopened,clips:[{...reopened.clips[0],rotation:9},reopened.clips[1]]};
  assert.equal((await call('api/exchange/edl/export',withEffect)).status,400);
  assert.equal((await call('api/exchange/edl/import',{...request,reelAssets:{R1:right.id},recordOrigin:'00:09:59;27'})).status,400);
  assert.equal((await call('api/exchange/edl/export',{...reopened,fps:25})).status,400);
  assert.deepEqual(fs.readFileSync(seedPath),before);
  assert.deepEqual(c.errors,[]);
  console.log('29.97 DF labels across 1 and 10 minutes; edited native source indices verified at pixels [black,3,4,5,black,6,7], exact text and save/reopen.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
