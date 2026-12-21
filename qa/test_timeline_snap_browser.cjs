// Mac: node qa/test_timeline_snap_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const wait=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const post=async(url,body,filename)=>{
    const r=await fetch(c.info+url,{method:'POST',headers:{'X-Cut-Studio':'local',
       'Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},
       body:filename?body:JSON.stringify(body)});
    const d=await r.json();assert.ok(r.ok,JSON.stringify(d));return d;
  };
  const sample=execFileSync(ff,['-v','error','-f','lavfi','-i','color=purple:s=64x36:r=1','-frames:v','1','-f','image2pipe','-c:v','png','-']);
  const image=(await post('api/assets',sample,'snap-fixture.png')).asset;
  const videoFile=path.join(c.store,'linked.mp4');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=navy:s=128x72:r=30:d=4',
    '-f','lavfi','-i','sine=frequency=440:sample_rate=48000:duration=4','-shortest',
    '-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',videoFile]);
  const video=(await post('api/assets',fs.readFileSync(videoFile),'linked.mp4')).asset;
  const tracks=[{id:'a1',name:'Audio',type:'audio'},{id:'v1',name:'Media',type:'visual'},{id:'v2',name:'Anchors',type:'visual'}];
  const shape={version:1,width:1280,height:720,fps:30,tracks,assets:[image,video]};
  const text=(id,trackId,start,duration)=>({id,trackId,start,duration,kind:'text',text:id});
  const fixture={...shape,name:'Snap verification',id:'snap-fixture',
    clips:[text('cursor','v1',2,1),text('anchor','v2',5,1),text('following','v1',7,1)]};
  const linked={...shape,name:'Linked verification',id:'snap-linked',
    clips:[text('anchor','v2',5,1),
      {id:'video',trackId:'v1',start:2,duration:1,sourceIn:0,assetId:video.id,kind:'video',audioDetached:true,avPeerId:'audio'},
      {id:'audio',trackId:'a1',start:2,duration:1,sourceIn:0,assetId:video.id,kind:'audio',audioFromVideo:true,avOriginId:'video',avPeerId:'video'}
    ]};
  await post('api/save',fixture);await post('api/save',linked);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const open=async project=>{
    await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),project.id);
    await p.reload({waitUntil:'networkidle0'});
    await p.waitForFunction(title=>document.querySelector('#project-name').value===title,{},project.name);
  };
  await open(fixture);
  const pressed=()=>p.$eval('#timeline-snap',b=>b.getAttribute('aria-pressed'));
  const label=()=>p.$eval('#timeline-snap',b=>b.getAttribute('aria-label'));
  const state=()=>p.$eval('#timeline-snap-state',e=>e.textContent);
  const sel=id=>'.tl-clip[data-clip-id="'+id+'"]';
  const zoom=await p.$eval('#timeline-zoom',n=>Number(n.value));
  const position=async id=>p.$eval(sel(id),(n,z)=>[parseFloat(n.style.left)/z,parseFloat(n.style.width)/z],zoom);
  const approx=(actual,expected)=>assert.ok(Math.abs(actual-expected)<.0002,JSON.stringify({actual,expected}));
  const frames=async id=>(await position(id)).map(v=>{
    const f=Math.round(v*30);approx(v,f/30);return f;
  });
  const assertFrame=async(id,a,b)=>assert.deepEqual(await frames(id),[a,b]);
  const drag=async(id,which,dFrames,shift=false)=>{
    const s=sel(id)+(which==='trim'?' .tl-edge.end':'');
    const b=await p.$eval(s,e=>{const r=e.getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2];});
    if(shift)await p.keyboard.down('Shift');
    await p.mouse.move(...b);await p.mouse.down();
    await p.mouse.move(b[0]+dFrames*zoom/30,b[1],{steps:8});
    await p.mouse.up();
    if(shift)await p.keyboard.up('Shift');
    await wait(175);
  };
  const undo=()=>p.click('#undo');
  const flip=()=>p.click('#timeline-snap');
  assert.equal(await pressed(),'true');assert.equal(await label(),'경계 스냅');assert.equal(await state(),'켜짐');
  await assertFrame('cursor',60,30);
  await drag('cursor','move',89);await assertFrame('cursor',150,30);await undo();
  await flip();
  assert.equal(await pressed(),'false');assert.equal(await state(),'꺼짐');
  assert.equal(await p.$eval('#undo',e=>e.disabled),true,'toggle should not add an edit history entry');
  await drag('cursor','move',89);await assertFrame('cursor',149,30);await undo();
  await flip();
  await drag('cursor','move',89,true);await assertFrame('cursor',149,30);await undo();
  await drag('cursor','trim',59);await assertFrame('cursor',60,90);await undo();
  await flip();
  await drag('cursor','trim',59);await assertFrame('cursor',60,89);await undo();
  // Ripple trims use the same snap gate, then move eligible downstream clips by the actual frame delta.
  await p.click('#ripple-trim');
  await drag('cursor','trim',59);await assertFrame('cursor',60,89);await assertFrame('following',269,30);await undo();
  await flip();await drag('cursor','trim',59);await assertFrame('cursor',60,90);await assertFrame('following',270,30);await undo();
  await p.click('#ripple-trim');
  // Media drop uses an HTML5 DragEvent with the real imported asset ID.
  const drop=(frame)=>p.$eval('.tl-track[data-track-id=v1] .tl-line',(track,{frame,zoom,id})=>{
    const r=track.getBoundingClientRect(), d=new DataTransfer();d.setData('application/x-cut-asset',id);
    track.dispatchEvent(new DragEvent('drop',{bubbles:true,cancelable:true,dataTransfer:d,clientX:r.left+frame*zoom/30,clientY:r.top+r.height/2}));
  },{frame,zoom,id:image.id});
  const imageId=()=>p.$eval('.tl-clip.kind-image',e=>e.dataset.clipId);
  await drop(149);await assertFrame(await imageId(),150,120);await undo();
  await flip();
  await drop(149);await assertFrame(await imageId(),149,120);await undo();
  await p.select('#ui-language','en');
  assert.equal(await label(),'Boundary snapping');assert.equal(await state(),'Off');
  assert.match(await p.$eval('#timeline-snap',e=>e.title),/nearest frame/);
  await open(linked);
  assert.equal(await pressed(),'false');assert.equal(await state(),'Off');
  await drag('video','move',89);
  await assertFrame('video',149,30);await assertFrame('audio',149,30);await undo();
  // Native button Enter toggles, and paired self-boundaries do not become magnetic targets.
  await p.focus('#timeline-snap');await p.keyboard.press('Enter');
  assert.equal(await pressed(),'true');
  await drag('video','move',89);
  await assertFrame('video',150,30);await assertFrame('audio',150,30);
  await p.click('#project-save');
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('saved'),{timeout:8000});
  const checked=JSON.parse(fs.readFileSync(path.join(c.store,'projects/snap-linked.cutstudio.json'),'utf8'));
  for(const clip of checked.clips)assert.equal(clip.start*30,150);
  assert.ok(!Object.hasOwn(checked,'snapEnabled')&&!Object.hasOwn(checked,'timelineSnap'));
  assert.deepEqual(c.errors,[]);
  console.log('PASS Mac Chrome boundary snap: on/off adjacent integer frames, mouse move/trim, Shift, ripple, HTML5 drop, linked A/V, undo, English/Korean and saved vs browser-only state.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
