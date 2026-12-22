const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',id='pkg-audio';
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const manifest=path.resolve(__dirname,'../examples/voice-presence.cutfx.json'),raw=fs.readFileSync(manifest,'utf8');
  async function json(route,data,filename,status){
    const r=await fetch(c.info+route,data===undefined?undefined:{method:'POST',headers:{'X-Cut-Studio':'local',
      'Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},
      body:filename?data:JSON.stringify(data)});
    assert.ok(status?r.status===status:r.ok,await r.clone().text());return r.json();
  }
  const pkg=(d,status)=>json('api/effect-packages',d,null,status);
  for(const mutate of [
   x=>x.filters.push(x.filters[0]), x=>x.filters[0].settings.midQ=0,
   x=>x.filters[0].settings.midHz='1000:foo=bar', x=>x.filters[0].settings.lowGain='file:///tmp/raw',
   x=>x.filters[0].settings.midGain={control:'missing'},x=>x.filters.push({type:'photoGray',settings:{}}),
   x=>x.controls[0].max=19
  ]){
   const d=JSON.parse(raw);mutate(d);await pkg({action:'install',manifest:JSON.stringify(d)},400);
  }
  const pathReg=path.join(c.store,'effect-packages-v1.json');assert.ok(!fs.existsSync(pathReg));
  const fx=JSON.parse(raw);fx.id='example.dynamics.test';
  fx.filters.push({type:'compressor',settings:{threshold:{control:'cutoff'},ratio:4,attack:12,release:130}},
                  {type:'limiter',settings:{ceiling:{control:'cutoff'}}});
  fx.controls.push({id:'cutoff',label:'Threshold',type:'integer',min:-18,max:-1,default:-8});
  const {item:tested}=await pkg({action:'install',manifest:JSON.stringify(fx)});
  const ids={id:tested.id,revision:tested.revision};
  await pkg({action:'apply',...ids,values:{presence:8,cutoff:-10}},400);
  await pkg({action:'set-enabled',...ids,enabled:true});
  const native=await pkg({action:'apply',...ids,values:{presence:8,cutoff:-10}});
  assert.deepEqual(native.audioFX.compressor,{enabled:true,threshold:-10,ratio:4,attack:12,release:130});
  assert.deepEqual(native.audioFX.limiter,{enabled:true,ceiling:-10});
  await pkg({action:'apply',...ids,values:{presence:8,cutoff:-20}},400);
  await pkg({action:'remove',...ids});

  const wav=path.join(c.store,'tone.wav');
  execFileSync(ff,['-v','error','-f','lavfi','-i','aevalsrc=0.07*sin(2*PI*1000*t)+0.04*sin(2*PI*300*t):s=48000:d=1.2','-c:a','pcm_s24le',wav]);
  const {asset}=await json('api/assets',fs.readFileSync(wav),'tone.wav');
  const existing={volume:.7,audioFX:{eq:{enabled:true,bands:[{},{frequency:1000,q:3,gain:-2},{}]},limiter:{enabled:true,ceiling:-8}}};
  const source={version:1,id,name:id,width:1280,height:720,fps:30,tracks:[{id:'a',name:'Audio',type:'audio'}],
    assets:[asset],clips:[{id:'tone',kind:'audio',trackId:'a',assetId:asset.id,start:0,duration:1.2,...existing}]};
  const file=path.join(c.store,'projects',id+'.cutstudio.json');
  await json('api/save',source);
  async function render(){
    const project=JSON.parse(fs.readFileSync(file));
    const {id:token}=await json('api/render',{...project,exportFormat:'prores422'});
    for(let i=0;i<200;i++){
      const task=await json('api/render/'+token);
      assert.notEqual(task.state,'failed',JSON.stringify(task));
      if(task.state==='complete'){
       const out=path.join(c.store,'exports',task.filename);
       const audioCodec=execFileSync(ff.replace(/ffmpeg$/,'ffprobe'),['-v','error','-select_streams','a:0','-show_entries','stream=codec_name',
         '-of','default=nw=1:nk=1',out],{encoding:'utf8'}).trim();
       assert.equal(audioCodec,'pcm_s24le');
       return execFileSync(ff,['-v','error','-i',out,'-map','0:a:0','-ac','1','-ar','48000','-c:a','pcm_s24le','-f','s24le','-']);
      }
      await new Promise(r=>setTimeout(r,80));
    } throw Error('PCM render timed out');
  }
  const before=await render();
  function amplitude(bytes,hz){
   let cos=0,sin=0;
   for(let i=12000;i<36000;i++){
     const v=bytes.readIntLE(i*3,3)/8388608, phase=2*Math.PI*i*hz/48000;
     cos+=v*Math.cos(phase);sin+=v*Math.sin(phase);
   }return Math.hypot(cos,sin);
  }
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function load(){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(id=>document.querySelector('#project-name').value===id&&document.querySelector('.tl-clip'),{},id);
   await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');
   await p.waitForSelector('#effect-packages');
   await p.click('#effect-packages summary');
  }
  const notice=s=>p.waitForFunction(s=>document.querySelector('#project-status').textContent.includes(s),{timeout:15000},s);
  let allow=true,replaceNotices=0;
  p.removeAllListeners('dialog');p.on('dialog',d=>{if(/교체할까요|Replace the listed/.test(d.message()))replaceNotices++;
    void(allow?d.accept():d.dismiss());});
  await load();
  const visual=path.resolve(__dirname,'../examples/soft-mono.cutfx.json');
  await (await p.$('#fxpkg-file')).uploadFile(visual);
  await notice('패키지 종류가 달라요');
  assert.deepEqual((await pkg({action:'list'})).items,[]);
  await (await p.$('#fxpkg-file')).uploadFile(manifest);
  await notice('패키지를 설치했어요');
  await p.click('#fxpkg-enable');
  await p.waitForFunction(()=>!document.querySelector('#fxpkg-apply').disabled);
  await p.$eval('#fxpkg-controls input',n=>{n.value='8';});
  allow=false;await p.click('#fxpkg-apply');
  await p.waitForFunction(()=>!document.querySelector('#fxpkg-apply').disabled);
  assert.equal(replaceNotices,1);
  await p.click('#project-save');await notice('저장했어요');
  assert.equal(JSON.parse(fs.readFileSync(file)).clips[0].audioFX.eq.bands[1].gain,-2);
  await p.waitForFunction(()=>document.querySelector('#fxpkg-select option[value="example.voice-presence"]'));
  await p.select('#fxpkg-select','example.voice-presence');
  await p.$eval('#fxpkg-controls input',n=>{n.value='8';});
  allow=true;await p.click('#fxpkg-apply');await notice('오디오 효과를 적용했어요');
  await p.click('#project-save');await notice('저장했어요');
  const disk=fs.readFileSync(file),configured=JSON.parse(disk).clips[0];
  assert.equal(configured.audioFX.eq.bands[1].gain,8);
  assert.deepEqual(configured.audioFX.limiter,{enabled:true,ceiling:-8});
  assert.equal(configured.volume,.7);assert.equal(configured.assetId,asset.id);
  const applied=await render();
  const gain=hz=>20*Math.log10(amplitude(applied,hz)/amplitude(before,hz));
  assert.ok(Math.abs(gain(1000)-10)<.1,gain(1000));
  assert.ok(Math.abs(gain(300))<.2,gain(300));
  await load();await p.waitForFunction(()=>document.querySelector('#fxpkg-select option[value="example.voice-presence"]'));
  await p.select('#fxpkg-select','example.voice-presence');await p.click('#fxpkg-remove');
  await p.waitForFunction(()=>!document.querySelector('#fxpkg-select option[value="example.voice-presence"]'));
  assert.deepEqual((await pkg({action:'list'})).items,[]);
  await load();assert.deepEqual(fs.readFileSync(file),disk);
  assert.deepEqual(await render(),applied);
  assert.deepEqual(c.errors,[]);
  console.log('Audio package confirmation, native EQ +10.00 dB at 1 kHz, unchanged side tone, and bit-identical PCM after uninstall/reopen');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
