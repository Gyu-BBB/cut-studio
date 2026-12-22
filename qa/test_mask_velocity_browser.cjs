const {launch}=require('./test_audio_meter_browser.cjs');
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3';
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const centers=[24,30,42,60,80,94,106],W=144,H=96,fps=30,duration=7/6;
  const repo=path.resolve(__dirname,'..');
  const post=async(route,body,name)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  await p.goto(c.info,{waitUntil:'domcontentloaded'});
  for(const name of ['positive','ambiguous','occlusion']){
   const raw=execFileSync(py,['-B','-c','import sys;sys.path.insert(0,"qa");from test_mask_velocity_rescue import fixture;sys.stdout.buffer.write(b"".join(fixture(sys.argv[1])[0]))',name],{cwd:repo});
   const file=path.join(c.store,name+'.mp4');
   execFileSync(ff,['-v','error','-f','rawvideo','-pix_fmt','gray','-s','144x96','-r','6','-i','pipe:0','-vf','fps=30,format=yuv420p','-c:v','libx264','-threads','1','-crf','8',file],{input:raw});
   const {asset}=await post('api/assets',fs.readFileSync(file),name+'.mp4');
   const clip={id:'clip',kind:'video',trackId:'v',assetId:asset.id,start:name==='positive'?0:2/30,duration,sourceIn:0,maskShape:'rectangle',
    maskWidth:26/W,maskHeight:22/H,maskX:24/(W-1),maskY:48/(H-1)};
   await post('api/save',{id:name,name,version:1,width:1280,height:720,fps,
     tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],clips:[clip]});
   const project=path.join(c.store,'projects',name+'.cutstudio.json');
   const before=JSON.parse(fs.readFileSync(project)).clips[0];
   const open=async()=>{
     await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),name);await p.reload({waitUntil:'domcontentloaded'});
     await p.waitForFunction(id=>document.querySelector('#project-name')?.value===id&&document.querySelector('.tl-clip'),{},name);
     await p.focus('.tl-clip');await p.keyboard.press('Enter');
   };
   await open();
   const reply=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/mask-track');
   await p.click('[data-mask-translation=track]');
   const response=await reply,body=await response.json();
   assert.equal(response.status(),name==='positive'?200:400,JSON.stringify(body));
   if(name==='positive'){
    assert.equal(body.keys.length,centers.length);
    assert.deepEqual(body.keys.map(k=>Math.round(k.x*(W-1))),centers);
    await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('마스크 추적을 적용'));
   }else{
    assert.equal(body.keys,undefined);
    await p.waitForFunction(message=>document.querySelector('#project-status').textContent.includes(message),{},body.error);
    assert.equal(body.trackingFailure.sampleRate,6);
    assert.equal(body.trackingFailure.sample,3);
    assert.ok(['ambiguous','weakMatch'].includes(body.trackingFailure.reason));
    const start=await p.$eval('#playhead-time',n=>n.textContent);
    await p.click('#mask-seek-failed');
    await p.waitForFunction(before=>document.querySelector('#playhead-time').textContent!==before,{},start);
    assert.equal(await p.$eval('#playhead-time',n=>n.textContent),'00:00:17');
   }
   const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');await save;
   const after=JSON.parse(fs.readFileSync(project)).clips[0];
   if(name!=='positive'){
     assert.deepEqual(after,before);
     await open();
     assert.equal(await p.$('#mask-seek-failed'),null); // not project data
   }
   else{
    assert.deepEqual(after.maskKeys.map(k=>Math.round(k.x*(W-1))),centers);
    await open();await p.waitForFunction(()=>document.querySelector('#project-name')?.value==='positive');
    await p.click('#export-format-open');await p.click('input[value="prores4444Alpha"]');await p.click('#export-format-form button[type=submit]');
    await p.click('#project-export');await p.waitForFunction(()=>!document.querySelector('#export-link').hidden,{timeout:30000});
    const movie=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
    const rgba=execFileSync(ff,['-v','error','-ss',String(20/30),'-i',movie,'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],{maxBuffer:1280*720*5});
    assert.equal(rgba.length,1280*720*4);
    const alpha=x=>rgba[(360*1280+Math.round(x/(W-1)*1280))*4+3];
    assert.ok(alpha(80)>=250);assert.ok(alpha(42)<4);
   }
  }
  assert.deepEqual(c.errors,[]);
  console.log('Mask tracking Mac: exact seven accelerating centers; ambiguous twins and disappearance rejected without project mutation.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
