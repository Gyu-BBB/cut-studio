const fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process'),assert=require('node:assert/strict');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const seconds=value=>{const [m,s,f]=value.split(':').map(Number);return 60*m+s+f/30;};
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const clip=path.join(c.store,'shuttle-visual-and-tone.mp4');
  cp.execFileSync(ff,['-v','error','-f','lavfi','-i',"color=red:s=160x90:r=30,drawbox=x=0:y=0:w=iw:h=ih:color=cyan:t=fill:enable='gte(t,5)'",
    '-f','lavfi','-i','sine=frequency=430:sample_rate=48000','-t','10','-c:v','libx264','-preset','ultrafast','-c:a','aac',clip]);
  await p.evaluateOnNewDocument(()=>{
   const original=Document.prototype.createElement;
   window.shuttleMedia=[];
   Document.prototype.createElement=function(tag,...args){
    const node=original.call(this,tag,...args);
    if(String(tag).toLowerCase()==='video')window.shuttleMedia.push(node);
    return node;
   };
  });
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(clip);await p.waitForSelector('.asset-card');
  await p.click('.asset-add');await p.waitForSelector('.tl-clip[data-kind=video]');
  const blur=()=>p.evaluate(()=>document.activeElement?.blur?.());
  const key=async k=>{await blur();await p.keyboard.press(k);};
  const location=async()=>seconds(await p.$eval('#playhead-time',e=>e.textContent));
  const status=()=>p.$eval('#playback-rate',e=>[e.dataset.direction,Number(e.dataset.speed)]);
  const exact=async (dir,rate)=>assert.deepEqual(await status(),[dir,rate]);
  const waitStatus=(dir,n)=>p.waitForFunction((dir,n)=>{
   const e=document.getElementById('playback-rate');return e.dataset.direction===dir&&+e.dataset.speed===n;
  },{timeout:4000},dir,n);
  const seek=async t=>{
    const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{
      const r=e.getBoundingClientRect();return [r.left+t*Number(document.querySelector('#timeline-zoom').value),r.top+r.height/2];
    },t);
    await p.mouse.click(...xy);
  };
  const mediaState=()=>p.evaluate(()=>{
   const n=[...window.shuttleMedia].reverse().find(e=>e.src.includes('/media/'));
   return n?{rate:n.playbackRate,paused:n.paused,muted:n.muted,time:n.currentTime}:null;
  });
  const pixel=()=>p.$eval('#viewer-canvas',e=>[...e.getContext('2d').getImageData(e.width/2,e.height/2,1,1).data].slice(0,3));
  const cyan=rgb=>rgb[0]<40&&rgb[1]>180&&rgb[2]>180;
  const red=rgb=>rgb[0]>180&&rgb[1]<40&&rgb[2]<40;
  const pixelUntil=name=>p.waitForFunction(name=>{
   const e=document.getElementById('viewer-canvas'),rgb=e.getContext('2d').getImageData(e.width/2,e.height/2,1,1).data;
   return name==='cyan'?rgb[0]<40&&rgb[1]>180&&rgb[2]>180:rgb[0]>180&&rgb[1]<40&&rgb[2]<40;
  },{timeout:4000},name);
  await seek(1);assert.ok(Math.abs(await location()-1)<.05);await exact('stopped',0);
  await key('l');await exact('forward',1);
  await sleep(300);
  let oneAt=await location(),m=await mediaState();
  assert.ok(oneAt>1.2&&oneAt<1.7&&m.rate===1&&!m.paused&&!m.muted,JSON.stringify({oneAt,m}));
  await key('l');await exact('forward',2);await sleep(260);
  const twoAt=await location();m=await mediaState();
  assert.ok(twoAt-oneAt>.37&&twoAt-oneAt<.95&&m.rate===2&&m.muted,JSON.stringify({oneAt,twoAt,m}));
  await key('l');await exact('forward',4);await key('l');await exact('forward',8);
  await key('l');await exact('forward',8);await key('k');await exact('stopped',0);
  const freeze=await location();await sleep(250);assert.equal(await location(),freeze);
  assert.ok((await mediaState()).paused);

  await seek(6.2);await pixelUntil('cyan');assert.ok(cyan(await pixel()));
  const upper=await location();await key('j');await exact('reverse',1);
  await sleep(320);const reverseAt=await location();m=await mediaState();
  assert.ok(reverseAt<upper-.2&&m.paused&&m.muted&&m.rate===1&&m.time<upper,JSON.stringify({upper,reverseAt,m}));
  await key('j');await exact('reverse',2);
  await pixelUntil('red');assert.ok(red(await pixel())); // Actual decoded video crossed its colour boundary backwards.
  await key('j');await exact('reverse',4);await key('j');await exact('reverse',8);
  await key('l');await exact('forward',1); // Opposite direction always starts at 1x.
  await key('Space');
  await exact('stopped',0);
  await key('Space');await exact('forward',1);
  await key('ArrowRight');await exact('stopped',0);
  const stepped=await location();await key('ArrowRight');assert.ok(Math.abs(await location()-stepped-1/30)<1e-6);
  await key('ArrowLeft');assert.equal(await location(),stepped);
  await key('l');await seek(2);await exact('stopped',0);assert.ok(Math.abs(await location()-2)<.05);

  await seek(.17);await key('j');await waitStatus('stopped',0);assert.equal(await location(),0);
  await key('j');await exact('stopped',0);assert.equal(await location(),0);
  await seek(9.8);await key('l');await waitStatus('stopped',0);assert.equal(await location(),10);
  await key('l');await exact('stopped',0);assert.equal(await location(),10);
  await key('Space');await exact('forward',1);assert.ok(await location()<.5);
  await key('k');await exact('stopped',0);

  await p.focus('#project-name');const before=await p.$eval('#project-name',e=>e.value);
  await p.keyboard.press('End');await p.keyboard.type('jkl');
  assert.ok((await p.$eval('#project-name',e=>e.value)).includes('jkl'));
  await exact('stopped',0);await blur();
  await p.click('#project-new');await p.waitForSelector('#new-overlay[open]');
  await p.$eval('#new-overlay button',e=>e.focus());
  await p.keyboard.press('l');await exact('stopped',0);
  assert.ok(await p.$('#new-overlay[open]'));await p.keyboard.press('Escape');
  await p.waitForFunction(()=>!document.getElementById('new-overlay').open);
  await seek(2);await blur();await p.keyboard.down('l');await exact('forward',1);
  await p.keyboard.down('l');await exact('forward',1);await p.keyboard.up('l');await key('k');
  await p.evaluate(()=>window.dispatchEvent(new KeyboardEvent('keydown',{key:'j',altKey:true})));
  await exact('stopped',0);
  await p.select('#ui-language','en');assert.match(await p.$eval('#playback-rate',e=>e.getAttribute('aria-label')),/Stopped/);
  assert.deepEqual(c.errors,[]);
  console.log('PASS JKL playback/time/speed, reverse actual decoded pixels, immediate K, 0/end and editor guards:',{oneAt,twoAt,freeze,upper,reverseAt,stepped});
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
