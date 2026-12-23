'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const title='컷 스튜디오 XML 테스트\nTitle & Gain';
const run=args=>execFileSync(ff,['-v','error','-nostdin','-threads','1',...args],{timeout:25000,maxBuffer:4*1024*1024});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try {
  for(const d of ['projects','media'])fs.chmodSync(path.join(c.store,d),0o700);
  const outputs=path.join(c.store,'mcp-render-output');fs.mkdirSync(outputs,{mode:0o700});
  const wav=path.join(c.store,'original-private.wav');
  execFileSync(ff,['-v','error','-f','lavfi','-i','sine=f=637:sample_rate=48000','-t','0.4','-c:a','pcm_s16le','-fflags','+bitexact',wav],{timeout:5000});
  const originals=fs.readFileSync(wav);
  async function post(endpoint,body,name){
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
    body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const asset=(await post('assets',originals,path.basename(wav))).asset;
  const pid='title-gain-fixture';
  const entry={id:pid,version:1,name:'private project',width:1280,height:720,fps:30,
   tracks:[{id:'v1',type:'visual',name:'private title track'},{id:'a1',type:'audio',name:'private audio track'}],assets:[asset],
   clips:[{id:'fixture-title-slot',kind:'text',trackId:'v1',start:1/30,duration:5/30,sourceIn:0,text:title,
       fontFamily:'Georgia',fontSize:52,color:'#2266ee',textAlign:'right',lineSpacing:8},
      {id:'fixture-gain-slot',kind:'audio',trackId:'a1',assetId:asset.id,start:0,duration:8/30,sourceIn:2/30,volume:.42}]};
  await post('save',entry);
  const downloads=fs.mkdtempSync(path.join(c.store,'native-export-'));
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(id){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(id=>localStorage.getItem('cutStudioLast')===id,{},id);
  }
  await open(pid);
  await p.waitForSelector('.tl-clip[data-clip-id=fixture-title-slot]');
  await p.click('#exchange-menu summary');
  await p.$$eval('#exchange-menu button',buttons=>buttons.find(b=>b.textContent==='컷·제목·마커 XML 내보내기').click());
  let native;
  for(let i=0;i<140&&!native;i++){
   const name=fs.readdirSync(downloads).find(f=>f.endsWith('.xml'));
   if(name)native=path.join(downloads,name);else await new Promise(r=>setTimeout(r,40));
  }
  assert.ok(native,'native Chrome XML not downloaded');
  const receipt=JSON.parse(execFileSync(py,['-B','qa/test_mcp_fcp7_title_gain.py',c.store,pid,asset.id,native],{
   env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:75000}));
  const relink=(await post('assets',originals,'source.wav')).asset;
  const receive='relink-title-gain';
  await post('save',{id:receive,version:1,name:receive,width:1280,height:720,fps:30,
   tracks:[{id:'a1',type:'audio'}],assets:[relink],clips:[]});
  async function importInto(id,file){
   await open(id);
   const saved=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.ok());
   await (await p.$('#exchange-menu > input[accept=".xml,text/xml,application/xml"]')).uploadFile(file);
   const result=await saved;
   assert.equal(result.status(),200);
   await p.waitForFunction(id=>localStorage.getItem('cutStudioLast')!==id,{},id);
   const to=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
   const db=path.join(c.store,'projects',to+'.cutstudio.json');
   const doc=JSON.parse(fs.readFileSync(db));
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
   return doc;
  }
  const originalReimport=await importInto(pid,native);
  const relinked=await importInto(receive,path.join(outputs,receipt.outputId+'.xml'));
  assert.notEqual(relinked.id,originalReimport.id);
  const tuple=doc=>{
   const t=doc.clips.find(c=>c.kind==='text'),a=doc.clips.find(c=>c.kind==='audio');
   return [[t.text,t.fontFamily,t.fontSize,t.color,t.textAlign,t.start,t.duration],
           [a.start,a.duration,a.sourceIn,a.volume]];
  };
  assert.deepEqual(tuple(relinked),tuple(originalReimport));
  assert.deepEqual(tuple(relinked),[[title,'Georgia',52,'#2266ee','right',1/30,5/30],[0,8/30,2/30,.42]]);
  assert.equal(relinked.clips.find(c=>c.kind==='audio').assetId,relink.id);
  assert.equal(originalReimport.clips.find(c=>c.kind==='audio').assetId,asset.id);
  async function render(id){
   await open(id);
   await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
   await p.click('#export-format-open');await p.click('input[name=format][value=prores422]');
   await p.click('#export-format-form button[type=submit]');await p.waitForSelector('#export-format-dialog[open]',{hidden:true});
   const prior=await p.$eval('#export-link',n=>n.download);
   await p.click('#project-export');
   await p.waitForFunction(old=>{const a=document.querySelector('#export-link');return !a.hidden&&a.download!==old;},{timeout:45000},prior);
   const file=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
   const frames=run(['-i',file,'-map','0:v:0','-pix_fmt','rgb24','-f','framehash','-hash','sha256','-']).toString()
     .split('\n').filter(l=>/^\s*\d+,/.test(l)).map(l=>l.split(',').at(-1).trim());
   const thumbnail=run(['-i',file,'-map','0:v:0','-vf','scale=160:90,format=rgb24','-f','rawvideo','-']);
   const pcm=run(['-i',file,'-vn','-ac','2','-ar','48000','-f','s16le','-']);
   return {frames,thumbnail,pcm};
  }
  const ref=await render(pid),fromNative=await render(originalReimport.id),fromMcp=await render(relinked.id);
  assert.deepEqual(fromMcp,fromNative);
  assert.deepEqual(fromMcp,ref);
  assert.equal(ref.frames.length,8);
  const stride=160*90*3;
  assert.equal(ref.thumbnail.length,8*stride);
  const frame=i=>ref.thumbnail.subarray(i*stride,(i+1)*stride);
  assert.equal(frame(0).some(v=>v>8),false);
  assert.equal(frame(7).some(v=>v>8),false);
  for(let i=1;i<6;i++)assert.ok(frame(i).some(v=>v>25),'title rendering must not be empty at '+i);
  assert.equal(ref.pcm.length,8*1600*4);
  assert.ok(ref.pcm.some(v=>v!==0),'gain source must remain audible');
  const rawStereo=run(['-i',wav,'-ac','2','-ar','48000','-f','s16le','-']);
  let worst=0;
  for(let n=0;n<ref.pcm.length/2;n++){
   const expected=rawStereo.readInt16LE(3200*4+2*n)*.42/.97; // default master limiter level compensation
   worst=Math.max(worst,Math.abs(ref.pcm.readInt16LE(n*2)-expected));
  }
  assert.ok(worst<=2,JSON.stringify({maxPcmGainError:worst}));
  assert.deepEqual(c.errors,[]);
  console.log('XCH-05: actual native Chrome static title and Audio Levels XML versus SDK exact normalized XML, original and both reimports/reopens preserve fields, 8 full decoded RGB hashes and 12,800 stereo PCM sample frames exactly.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
