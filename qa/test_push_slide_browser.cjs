const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),cp=require('node:child_process'),fs=require('node:fs'),path=require('node:path');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const samples=[[320,360],[960,360],[640,144]];
function check(p,k){
 const [r,g,b]=p, near=x=>x>215, low=x=>x<90;
 return {yellow:near(r)&&near(g)&&low(b),green:low(r)&&near(g)&&low(b),
   magenta:near(r)&&low(g)&&near(b),white:near(r)&&near(g)&&near(b),blue:low(r)&&low(g)&&near(b),
   red:near(r)&&low(g)&&low(b)}[k];
}
function colors(values,...targets){targets.forEach((color,i)=>assert.ok(check(values[i],color),JSON.stringify({values,targets,i}))); }
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const fixture=(name,filter)=>{
   const f=path.join(c.store,name+'.png');
   cp.execFileSync(ff,['-v','error','-f','lavfi','-i',filter,'-frames:v','1','-threads','1',f]);
   return f;
  };
  const assets=[fixture('old','color=red:s=160x90,drawbox=x=30:y=36:w=20:h=18:color=lime:t=fill,drawbox=x=110:y=36:w=20:h=18:color=white:t=fill'),
    fixture('new','color=blue:s=160x90,drawbox=x=110:y=36:w=20:h=18:color=yellow:t=fill,drawbox=x=30:y=36:w=20:h=18:color=cyan:t=fill'),
    fixture('marker','color=magenta:s=160x90')];
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(...assets);
  await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===3);
  const aid=async name=>p.$$eval('.asset-card',(a,name)=>a.find(e=>e.querySelector('.asset-name').textContent===name+'.png')?.dataset.assetId,name);
  const chooseTrack=async id=>p.$eval('.tl-track[data-track-id="'+id+'"] .tl-track-name',e=>e.click());
  const add=async name=>p.click('.asset-card[data-asset-id="'+await aid(name)+'"] .asset-add');
  const seek=async t=>{
    const pos=await p.$eval('.tl-ruler .tl-line',(e,t)=>{const r=e.getBoundingClientRect();return [r.left+t*Number(document.querySelector('#timeline-zoom').value),r.top+r.height/2];},t);
    await p.mouse.click(...pos);
  };
  const set=async(key,value)=>p.$eval('[data-clip-field="'+key+'"]',(e,v)=>{e.value=String(v);e.dispatchEvent(new Event('change',{bubbles:true}));},value);
  await chooseTrack('v2');await add('old');
  await seek(3);await chooseTrack('v2');await add('new');
  const id=await p.$$eval('.tl-clip',a=>a.find(x=>x.textContent.includes('new.png')).dataset.clipId);
  const selectIncoming=async()=>{await p.focus('.tl-clip[data-clip-id="'+id+'"]');await p.keyboard.press('Enter');};
  await p.$eval('#add-track',e=>e.click());
  const upper=await p.$$eval('.tl-track[data-track-type=visual]',a=>a.map(x=>x.dataset.trackId).find(id=>!['v1','v2'].includes(id)));
  assert.ok(upper);
  await seek(0);await chooseTrack(upper);await add('marker');
  await set('scale',10);await set('y',20);
  await selectIncoming();
  const pick=async k=>{await p.select('#cut-transition-kind',k);await p.$eval('#cut-transition-apply',b=>b.click());};
  const preview=async t=>{
    await seek(t);await new Promise(r=>setTimeout(r,180));
    return p.$eval('#viewer-canvas',(e,points)=>points.map(([x,y])=>[...e.getContext('2d').getImageData(x,y,1,1).data].slice(0,3)),samples);
  };
  const regionFrame=(f,t)=>cp.execFileSync(ff,['-v','error','-ss',String(t),'-i',f,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-'],{maxBuffer:4e6});
  const verify=(file,t)=>{const d=regionFrame(file,t);return samples.map(([x,y])=>[...d.subarray((y*1280+x)*3,(y*1280+x)*3+3)]);};
  const exportFile=async(expectError=null)=>{
    const old=await p.$eval('#export-link',e=>e.getAttribute('href'));
    await p.click('#project-export');
    await p.waitForFunction(old=>{
      const h=document.querySelector('#export-link'),e=document.querySelector('#project-status');
      return !h.hidden&&h.getAttribute('href')!==old||e.dataset.state==='error';
    },{timeout:30000},old);
    if(expectError){assert.match(await p.$eval('#project-status',e=>e.textContent),expectError);assert.ok(await p.$eval('#export-link',e=>e.hidden));return;}
    if(await p.$eval('#export-link',e=>e.hidden))throw Error(await p.$eval('#project-status',e=>e.textContent));
    return path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  };
  await pick('pushLeft');
  const push=await preview(3.5);colors(push,'yellow','green','magenta');
  const pushFile=await exportFile(), pushOut=verify(pushFile,3.5);colors(pushOut,'yellow','green','magenta');
  colors(verify(pushFile,2.8),'green','white','magenta');
  assert.ok(check(verify(pushFile,4.3)[2],'blue'));
  await selectIncoming();await pick('slideLeft');
  const slide=await preview(3.5);colors(slide,'yellow','white','magenta');
  const slideFile=await exportFile(),slideOut=verify(slideFile,3.5);colors(slideOut,'yellow','white','magenta');
  await selectIncoming();await pick('pushLeft');
  const pid=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
  await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  const project=JSON.parse(fs.readFileSync(path.join(c.store,'projects',pid+'.cutstudio.json')));
  assert.equal(project.clips.find(x=>x.id===id).transition.kind,'pushLeft');
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id="'+id+'"]');await selectIncoming();
  assert.equal(await p.$eval('#cut-transition-kind',e=>e.value),'pushLeft');
  const setFormat=async name=>{
    await p.click('#export-format-open');await p.click('[name=format][value="'+name+'"]');
    await p.click('#export-format-form [type=submit]');
  };
  await setFormat('prores4444Alpha');await exportFile(/투명 MOV는 푸시/);
  await setFormat('mp4');
  await seek(0);await chooseTrack('v1');await add('marker');
  await set('scale',10);await set('x',6);await set('y',10);
  // Lower magenta sits in otherwise uncovered area. When enabled, push is blocked and cannot move it.
  await selectIncoming();await set('scale',80);
  const old=await p.$$eval('.tl-clip',a=>a.find(x=>x.textContent.includes('old.png')).dataset.clipId);
  await p.focus('.tl-clip[data-clip-id="'+old+'"]');await p.keyboard.press('Enter');await set('scale',80);
  await selectIncoming();
  assert.ok(await p.$eval('#cut-transition-kind [value="pushLeft"]',e=>e.disabled));
  assert.ok(await p.$eval('#cut-transition-kind [value="wipeLeft"]',e=>!e.disabled));
  assert.match(await p.$eval('#cut-transitions .ceiHint',e=>e.textContent),/아래 영상 트랙/);
  await seek(3.5);await new Promise(r=>setTimeout(r,180));
  assert.ok(check(await p.$eval('#viewer-canvas',e=>[...e.getContext('2d').getImageData(77,72,1,1).data].slice(0,3)),'magenta'));
  await exportFile(/아래 영상 트랙이 겹쳐/);
  assert.deepEqual(c.errors,[]);
  console.log('PASS push/slide paths, unchanged upper and lower, persisted, refused alpha/lower exports:',{push,pushOut,slide,slideOut});
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
