const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'), {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', rate=48000,n=rate*3;
function source(){
 let state=42;
 return Float32Array.from({length:n},(_,i)=>{
   state=(Math.imul(state,1664525)+1013904223)>>>0;
   const t=i/rate,active=t>=1&&t<2;
   return .005*(state/2147483648-1)+.004*Math.sin(2*Math.PI*1300*t)+(active?.10*Math.sin(2*Math.PI*500*t)+.035*Math.sin(2*Math.PI*1700*t):0);
 });
}
function levels(arr){
 let r=0,c=0,s=0,peak=0;
 for(let i=.5*rate;i<.9*rate;i++)r+=arr[i]*arr[i];
 for(let i=1.3*rate;i<1.7*rate;i++){
   const angle=i*2*Math.PI*500/rate; c+=arr[i]*Math.cos(angle);s+=arr[i]*Math.sin(angle);peak=Math.max(peak,Math.abs(arr[i]));
 }
 return [Math.sqrt(r/(.4*rate)),2*Math.hypot(c,s)/(.4*rate),peak].map(x=>20*Math.log10(x));
}
const projectName='AUD-05 Noise fixture';
(async()=>{
 const c=await launch(),p=c.page,signal=source();
 const fixture=path.join(c.store,'voice.wav');
 execFileSync(ff,['-v','error','-f','f32le','-ar','48000','-ac','1','-i','-','-c:a','pcm_s16le',fixture],{input:Buffer.from(signal.buffer)});
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');
  await p.$eval('#new-project-form [name=name]',(e,v)=>e.value=v,projectName);
  await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(fixture);await p.waitForSelector('.asset-add');await p.click('.asset-add');
  const clip='.tl-clip[data-kind=audio]';await p.click(clip);
  const set=(key,v)=>p.$eval('[data-audio-fx="'+key+'"]',(e,value)=>{
     e.closest('details').open=true;
     if(e.type==='checkbox')e.checked=value;else e.value=String(value);
     e.dispatchEvent(new Event('change',{bubbles:true}));
  },v);
  const render=async()=>{
     await p.click('#project-export');const link='#export-link:not([hidden])';await p.waitForSelector(link,{timeout:30000});
     const url=await p.$eval(link,e=>e.href),r=await fetch(url);assert.ok(r.ok);
     const b=execFileSync(ff,['-v','error','-i','-','-map','0:a:0','-ar','48000','-ac','1','-f','f32le','-'],{input:Buffer.from(await r.arrayBuffer())});
     return new Float32Array(b.buffer,b.byteOffset,b.length/4);
  };
  const bypass=levels(await render());
  await set('eq.bands.0.frequency',500);await set('eq.bands.0.gain',3);await set('eq.enabled',true);
  const eq=levels(await render());
  await set('noiseReduction.threshold',-36);await set('noiseReduction.depth',12);await set('noiseReduction.enabled',true);
  await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  const saved=fs.readdirSync(path.join(c.store,'projects')).map(f=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',f)))).find(x=>x.name===projectName);
  const settings=saved.clips[0].audioFX;
  assert.deepEqual(settings.noiseReduction,{enabled:true,threshold:-36,depth:12});
  assert.equal(settings.eq.bands[0].gain,3);
  await p.reload({waitUntil:'networkidle0'});await p.click('#project-open');await p.waitForSelector('#project-list button');
  await p.$$eval('#project-list button',(a,v)=>a.find(b=>b.textContent.includes(v)).click(),projectName);
  await p.waitForFunction(()=>!document.querySelector('#open-overlay').open&&document.querySelector('.tl-clip[data-kind=audio]'));await p.click(clip);
  assert.equal(await p.$eval('[data-audio-fx="noiseReduction.enabled"]',e=>e.checked),true);
  const active=levels(await render());
  assert.ok(active[0]<eq[0]-8&&Math.abs(active[1]-eq[1])<.75&&Math.abs(active[2]-eq[2])<.75&&eq[1]-bypass[1]>2.7,[bypass,eq,active]);
  const rendered=await p.evaluate(async({signal,settings,rate})=>{
   const results=[];
   for(const options of [{eq:settings.eq},settings]){
    const ctx=new OfflineAudioContext(1,signal.length,rate),src=ctx.createBufferSource(),input=ctx.createGain(),gain=ctx.createGain();
    src.buffer=ctx.createBuffer(1,signal.length,rate);src.buffer.copyToChannel(Float32Array.from(signal),0);
    src.connect(input);input.connect(gain);gain.connect(ctx.destination);
    const fx=window.CutStudioAudioFX;await fx.warmUp(ctx);fx.apply(ctx,{input,gain},options);src.start();
    const arr=(await ctx.startRendering()).getChannelData(0);
    results.push(Array.from(arr));
   }
   return results;
  },{signal:Array.from(signal),settings,rate});
  const [webEq,webActive]=rendered.map(levels);
  assert.ok(webActive[0]<webEq[0]-8&&Math.abs(webActive[1]-webEq[1])<.75&&Math.abs(webActive[2]-webEq[2])<.75,[webEq,webActive]);
  await p.select('#ui-language','en');await p.click(clip);assert.match(await p.$eval('.cs-afx',e=>e.textContent),/Low-level noise reduction/);
  assert.deepEqual(c.errors,[]);
  console.log('AUD-05 dB [quiet noise RMS, 500Hz voice, voice peak]. MP4 bypass/EQ/processed:',[bypass,eq,active],'; browser EQ/processed:',[webEq,webActive]);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
