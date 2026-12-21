// Mac: node qa/test_clip_retime_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const palette=[[196,22,22],[22,196,22],[22,22,196],[196,22,196],[196,196,22]];
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const src=path.join(c.store,'retime-qa.mp4'),audio=path.join(c.store,'tone.pcm'),W=64,H=36;
  const raw=Buffer.alloc(W*H*3*30*palette.length), sound=Buffer.alloc(48000*palette.length*2);
  for(let i=0;i<raw.length;i+=3)raw.set(palette[Math.floor(i/(W*H*3*30))],i);
  for(let i=0;i<sound.length/2;i++)sound.writeInt16LE(Math.round(9500*Math.sin(i/48000*2*Math.PI*[440,720,900,1100,1500][Math.floor(i/48000)])),i*2);
  fs.writeFileSync(audio,sound);
  execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgb24','-video_size',W+'x'+H,'-framerate','30','-i','-',
    '-f','s16le','-ar','48000','-ac','1','-i',audio,'-c:v','libx264','-crf','12','-pix_fmt','yuv420p','-c:a','aac',src],{input:raw});
  const post=async(url,body,file)=>{
    const r=await fetch(c.info+url,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',
      ...(file?{'X-Filename':file}:{})},body:file?body:JSON.stringify(body)});
    return {body:await r.json(),ok:r.ok,status:r.status};
  };
  const asset=(await post('api/assets',fs.readFileSync(src),'retime-qa.mp4')).body.asset;
  const clip=(id,trackId,start,sourceIn,duration)=>({id,kind:'video',assetId:asset.id,trackId,start,duration,sourceIn});
  const doc={id:'retime-fixture',version:1,name:'Retime QA',width:1280,height:720,fps:30,assets:[asset],
    tracks:[{id:'v1',name:'Footage',type:'visual'},{id:'v2',name:'Locked',type:'visual',locked:true}],
    clips:[clip('clip','v1',.5,.5,1.5),clip('near-end','v1',2,4.5,.5),clip('locked','v2',2.5,0,.5)]};
  assert.ok((await post('api/save',doc)).ok);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(()=>localStorage.setItem('cutStudioLast','retime-fixture'));
  const reopen=async()=>{
    await p.reload({waitUntil:'networkidle0'});
    await p.waitForFunction(()=>document.querySelector('#project-name').value==='Retime QA'&&document.querySelectorAll('.tl-clip').length===3);
  };
  await reopen();
  const select=async(id)=>{await p.click('.tl-clip[data-clip-id='+id+']');};
  const start=async(id)=>{await select(id);await p.focus('.tl-clip[data-clip-id='+id+']');await p.keyboard.press('Enter');};
  const advance=async(n)=>{for(let i=0;i<n;i++)await p.keyboard.press('ArrowRight');};
  const mode=async(which)=>{
    await p.click('#clip-retime');try{await p.waitForSelector('#clip-retime-dialog[open]',{timeout:3500});}catch(e){throw Error(JSON.stringify({errors:c.errors,state:await p.$eval('#clip-retime',el=>{const r=el.getBoundingClientRect();return {same:document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)?.outerHTML.slice(0,170),dialogs:[...document.querySelectorAll('dialog[open]')].map(d=>d.id),r:r.toJSON()};})}),{cause:e});}await p.select('#clip-retime-mode',which);
    return p.$eval('#clip-retime-status',n=>n.dataset.error);
  };
  const apply=async()=>{
    assert.equal(await p.$eval('#clip-retime-apply',n=>n.disabled),false);
    await p.click('#clip-retime-apply');
    await p.waitForFunction(()=>!document.querySelector('#clip-retime-dialog').open);
  };
  const save=async()=>{
    await p.click('#project-save');
    await p.waitForFunction(()=>!document.querySelector('#project-save').disabled&&(/저장했어요|saved/i).test(document.querySelector('#project-status').textContent));
    return JSON.parse(fs.readFileSync(path.join(c.store,'projects/retime-fixture.cutstudio.json'),'utf8')).clips.find(x=>x.id==='clip');
  };
  const render=async()=>{
    const before=await p.$eval('#export-link',n=>n.getAttribute('href'));
    await p.click('#project-export');
    await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old||document.querySelector('#project-status').dataset.state==='error';},{timeout:45000},before);
    if(await p.$eval('#export-link',n=>n.hidden))throw Error(await p.$eval('#export-status',n=>n.textContent));
    const loc=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
    assert.equal(Number(JSON.parse(execFileSync(probe,['-v','error','-show_format','-of','json',loc])).format.duration),3);
    return loc;
  };
  const expected=(frame,index,source)=>{
    const rgb=Array.from(execFileSync(ff,['-v','error','-ss',String(frame/30),'-i',source,'-frames:v','1','-vf','format=rgb24,crop=1:1:640:360','-f','rawvideo','-']));
    assert.ok(rgb.length===3&&rgb.every((v,i)=>Math.abs(v-palette[index][i])<12),JSON.stringify({frame,index,rgb}));
  };
  const audioAt=(source,t)=>{
    const samples=execFileSync(ff,['-v','error','-ss',String(t),'-i',source,'-t','.1'.replace(/^\./,'0.'),'-vn','-ac','1','-ar','48000','-f','s16le','-']);
    assert.ok(samples.length>9000);let energy=0,cross=0;
    for(let i=0;i<samples.length;i+=2){const x=samples.readInt16LE(i);energy+=x*x;if(i&&samples.readInt16LE(i-2)<0&&x>=0)cross++;}
    return [Math.sqrt(energy/(samples.length/2)),cross*48000/(samples.length/2)];
  };
  async function preview(index){
    try{await p.waitForFunction(e=>{const v=document.querySelector('canvas#viewer-canvas').getContext('2d');const px=v.getImageData(v.canvas.width>>1,v.canvas.height>>1,1,1).data;return [0,1,2].every(i=>Math.abs(px[i]-e[i])<16);},{timeout:4500},palette[index]);}catch(err){throw Error(JSON.stringify({errors:c.errors,preview:await p.evaluate(()=>{const v=document.querySelector('#viewer-canvas').getContext('2d');return {time:document.querySelector('#playhead-time').textContent,pixel:[...v.getImageData(v.canvas.width>>1,v.canvas.height>>1,1,1).data]};})}),{cause:err});}
  }
  assert.equal(await p.$eval('#clip-retime',n=>n.textContent),'속도 · 정지 프레임');
  await select('locked');assert.equal(await mode('200'),'locked');await p.click('#clip-retime-close');
  await select('near-end');assert.equal(await mode('200'),'available');await p.click('#clip-retime-close');
  await select('clip');assert.equal(await mode('200'),'');await apply();
  let saved=await save(); assert.deepEqual([saved.start,saved.duration,saved.sourceIn,saved.ratePercent],[.5,1.5,.5,200]);
  await reopen();assert.match(await p.$eval('.tl-clip[data-clip-id=clip]',n=>n.textContent),/2×/);
  await start('clip');await advance(10);await preview(1);
  const fast=await render();
  expected(15,0,fast);expected(22,0,fast);expected(23,1,fast);expected(37,1,fast);expected(38,2,fast);expected(52,2,fast);expected(53,3,fast);expected(58,3,fast);
  const [loud,hz]=audioAt(fast,.93);assert.ok(loud>3000&&Math.abs(hz-720)<35,JSON.stringify({loud,hz}));
  await p.select('#ui-language','en');assert.equal(await p.$eval('#clip-retime',n=>n.textContent),'Speed · Freeze Frame');
  await start('clip');await advance(16);assert.equal(await mode('freeze'),'');await apply();
  saved=await save(); assert.deepEqual([saved.start,saved.duration,saved.sourceIn,saved.freezeAt],[.5,1.5,.5,47/30]);assert.ok(!saved.ratePercent);
  await reopen();assert.match(await p.$eval('.tl-clip[data-clip-id=clip]',n=>n.textContent),/Freeze/);
  await start('clip');await advance(4);await preview(1);
  const held=await render();expected(15,1,held);expected(23,1,held);expected(38,1,held);expected(59,1,held);
  assert.ok(audioAt(held,.93)[0]<10);
  await select('clip');assert.equal(await mode('50'),'');await apply();
  const slow=await render();expected(15,0,slow);expected(44,0,slow);expected(45,1,slow);expected(59,1,slow);
  await p.click('#undo');saved=await save();assert.equal(saved.freezeAt,47/30);
  const invalid=structuredClone(doc);invalid.clips[1].ratePercent=200;
  assert.equal((await post('api/save',invalid)).ok,false);
  assert.deepEqual(c.errors,[]);
  console.log('PASS real Mac Chrome: Korean/English, locked and unavailable source rejection, undo and save/reopen, preview, decoded 50%/200% video boundaries, pitch-preserving tempo, silent freeze.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
