const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'), {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', rate=48000, secs=2, n=rate*secs;
const settings={dehum:{enabled:true,frequency:60},deesser:{enabled:true,frequency:6500,threshold:-20,depth:8}};
const amp=(read,f,start)=>{
 let r=0,i=0,base=(start+.5)*rate,size=rate/2;
 for(let j=0;j<size;j++){const p=2*Math.PI*f*j/rate,v=read(base+j);r+=v*Math.cos(p);i+=v*Math.sin(p);}
 return Math.hypot(r,i)*2/size;
};
const projectName='Aud09 Fixture';
(async()=>{
 const c=await launch(),p=c.page;
 const fixture=path.join(c.store,'dialogue.wav');
 const pcm=Buffer.alloc(n*2);
 for(let i=0;i<n;i++){
   const t=i/rate,z=.12*Math.sin(2*Math.PI*500*t)+.09*Math.sin(2*Math.PI*60*t)+(t<1?.012:.32)*Math.sin(2*Math.PI*6500*t);
   pcm.writeInt16LE(Math.round(z*32767),2*i);
 }
 execFileSync(ff,['-v','error','-f','s16le','-ar','48000','-ac','1','-i','-','-c:a','pcm_s16le',fixture],{input:pcm});
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');
  await p.$eval('#new-project-form [name=name]',(e,v)=>e.value=v,projectName);
  await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(fixture);
  await p.waitForSelector('.asset-add');
  await p.click('.asset-add');
  const clip='.tl-clip[data-kind=audio]';
  await p.waitForSelector(clip);await p.click(clip);
  const set=async(key,value)=>{
    const sel='[data-audio-fx="'+key+'"]';
    await p.$eval(sel,(e,v)=>{
      e.closest('details').open=true;
      if(e.type==='checkbox')e.checked=v;
      else e.value=String(v);
      e.dispatchEvent(new Event('change',{bubbles:true}));
    },value);
  };
  for(const [group,values] of Object.entries(settings))for(const [key,val] of Object.entries(values))await set(group+'.'+key,val);
  await p.click('#project-save');
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  const saved=fs.readdirSync(path.join(c.store,'projects')).map(f=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',f)))).find(x=>x.name===projectName);
  const fx=saved.clips.find(x=>x.kind==='audio').audioFX;
  assert.deepEqual(fx.dehum,settings.dehum);assert.deepEqual(fx.deesser,settings.deesser);
  await p.reload({waitUntil:'networkidle0'});
  await p.click('#project-open');await p.waitForSelector('#project-list button');
  await p.$$eval('#project-list button',(a,v)=>a.find(b=>b.textContent.includes(v)).click(),projectName);
  await p.waitForFunction(()=>!document.querySelector('#open-overlay').open&&document.querySelector('.tl-clip[data-kind=audio]'));
  await p.click(clip);
  assert.equal(await p.$eval('[data-audio-fx="dehum.frequency"]',e=>e.value),'60');
  assert.equal(await p.$eval('[data-audio-fx="deesser.enabled"]',e=>e.checked),true);
  const exportSel='#project-export', link='#export-link:not([hidden])';
  async function render(){
    await p.click(exportSel);await p.waitForSelector(link,{timeout:30000});
    const url=await p.$eval(link,e=>e.href),r=await fetch(url);assert.ok(r.ok);
    return execFileSync(ff,['-v','error','-i','-','-map','0:a:0','-ar','48000','-ac','1','-f','f32le','-'],{input:Buffer.from(await r.arrayBuffer())});
  }
  const active=await render();
  await set('dehum.enabled',false);await set('deesser.enabled',false);
  const bypass=await render();
  const diff=(f,s)=>20*Math.log10(amp(j=>active.readFloatLE(j*4),f,s)/amp(j=>bypass.readFloatLE(j*4),f,s));
  const measured=[diff(60,1),diff(6500,1),diff(6500,0),diff(500,1)];
  assert.ok(measured[0]<-26&&measured[1]<-4&&Math.abs(measured[2])<2&&Math.abs(measured[3])<1.2,JSON.stringify(measured));
  // Exercise browser Worklet served by the same app, using its actual effect graph.
  const browser=await p.evaluate(async({settings,rate,n})=>{
    const original=Array.from({length:n},(_,i)=>{
      const t=i/rate;
      return .12*Math.sin(2*Math.PI*500*t)+.04*Math.sin(2*Math.PI*50*t)+.09*Math.sin(2*Math.PI*60*t)+(t<1?.012:.32)*Math.sin(2*Math.PI*6500*t);
    });
    const fx=window.CutStudioAudioFX, result=[];
    for(const opts of [settings,{}, {dehum:{enabled:true,frequency:50}}]){
      const ctx=new OfflineAudioContext(1,n,rate),src=ctx.createBufferSource(),input=ctx.createGain(),gain=ctx.createGain();
      src.buffer=ctx.createBuffer(1,n,rate);src.buffer.copyToChannel(Float32Array.from(original),0);
      src.connect(input); input.connect(gain);gain.connect(ctx.destination);
      await fx.warmUp(ctx);fx.apply(ctx,{input,gain},opts);src.start();
      const arr=(await ctx.startRendering()).getChannelData(0);
      function amp(f,s){let r=0,i=0;for(let j=0;j<rate/2;j++){const a=2*Math.PI*f*j/rate,x=arr[(s+.5)*rate+j];r+=x*Math.cos(a);i+=x*Math.sin(a);}return 4*Math.hypot(r,i)/rate;}
      result.push([amp(60,1),amp(6500,1),amp(6500,0),amp(500,1),amp(50,1)]);
    }
    return result.map(v=>v.map((a,i)=>20*Math.log10(a/result[1][i])));
  },{settings,rate,n});
  assert.ok(browser[0][0]<-26&&browser[0][1]<-3&&Math.abs(browser[0][2])<1.2&&Math.abs(browser[0][3])<1,JSON.stringify(browser));
  assert.ok(Math.abs(browser[2][0])<.4&&browser[2][4]<-26,JSON.stringify(browser));
  await p.select('#ui-language','en');
  await p.click(clip);
  assert.match(await p.$eval('.cs-afx',e=>e.textContent),/Mains frequency/);
  assert.deepEqual(c.errors,[]);
  console.log('AUD-09 dB [hum, loud S, quiet S, voice] MP4',measured.map(x=>x.toFixed(2)),'WebAudio',browser[0].slice(0,4).map(x=>x.toFixed(2)));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
