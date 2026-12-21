const fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process'),assert=require('node:assert/strict');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const approx=(a,b,t=.007)=>assert.ok(Math.abs(a-b)<t,JSON.stringify({a,b,t}));
const stored=c=>c?.audioCrossfade?.kind;
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const tone=(name,left,right)=>{
   const file=path.join(c.store,name+'.wav');
   execFileSync(ff,['-v','error','-f','lavfi','-i','aevalsrc='+left+'|'+right+':s=48000','-t','4','-c:a','pcm_s16le',file]);
   return file;
  };
  const a=tone('before','.24*sin(2*PI*360*t)','0'),b=tone('after','0','.20*sin(2*PI*810*t)');
  const blue=path.join(c.store,'picture.png');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=blue:s=96x54','-threads','1','-frames:v','1',blue]);
  await p.evaluateOnNewDocument(()=>{
   window.clipGains=new Map();
   const make=AudioContext.prototype.createMediaElementSource;
   AudioContext.prototype.createMediaElementSource=function(el){
    const node=make.call(this,el),connect=node.connect;
    node.connect=function(dest,...a){
     if(dest instanceof GainNode&&!window.clipGains.has(el.currentSrc||el.src))window.clipGains.set(el.currentSrc||el.src,dest);
     return connect.call(this,dest,...a);
    };
    return node;
   };
  });
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(a,b,blue);
  await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===3);
  const idOf=async name=>p.$$eval('.asset-card',(a,name)=>a.find(e=>e.querySelector('.asset-name').textContent===name)?.dataset.assetId,name);
  const ids={a:await idOf('before.wav'),b:await idOf('after.wav'),v:await idOf('picture.png')};
  const add=async id=>p.click('.asset-card[data-asset-id="'+id+'"] .asset-add');
  const seek=async t=>{
   const pos=await p.$eval('.tl-ruler .tl-line',(e,t)=>{const r=e.getBoundingClientRect();return [r.left+t*Number(document.querySelector('#timeline-zoom').value),r.top+r.height/2];},t);
   await p.mouse.click(...pos);
  };
  await add(ids.v);await add(ids.a);
  await p.$eval('[data-audio-fx="eq.enabled"]',e=>{e.checked=true;e.dispatchEvent(new Event('change',{bubbles:true}));});
  await p.$eval('[data-audio-fx="eq.bands.0.frequency"]',e=>{e.value='360';e.dispatchEvent(new Event('change',{bubbles:true}));});
  await p.$eval('[data-audio-fx="eq.bands.0.gain"]',e=>{e.value='3';e.dispatchEvent(new Event('change',{bubbles:true}));});
  await seek(2);await add(ids.b);
  const first=await p.$$eval('.tl-clip[data-kind=audio]',a=>a.find(x=>x.textContent.includes('before.wav')).dataset.clipId);
  const second=await p.$$eval('.tl-clip[data-kind=audio]',a=>a.find(x=>x.textContent.includes('after.wav')).dataset.clipId);
  const selectIncoming=async()=>{await p.focus('.tl-clip[data-clip-id="'+second+'"]');await p.keyboard.press('Enter');};
  assert.ok(await p.$eval('#audio-crossfade-apply',e=>!e.disabled));
  await p.$eval('#audio-meter-tracks',e=>e.open=true);
  const track='.cs-am-track-row[data-track-id=a1]';
  await p.$eval(track+' .cs-am-gain',e=>{e.value='-6';e.dispatchEvent(new Event('change',{bubbles:true}));});
  await p.$eval(track+' .cs-am-solo',e=>e.click());
  function wave(file,t,freq,channel){
   const d=execFileSync(ff,['-v','error','-ss',String(t),'-i',file,'-t','0.2','-vn','-af','pan=mono|c0='+channel,'-ar','8000','-f','f32le','-']);
   let sin=0,cos=0;
   for(let i=0;i<d.length/4;i++){const v=d.readFloatLE(i*4),theta=i*2*Math.PI*freq/8000;sin+=v*Math.sin(theta);cos+=v*Math.cos(theta);}
   return Math.hypot(sin,cos)*8/d.length;
  }
  const measure=(file,t)=>[wave(file,t,360,'FL'),wave(file,t,810,'FR')];
  const frame=file=>execFileSync(ff,['-v','error','-ss','3','-i',file,'-frames:v','1','-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','-']).subarray(0,3);
  const save=async()=>{
    const id=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
    await p.click('#project-save');await p.waitForFunction(()=>!document.querySelector('#project-save').disabled&&document.querySelector('#project-status').textContent.includes('저장했어요'));
    return JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  };
  const exportFile=async()=>{
    const old=await p.$eval('#export-link',e=>e.getAttribute('href'));
    await p.click('#project-export');
    await p.waitForFunction(old=>{
     const h=document.querySelector('#export-link'),e=document.querySelector('#project-status');
     return !h.hidden&&h.getAttribute('href')!==old||e.dataset.state==='error';
    },{timeout:30000},old);
    if(await p.$eval('#export-link',e=>e.hidden))throw Error(await p.$eval('#project-status',e=>e.textContent));
    return path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  };
  await p.select('#audio-crossfade-kind','gain'); // choosing alone is cancelable and does not edit
  let doc=await save();assert.equal(stored(doc.clips.find(x=>x.id===second)),undefined);
  assert.equal(doc.clips.find(x=>x.id===first).audioFX.eq.bands[0].gain,3);
  assert.equal(doc.tracks.find(x=>x.id==='a1').audioGainDb,-6);assert.equal(doc.tracks.find(x=>x.id==='a1').audioSolo,true);
  const base=await exportFile(), baseAmp=measure(base,2.9);assert.ok(baseAmp[0]>.15&&baseAmp[1]>.09,JSON.stringify(baseAmp));
  const apply=()=>p.$eval('#audio-crossfade-apply',e=>e.click());
  await p.select('#audio-crossfade-kind','gain');await apply();
  let file=await exportFile();const gain=measure(file,2.9);
  approx(gain[0],baseAmp[0]*.5);approx(gain[1],baseAmp[1]*.5);
  assert.deepEqual(frame(base),frame(file));
  const pre=measure(file,1),post=measure(file,4.5);
  approx(pre[0],baseAmp[0]);assert.ok(pre[1]<.002);assert.ok(post[0]<.002);approx(post[1],baseAmp[1]);
  await p.$eval('#undo',e=>e.click());assert.equal(await p.$('#audio-crossfade-remove'),null);
  await p.$eval('#redo',e=>e.click());assert.equal(await p.$eval('#audio-crossfade-kind',e=>e.value),'gain');
  await p.select('#audio-crossfade-kind','power');await apply();
  file=await exportFile();const power=measure(file,2.9);
  approx(power[0],baseAmp[0]*Math.SQRT1_2);approx(power[1],baseAmp[1]*Math.SQRT1_2);
  assert.deepEqual(frame(base),frame(file));
  await seek(2.7);await p.$eval('#playback-toggle',e=>e.click());
  const webGains=await p.waitForFunction(([a,b])=>{
   const find=id=>[...window.clipGains.entries()].find(([k])=>k.includes(id))?.[1]?.gain.value;
   const left=find(a),right=find(b);
   return left>=.62&&left<=.80&&right>=.60&&right<=.77?[left,right]:false;
  },{timeout:5000},[ids.a,ids.b]).then(x=>x.jsonValue());
  await p.$eval('#playback-toggle',e=>e.click());
  doc=await save();assert.equal(stored(doc.clips.find(x=>x.id===second)),'power');assert.equal(doc.clips.find(x=>x.id===second).audioCrossfade.fromId,first);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id="'+second+'"]');await selectIncoming();
  assert.equal(await p.$eval('#audio-crossfade-kind',e=>e.value),'power');
  await p.$eval('#audio-crossfade-remove',e=>e.click());assert.equal(await p.$('#audio-crossfade-remove'),null);
  await p.$eval('#undo',e=>e.click());assert.equal(await p.$eval('#audio-crossfade-kind',e=>e.value),'power');
  await p.$eval('.tl-track[data-track-id=a1] .tl-track-mute',e=>e.click());
  const silent=await exportFile();assert.ok(measure(silent,2.9).every(x=>x<.002));assert.deepEqual(frame(base),frame(silent));
  await p.$eval('#undo',e=>e.click());
  await seek(2.8);await add(ids.a);await selectIncoming();
  assert.ok(await p.$eval('#audio-crossfade-apply',e=>e.disabled));
  assert.match(await p.$eval('#audio-crossfade-controls .ceiHint',e=>e.textContent),/재생하지/);
  const rejected=measure(await exportFile(),2.9);
  approx(rejected[1],baseAmp[1]); // stale transition cannot fade either clip when a third overlaps.
  await p.select('#ui-language','en');
  assert.match(await p.$eval('#audio-crossfade-controls h3',e=>e.textContent),/Audio crossfade/);
  assert.deepEqual(c.errors,[]);
  console.log('PASS crossfade AAC equal gain/power, Web Audio taps, apply/remove/undo/reload, independent picture, FX/gain/mute, triple rejection:',{baseAmp,gain,power,webGains,rejected});
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});

