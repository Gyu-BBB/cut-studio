// Mac: node qa/test_precision_edit_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const palette=[[205,22,22],[22,205,22],[22,22,205],[205,22,205],[205,205,22],[22,205,205],[205,125,22],[225,225,225]];
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const media=path.join(c.store,'eight-colors.mp4'), W=64,H=36;
  const raw=Buffer.alloc(W*H*3*30*palette.length);
  for(let i=0;i<raw.length;i+=3)raw.set(palette[Math.floor(i/(W*H*3*30))],i);
  execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgb24','-video_size',W+'x'+H,'-framerate','30','-i','-',
    '-c:v','libx264','-crf','12','-pix_fmt','yuv420p',media],{input:raw});
  const post=async(url,body,file)=>{
    const r=await fetch(c.info+url,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',
      ...(file?{'X-Filename':file}:{})},body:file?body:JSON.stringify(body)});
    const doc=await r.json();assert.ok(r.ok,JSON.stringify(doc));return doc;
  };
  const asset=(await post('api/assets',fs.readFileSync(media),'eight-colors.mp4')).asset;
  const clip=(id,start,sourceIn)=>({id,kind:'video',assetId:asset.id,trackId:'v1',start,duration:1,sourceIn});
  const doc={id:'precision-fixture',version:1,name:'Precision QA',width:1280,height:720,fps:30,assets:[asset],
     tracks:[{id:'v1',name:'Footage',type:'visual'}],clips:[clip('left',0,1),clip('middle',1,3),clip('right',2,5)]};
  await post('api/save',doc);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(()=>localStorage.setItem('cutStudioLast','precision-fixture'));
  const reopen=async()=>{
    await p.reload({waitUntil:'networkidle0'});
    await p.waitForFunction(()=>document.querySelector('#project-name').value==='Precision QA'&&document.querySelectorAll('.tl-clip').length===3);
  };
  await reopen();
  assert.equal(await p.$eval('#precision-edit',e=>e.textContent),'롤·슬립·슬라이드');
  const open=async(which,delta)=>{
    await p.click('.tl-clip[data-clip-id=middle]');await p.click('#precision-edit');
    await p.waitForSelector('#precision-edit-dialog[open]');
    await p.select('#precision-edit-mode',which);
    await p.$eval('#precision-edit-offset',(n,v)=>{n.value=String(v);n.dispatchEvent(new Event('input',{bubbles:true}));},delta);
  };
  const run=async(kind,delta,amount)=>{
    await open(kind,delta);
    assert.equal(await p.$$eval('#precision-edit-preview section',x=>x.length),amount);
    assert.equal(await p.$eval('#precision-edit-apply',n=>n.disabled),false);
    await p.click('#precision-edit-apply');
    await p.waitForFunction(()=>!document.querySelector('#precision-edit-dialog').open);
  };
  const save=async()=>{
    await p.click('#project-save');
    await p.waitForFunction(()=>!document.querySelector('#project-save').disabled &&
      (/저장했어요|saved/i).test(document.querySelector('#project-status').textContent));
    const contents=JSON.parse(fs.readFileSync(path.join(c.store,'projects/precision-fixture.cutstudio.json'),'utf8'));
    return contents.clips.map(c=>[c.id,Math.round(c.start*30),Math.round(c.duration*30),Math.round(c.sourceIn*30)]);
  };
  const output=async()=>{
    const before=await p.$eval('#export-link',n=>n.getAttribute('href'));
    await p.click('#project-export');
    await p.waitForFunction(old=>{
      const link=document.querySelector('#export-link');
      return !link.hidden&&link.getAttribute('href')!==old||document.querySelector('#project-status').dataset.state==='error';
    },{timeout:45000},before);
    if(await p.$eval('#export-link',e=>e.hidden))throw Error(await p.$eval('#export-status',e=>e.textContent));
    const loc=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
    const info=JSON.parse(execFileSync(probe,['-v','error','-show_format','-of','json',loc])).format;
    assert.equal(Number(info.duration),3);
    return (t,index)=>{
      const expected=palette[index];
      const val=Array.from(execFileSync(ff,['-v','error','-ss',String(t),'-i',loc,'-frames:v','1','-vf','format=rgb24,crop=1:1:640:360','-f','rawvideo','-']));
      assert.ok(val.length===3&&val.every((a,i)=>Math.abs(a-expected[i])<12),JSON.stringify({t,index,val,expected}));
    };
  };
  const base=[['left',0,30,30],['middle',30,30,90],['right',60,30,150]];
  await open('slip',-100);
  assert.equal(await p.$eval('#precision-edit-status',n=>n.dataset.error),'source');
  assert.equal(await p.$eval('#precision-edit-apply',n=>n.disabled),true);
  await p.click('#precision-edit-close');assert.deepEqual(await save(),base);
  await run('roll-out',12,2);
  assert.deepEqual(await save(),[['left',0,30,30],['middle',30,42,90],['right',72,18,162]]);
  const rolled=await output();rolled(2.15,4);rolled(2.6,5);
  await p.click('#undo');assert.deepEqual(await save(),base);
  await p.select('#ui-language','en');assert.equal(await p.$eval('#precision-edit',e=>e.textContent),'Roll · Slip · Slide');
  await run('slip',30,1);
  assert.deepEqual(await save(),[['left',0,30,30],['middle',30,30,120],['right',60,30,150]]);
  const slipped=await output();slipped(1.25,4);slipped(2.25,5);slipped(.3,1);
  await p.click('#undo');assert.deepEqual(await save(),base);
  await run('slide',15,3);
  const slid=[['left',0,45,30],['middle',45,30,90],['right',75,15,165]];
  assert.deepEqual(await save(),slid);
  await reopen();assert.deepEqual(await save(),slid);
  assert.equal(await p.$eval('#precision-edit',e=>e.textContent),'Roll · Slip · Slide');
  const rendered=await output();rendered(1.25,2);rendered(2.25,3);rendered(2.75,5);
  assert.deepEqual(c.errors,[]);
  console.log('PASS real Mac Chrome: three separate precision modes, absent handles rejection, one undo, save/reopen, Korean/English, and changed decoded timeline sources for Roll, Slip, Slide with 3s output.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
