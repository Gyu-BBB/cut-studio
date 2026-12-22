// Optional independent stock volume proof; never reads a user project.
const {launch}=require('./test_audio_meter_browser.cjs');
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const app=process.env.CUT_STUDIO_KDENLIVE_BUNDLE,ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
assert.ok(app,'Specify existing Kdenlive bundle');assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
const spec=fs.readFileSync(path.join(app,'Contents/Resources/effects/volume.xml'),'utf8');
assert.match(spec,/tag="volume" id="volume" type="audio"/);assert.match(spec,/name="level" default="0"/);
const roundtrip=process.argv.includes('--roundtrip-export');
const melt=path.join(app,'Contents/MacOS/melt'),count=19200;
const run=(exe,args,opts={})=>execFileSync(exe,args,{timeout:40000,maxBuffer:2*1024*1024,...opts});
const pcm=file=>run(ff,['-v','error','-i',file,'-map','0:a:0','-c:a','pcm_s24le','-f','s24le','-']);
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const work=fs.realpathSync(fs.mkdtempSync(path.join(c.store,'stock-volume-fixtures-')));
  const source=path.join(work,'source.wav');
  // Different L/R frequencies and changing envelope prove stereo and time order.
  run(ff,['-v','error','-f','lavfi','-i','aevalsrc=0.22*sin(2*PI*431*t)*(0.8+t)|0.12*cos(2*PI*777*t)*(1-t):s=48000:d=0.4','-c:a','pcm_s24le',source]);
  const original=pcm(source);assert.equal(original.length,count*6);
  const env={...process.env,HOME:work,CFFIXED_USER_HOME:work,XDG_CONFIG_HOME:work,XDG_CACHE_HOME:work,XDG_DATA_HOME:work,TMPDIR:work,QT_QPA_PLATFORM:'offscreen'};
  const sandbox=['-p','(version 1) (allow default) (deny file-write*) (allow file-write* (subpath '+JSON.stringify(work)+') (literal "/dev/null")) (deny network*)'];
  function reference(db,level=null){
   const out=path.join(work,'stock-'+db+'.wav');
   run('/usr/bin/sandbox-exec',[...sandbox,melt,'-profile','atsc_720p_30',source,'in=0','out=11',
    '-filter','volume','level='+(level??('0='+db)),'-consumer','avformat:'+out,'vn=1','acodec=pcm_s24le',
    'frequency=48000','channels=2','threads=1','real_time=-1','-silent'],{env,cwd:work});
   const result=pcm(out);assert.equal(result.length,original.length);
   return result;
  }
  const post=async(route,body,name)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const {asset}=await post('api/assets',fs.readFileSync(source),'source.wav');
  const id='stock-volume-proof';
  await post('api/save',{id,name:id,version:1,width:1280,height:720,fps:30,tracks:[{id:'a',name:'Audio',type:'audio'}],assets:[asset],
    clips:[{id:'sample',assetId:asset.id,trackId:'a',kind:'audio',start:0,sourceIn:0,duration:.4,volume:.74}]});
  await p.goto(c.info,{waitUntil:'domcontentloaded'});
  const open=async()=>{
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'domcontentloaded'});
   await p.waitForFunction(id=>document.querySelector('#project-name')?.value===id&&document.querySelector('.tl-clip'),{},id);
   await p.focus('.tl-clip');await p.keyboard.press('Enter');await p.waitForSelector('#kdenlive-stack-file');
  };
  await open();
  const saved=path.join(c.store,'projects',id+'.cutstudio.json'),loadClip=()=>JSON.parse(fs.readFileSync(saved)).clips[0];
  const originalClip=loadClip();
  let approve=false,asked=0;
  p.removeAllListeners('dialog');p.on('dialog',d=>{if(d.type()==='beforeunload')return d.accept();asked++;assert.match(d.message(),/\bdB/);return approve?d.accept():d.dismiss();});
  async function clickStock(name,level,additional=''){
   const xml=path.join(work,name+'.xml');
   fs.writeFileSync(xml,'<effectgroup id="Stock '+name+'" type="customAudio" parentIn="27"><effect id="volume"><property name="level">'+level+'</property>'+additional+'</effect></effectgroup>');
   const reply=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/kdenlive/effect-stack');
   await (await p.$('#kdenlive-stack-file')).uploadFile(xml);
   const r=await reply;
   await p.waitForFunction(()=>!document.querySelector('#kdenlive-stack-import').disabled);
   return r.status();
  }
  assert.equal(await clickStock('cancel','0=-6'),200);assert.equal(asked,1);
  const firstSave=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await firstSave;assert.deepEqual(loadClip(),originalClip);
  assert.equal(await clickStock('animated','0=-6;8=-12'),400);
  assert.equal(await clickStock('nonstock-control','0=-6','<property name="normalise">1</property>'),400);
  assert.equal(asked,1);approve=true;
  const observations={};
  const cdp=roundtrip?await p.createCDPSession():null;
  if(cdp)await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:work,eventsEnabled:true});
  for(const db of [0,-6,3]){
   assert.equal(await clickStock('gain-'+db,'0='+db),200);
   const gain=10**(db/20);
   await p.waitForFunction(()=>document.querySelector('#project-status')?.textContent.includes('프리셋을 적용'));
   const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');await save;
   const changed=loadClip();assert.equal(changed.volume,gain);
   assert.deepEqual({...changed,volume:originalClip.volume},originalClip);
   let exportedLevel=null;
   if(roundtrip){
    const title='Gain proof '+db;
    await p.type('#preset-title',title);await p.click('#kdenlive-volume-export');
    const downloaded=path.join(work,title+'.xml');
    for(let i=0;!fs.existsSync(downloaded)&&i<120;i++)await new Promise(r=>setTimeout(r,40));
    const text=fs.readFileSync(downloaded,'utf8');
    assert.match(text,/<effectgroup[^>]+type="customAudio"/);
    assert.match(text,/<effect id="volume">/);
    exportedLevel=text.match(/<property name="level">([^<]+)<\/property>/)?.[1];
    assert.equal(exportedLevel,'0='+db);
    const again=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/kdenlive/effect-stack');
    await (await p.$('#kdenlive-stack-file')).uploadFile(downloaded);assert.equal((await again).status(),200);
    await p.waitForFunction(()=>!document.querySelector('#kdenlive-stack-import').disabled);
    const savedAgain=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
    await p.click('#project-save');await savedAgain;assert.equal(loadClip().volume,gain);
   }
   const prior=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click('#export-format-open');await p.click('#export-stems');
   await p.waitForFunction(prev=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==prev;},{timeout:30000},prior);
   const zip=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   const stem=path.join(work,'cut-stem-'+db+'.wav');
   fs.writeFileSync(stem,run(process.env.PYTHON||'python3',['-B','-c',`import json,sys,zipfile
with zipfile.ZipFile(sys.argv[1]) as f:
 m=json.loads(f.read("manifest.json")); assert len(m["tracks"])==1 and not m["masterLimiterApplied"]
 assert m["samplesPerChannel"]==19200 and m["sampleRate"]==48000 and m["channels"]==2
 sys.stdout.buffer.write(f.read(m["tracks"][0]["file"]))`,zip]));
   const out=pcm(stem);
   const native=reference(db,exportedLevel);assert.equal(native.length,out.length);
   let maxApp=0,maxMlt=0,maxCross=0,power=0,resultPower=0;
   for(let i=0;i<out.length;i+=3){
    const input=original.readIntLE(i,3),a=out.readIntLE(i,3),b=native.readIntLE(i,3),expected=Math.round(input*gain);
    maxApp=Math.max(maxApp,Math.abs(a-expected));maxMlt=Math.max(maxMlt,Math.abs(b-expected));maxCross=Math.max(maxCross,Math.abs(a-b));
    power+=input*input;resultPower+=a*a;
   }
   const actualDb=10*Math.log10(resultPower/power);assert.ok(Math.abs(actualDb-db)<.001);
   observations[db]={samplesPerChannel:count,maxApp,maxMlt,maxCross,actualDb};
   assert.ok(maxApp<=3&&maxMlt<=3&&maxCross<=3,JSON.stringify(observations));
  }
  await open();
  assert.ok(await p.$eval('[data-clip-field=volume]',e=>Number(e.value)>130), 'persisted gain visible on reopen');
  assert.equal(asked,roundtrip?7:4);assert.ok(fs.readFileSync(path.join(c.store,'media',asset.id+'.wav')).equals(fs.readFileSync(source)));
  assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({roundtrip,observations}));
  if(process.env.CUT_STUDIO_STOCK_SERIAL==='1')console.log('CUT_STOCK_REPORT '+JSON.stringify({case:'volume',roundtrip,metrics:Object.fromEntries([0,-6,3].flatMap(db=>[[db+'dBcrossPCM24',observations[db].maxCross],[db+'dBnativePCM24',observations[db].maxApp],[db+'dBmltPCM24',observations[db].maxMlt]])),samplesPerChannel:count,atomicUnsupported:true}));
 }finally{await c.cleanup();}
})().then(()=>{if(process.env.CUT_STUDIO_STOCK_SERIAL==='1')process.exit(0);})
.catch(e=>{console.error(e);if(process.env.CUT_STUDIO_STOCK_SERIAL==='1')process.exit(1);process.exitCode=1;});
