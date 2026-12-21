// Mac: node qa/test_cross_track_drag_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const pause=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 const c=await launch(),p=c.page;
 try{
  await p.setViewport({width:1500,height:1230});
  const post=async(route,body,filename)=>{
    const res=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',
       ...(filename?{'X-Filename':filename}:{})},body:filename?body:JSON.stringify(body)});
    const data=await res.json();assert.ok(res.ok,JSON.stringify(data));return data;
  };
  const src=path.join(c.store,'blue.mp4'),wav=path.join(c.store,'tone.wav');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=blue:s=64x36:r=30:d=4','-f','lavfi','-i','sine=frequency=720:sample_rate=48000:duration=4','-shortest','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',src]);
  execFileSync(ff,['-v','error','-f','lavfi','-i','sine=frequency=440:sample_rate=48000:duration=3',wav]);
  const green=execFileSync(ff,['-v','error','-f','lavfi','-i','color=lime:s=64x36:r=1','-frames:v','1','-c:v','png','-f','image2pipe','-']);
  const [blue,back,tone]=await Promise.all([post('api/assets',fs.readFileSync(src),'blue.mp4'),post('api/assets',green,'green.png'),post('api/assets',fs.readFileSync(wav),'tone.wav')]).then(rows=>rows.map(x=>x.asset));
  const tracks=[{id:'a1',name:'First sound',type:'audio'},
    {id:'a2',name:'Second sound',type:'audio'},
    {id:'low',name:'Lower picture',type:'visual'},{id:'mid',name:'Background',type:'visual'},
    {id:'upper',name:'Upper picture',type:'visual'},
    {id:'blocked',name:'Locked picture',type:'visual',locked:true},{id:'cc',name:'Captions',type:'visual',role:'caption'}];
  const clip=(id,kind,assetId,trackId,start,duration,sourceIn=0)=>({id,kind,assetId,trackId,start,duration,sourceIn});
  const linked={...clip('linked-pic','video',blue.id,'low',3,1,1),audioDetached:true,avPeerId:'linked-aud'};
  const mate={...clip('linked-aud','audio',blue.id,'a1',3,1,1),audioFromVideo:true,avOriginId:'linked-pic',avPeerId:'linked-pic'};
  const doc={version:1,id:'cross-track-fixture',name:'Cross-track QA',width:1280,height:720,fps:30,tracks,assets:[blue,back,tone],clips:[
    clip('picture','video',blue.id,'low',1,1,.5),clip('background','image',back.id,'mid',1,1),
    clip('sound','audio',tone.id,'a1',0,.5,.5),linked,mate]};
  await post('api/save',doc);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(()=>{localStorage.setItem('cutStudioLast','cross-track-fixture');localStorage.setItem('cutStudioTimelineSnap','0');});
  async function reopen(){
    await p.reload({waitUntil:'networkidle0'});
    await p.waitForFunction(()=>document.querySelector('#project-name').value==='Cross-track QA'&&document.querySelectorAll('.tl-clip').length===5);
  }
  await reopen();
  const sel=id=>'.tl-clip[data-clip-id='+id+']';
  const row=id=>'.tl-track[data-track-id='+id+']>.tl-line';
  const zoom=await p.$eval('#timeline-zoom',n=>Number(n.value));
  const geometry=id=>p.$eval(sel(id),(n,z)=>[n.closest('.tl-track').dataset.trackId,Math.round(parseFloat(n.style.left)*30/z),Math.round(parseFloat(n.style.width)*30/z)],zoom);
  async function drag(id,steps,onHover){
    const origin=await p.$eval(sel(id),e=>{const r=e.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2];});
    const points=[];
    for(const [track,frames] of steps){
      const y=await p.$eval(row(track),e=>{const r=e.getBoundingClientRect(), viewport=e.closest('#timeline-scroll').getBoundingClientRect();
        if(!(viewport.top<r.top+r.height/2&&r.top+r.height/2<viewport.bottom))
          throw Error('Lane out of viewport: '+JSON.stringify([trackID(e),r.top,r.bottom,viewport.top,viewport.bottom]));
        function trackID(e){return e.closest('.tl-track').dataset.trackId;}
        return r.y+r.height/2;
      });
      points.push([origin[0]+frames*zoom/30,y]);
    }
    await p.mouse.move(...origin);await p.mouse.down();
    for(let i=0;i<points.length;i++){
      await p.mouse.move(...points[i],{steps:6});
      if(onHover)await onHover(i);
    }
    await p.mouse.up();await pause(175);
  }
  const status=()=>p.$eval('#project-status',e=>e.textContent);
  const undo=()=>p.click('#undo');
  assert.deepEqual(await geometry('picture'),['low',30,30]);
  await drag('picture',[['low',12]]);assert.deepEqual(await geometry('picture'),['low',42,30]);await undo();
  assert.deepEqual(await geometry('picture'),['low',30,30]);
  await drag('picture',[['upper',12],['a1',18]],async i=>{
    if(i===0){
      assert.deepEqual(await geometry('picture'),['upper',42,30],'pointer preview follows compatible lane');
      assert.equal(await p.$eval(row('upper'),n=>n.classList.contains('is-drop')),true,'compatible target highlighted');
    }
  });
  assert.deepEqual(await geometry('picture'),['low',30,30]);assert.match(await status(),/맞는 트랙/);
  assert.equal(await p.$eval('#undo',n=>n.disabled),true,'invalid drop adds no history');
  await drag('picture',[['blocked',18]]);assert.deepEqual(await geometry('picture'),['low',30,30]);assert.match(await status(),/잠겨/);
  await drag('picture',[['cc',15]]);assert.deepEqual(await geometry('picture'),['low',30,30]);assert.match(await status(),/자막/);
  await drag('linked-pic',[['upper',15]]);assert.deepEqual(await geometry('linked-pic'),['low',90,30]);assert.deepEqual(await geometry('linked-aud'),['a1',90,30]);assert.match(await status(),/원래 트랙/);
  await drag('linked-pic',[['low',12]]);assert.deepEqual(await geometry('linked-pic'),['low',102,30]);assert.deepEqual(await geometry('linked-aud'),['a1',102,30]);
  await drag('picture',[['upper',0]]);assert.deepEqual(await geometry('picture'),['upper',30,30]);
  await drag('sound',[['a2',12]]);assert.deepEqual(await geometry('sound'),['a2',12,15]);
  await p.click('#project-save');
  await p.waitForFunction(()=>/저장했어요/.test(document.querySelector('#project-status').textContent));
  const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects/cross-track-fixture.cutstudio.json'),'utf8'));
  assert.deepEqual(saved.clips.map(x=>[x.id,x.trackId,x.start,x.duration,x.sourceIn]),[
    ['picture','upper',1,1,.5],['background','mid',1,1,0],['sound','a2',.4,.5,.5],['linked-pic','low',3.4,1,1],['linked-aud','a1',3.4,1,1]]);
  await reopen();
  assert.deepEqual(await geometry('picture'),['upper',30,30]);assert.deepEqual(await geometry('sound'),['a2',12,15]);
  await p.click('#project-export');
  await p.waitForFunction(()=>!document.querySelector('#export-link').hidden||document.querySelector('#project-status').dataset.state==='error',{timeout:30000});
  const out=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
  const pixel=t=>Array.from(execFileSync(ff,['-v','error','-ss',String(t),'-i',out,'-frames:v','1','-vf','format=rgb24,crop=1:1:640:360','-f','rawvideo','-']));
  for(const t of [1.5,3.7]){const [r,g,b]=pixel(t);assert.ok(b>220&&r<20&&g<20,JSON.stringify({t,r,g,b}));}
  const toneAt=(t,hz)=>{
    const pcm=execFileSync(ff,['-v','error','-ss',String(t),'-i',out,'-t','0.10','-vn','-ac','1','-ar','48000','-f','s16le','-']);
    let crossings=0, power=0;
    for(let i=0;i<pcm.length;i+=2){const x=pcm.readInt16LE(i);power+=x*x;if(i&&pcm.readInt16LE(i-2)<0&&x>=0)crossings++;}
    const actual=crossings*48000/(pcm.length/2),rms=Math.sqrt(power/(pcm.length/2));
    if(hz)assert.ok(rms>1000&&Math.abs(hz-actual)<40,JSON.stringify({t,hz,actual,rms}));else assert.ok(rms<50,JSON.stringify({t,rms}));
  };
  toneAt(.1,0);toneAt(.55,440);toneAt(3.1,0);toneAt(3.7,720);
  // A visual transition keeps its partner on the same track. Moving either
  // participant across tracks without removing it would silently disable it.
  const trans={...doc,name:'Transition drag QA',id:'cross-track-transition',clips:[
    clip('old','video',blue.id,'low',0,1.5),
    {...clip('next','video',blue.id,'low',1,1.5),transition:{kind:'wipeLeft',fromId:'old',duration:.5}},
    clip('background','image',back.id,'mid',1,1),clip('sound','audio',tone.id,'a1',0,.5),linked]};
  delete trans.clips.at(-1).avPeerId;
  const transSaved=await post('api/save',trans);
  assert.ok(transSaved.project.clips.find(x=>x.id==='next').transition);
  await p.evaluate(()=>localStorage.setItem('cutStudioLast','cross-track-transition'));
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='Transition drag QA');
  await drag('old',[['upper',0]]);
  assert.deepEqual(await geometry('old'),['low',0,45]);assert.match(await status(),/크로스페이드/);
  await p.select('#ui-language','en');
  await drag('next',[['upper',0]]);
  assert.deepEqual(await geometry('next'),['low',30,45]);assert.match(await status(),/transition or crossfade/);
  assert.deepEqual(c.errors,[]);
  console.log('PASS real Mac Chrome: actual mouse and drag preview, same/cross track, invalid intermediate/last drop, locks and caption role, linked A/V retained in original tracks, save/reopen and decoded picture/audio after move.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
