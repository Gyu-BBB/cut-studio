const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
(async()=>{
 const c=await launch(),p=c.page,headers={'X-Cut-Studio':'local','Content-Type':'application/json'};
 try{
  const files=['red','blue'].map((color,i)=>{
    const dst=path.join(c.store,color+'.mp4');
    execFileSync(ff,['-v','error','-f','lavfi','-i','color=c='+color+':s=96x64:r=30','-f','lavfi','-i','sine=frequency='+[350,550][i]+':sample_rate=48000','-t','1.5','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',dst]);return dst;
  });
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.click('#project-new');await p.$eval('#new-project-form [name=name]',e=>e.value='Editable multicam fixture');
  await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(...files);
  await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===2);
  const ids=await p.$$eval('.asset-card',cards=>Object.fromEntries(cards.map(x=>[x.querySelector('.asset-name').textContent,x.dataset.assetId])));
  const set=(sel,value,event='change')=>p.$eval(sel,(e,v,t)=>{e.value=v;e.dispatchEvent(new Event(t,{bubbles:true}));},value,event);
  await p.click('#multicam-launch');
  await p.select('#multicam-source-0',ids['red.mp4']);await p.select('#multicam-source-1',ids['blue.mp4']);
  await set('#multicam-offset-0','.1');await set('#multicam-offset-1','.3');
  await set('#multicam-start','0');await set('#multicam-end','1');
  await set('#multicam-scrub','15','input');await p.click('#multicam-cut-1');await p.click('#multicam-apply');
  await p.waitForFunction(()=>!document.querySelector('#multicam-dialog')&&document.querySelectorAll('.tl-clip').length===2);
  const save=async()=>{
    const response=p.waitForResponse(r=>r.url().endsWith('/api/save')&&r.request().method()==='POST');
    await p.click('#project-save');assert.ok((await response).ok());
    await p.waitForFunction(()=>!document.querySelector('#project-save').disabled);
    return fs.readdirSync(path.join(c.store,'projects')).map(f=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',f)))).find(q=>q.name==='Editable multicam fixture');
  };
  const first=await save(),[left,right]=first.clips;
  assert.deepEqual(left.multicamGroup,right.multicamGroup);
  assert.deepEqual(left.multicamGroup.angles,[{assetId:ids['red.mp4'],offsetFrame:3},{assetId:ids['blue.mp4'],offsetFrame:9}]);
  assert.deepEqual([left.start,left.duration,left.sourceIn,right.start,right.duration,right.sourceIn],[0,.5,.1,.5,.5,.8]);
  await p.reload({waitUntil:'networkidle0'});
  const leftSel='.tl-clip[data-clip-id="'+left.id+'"]',rightSel='.tl-clip[data-clip-id="'+right.id+'"]';
  await p.waitForSelector(leftSel);await p.click(leftSel);
  assert.equal(await p.$eval('#multicam-angle-choice',e=>e.value),ids['red.mp4']);
  await p.select('#multicam-angle-choice',ids['blue.mp4']);
  await p.waitForFunction(()=>{
    const [r,g,b]=document.querySelector('#viewer-canvas').getContext('2d').getImageData(640,360,1,1).data;return b>205&&r<30;
  });
  await p.click(rightSel);
  assert.equal(await p.$eval('#multicam-angle-choice',e=>e.value),ids['blue.mp4']);
  await p.select('#multicam-angle-choice',ids['red.mp4']);
  const changed=await save(),[newLeft,newRight]=changed.clips;
  assert.deepEqual([newLeft.id,newLeft.assetId,newLeft.start,newLeft.duration,newLeft.sourceIn],[left.id,ids['blue.mp4'],0,.5,.3]);
  assert.deepEqual([newRight.id,newRight.assetId,newRight.start,newRight.duration,newRight.sourceIn],[right.id,ids['red.mp4'],.5,.5,.6]);
  assert.deepEqual(newRight.multicamGroup,right.multicamGroup);
  await p.click('#project-export');await p.waitForSelector('#export-link:not([hidden])',{timeout:30000});
  const file=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  const decode=t=>[...execFileSync(ff,['-v','error','-ss',String(t),'-i',file,'-frames:v','1','-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','-']).subarray(0,3)];
  const colors=[decode(.25),decode(.75)];assert.ok(colors[0][2]>220&&colors[0][0]<20&&colors[1][0]>220&&colors[1][2]<20,JSON.stringify(colors));
  const pcm=execFileSync(ff,['-v','error','-i',file,'-vn','-ac','1','-ar','48000','-f','f32le','-']);
  function tone(hz, a, b){
    let re=0,im=0;
    for(let i=Math.round(a*48000);i<Math.round(b*48000);i++){const v=pcm.readFloatLE(i*4),phase=i*2*Math.PI*hz/48000;re+=Math.cos(phase)*v;im+=Math.sin(phase)*v;}
    return 2*Math.hypot(re,im)/(48000*(b-a));
  }
  assert.ok(tone(550,.15,.3)>.045&&tone(350,.15,.3)<.003&&tone(350,.65,.8)>.045&&tone(550,.65,.8)<.003);
  const pack=await fetch(c.info+'api/package/export',{method:'POST',headers,body:JSON.stringify(changed)});assert.ok(pack.ok,await pack.clone().text());
  const imp=await fetch(c.info+'api/package/import',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/zip'},body:await pack.arrayBuffer()});
  assert.ok(imp.ok,await imp.clone().text());const [reLeft,reRight]=(await imp.json()).project.clips;
  assert.deepEqual(reLeft.multicamGroup,reRight.multicamGroup);
  assert.equal(reLeft.multicamGroup.angles[1].assetId,reLeft.assetId);
  assert.notEqual(reLeft.assetId,newLeft.assetId);
  const rangeCheck={...changed,id:'angle-range-check',name:'Angle range check',
    clips:[{...newRight,sourceIn:.8,duration:.6}]};
  const validated=await fetch(c.info+'api/save',{method:'POST',headers,body:JSON.stringify(rangeCheck)});assert.ok(validated.ok,await validated.clone().text());
  await p.click('#project-open');await p.waitForSelector('#project-list button');
  await p.$$eval('#project-list button',rows=>rows.find(x=>x.textContent.includes('Angle range check')).click());
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='Angle range check');
  await p.click(rightSel);
  assert.equal(await p.$eval('#multicam-angle-choice',e=>e.selectedOptions[0].textContent),'1. red.mp4');
  assert.ok(await p.$eval('#multicam-angle-choice',e=>[...e.options].find(o=>o.textContent.includes('blue.mp4')).disabled));
  assert.deepEqual(c.errors,[]);console.log('MC-06 Mac Chrome: reopened cut angle swap at saved offsets, unchanged interval, decoded video/audio, native portable package.',colors);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
