// Mac: CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_reverse_video_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const src=path.join(c.store,'reverse-source.mp4'),pixels=Buffer.alloc(96*54*3*12);
  for(let i=0;i<12;i++)pixels.fill(20+i*18,i*96*54*3,(i+1)*96*54*3);
  execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgb24','-s','96x54','-r','30','-i','-',
     '-f','lavfi','-i','sine=f=727:r=48000','-t','0.4','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-threads','1',src],{input:pixels});
  const post=async(route,body,file)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const originalBytes=fs.readFileSync(src);
  const {asset}=await post('api/assets',originalBytes,'reverse-source.mp4');
  assert.deepEqual(asset.reverseSource,{fps:30,frames:12});assert.equal(asset.hasAudio,true);
  const id='reverse-video';
  const clip={id:'clip',kind:'video',trackId:'v',assetId:asset.id,start:2/30,sourceIn:2/30,duration:6/30};
  await post('api/save',{version:1,id,name:id,width:1280,height:720,fps:30,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],clips:[clip]});
  const readDisk=()=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'))).clips[0];
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  const open=async()=>{await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');};
  await open();
  await p.click('#clip-retime');await p.select('#clip-retime-mode','reverse');
  assert.equal(await p.$eval('#clip-retime-apply',n=>n.disabled),false);
  assert.match(await p.$eval('#clip-retime-status',n=>n.textContent),/7 → 2.*무음/);
  await p.click('#clip-retime-apply');
  const frames=[2,3,4,5,6,7], expected=[146,128,110,92,74,56];
  async function preview(){
   const levels=[];
   for(const [i,frame] of frames.entries()){
    const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{const r=e.getBoundingClientRect();return [r.left+t*Number(document.querySelector('#timeline-zoom').value),r.top+r.height/2];},frame/30);
    await p.mouse.click(...xy);
    await p.waitForFunction(v=>Math.abs(document.querySelector('#viewer-canvas').getContext('2d').getImageData(640,360,1,1).data[0]-v)<=4,{timeout:8000},expected[i]);
    levels.push(await p.evaluate(()=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(640,360,1,1).data[0]));
   }return levels;
  }
  const first=await preview();
  const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await saved;
  const disk=readDisk();
  assert.equal(disk.reverseVideo,true);
  assert.deepEqual([disk.start,disk.sourceIn,disk.duration],[clip.start,clip.sourceIn,clip.duration]);
  await open();assert.deepEqual(await preview(),first);
  const before=await p.$eval('#export-link',e=>e.getAttribute('href'));
  await p.click('#project-export');
  await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==old;},{timeout:40000},before);
  const file=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  const raw=execFileSync(ff,['-v','error','-i',file,'-vf','format=rgb24,crop=1:1:640:360','-threads','1','-f','rawvideo','-']);
  assert.equal(raw.length,8*3);assert.ok(raw[0]<10&&raw[3]<10);
  const actual=frames.map(frame=>raw[frame*3]);
  actual.forEach((v,i)=>assert.ok(Math.abs(v-first[i])<=4,JSON.stringify({first,actual})));
  const audio=execFileSync(ff,['-v','error','-i',file,'-vn','-f','s16le','-']);
  const sourceAudio=execFileSync(ff,['-v','error','-i',src,'-vn','-f','s16le','-']);
  assert.ok(audio.length>1000&&audio.every(v=>v===0));
  assert.ok(sourceAudio.some(v=>v!==0));
  assert.deepEqual(Buffer.from(await (await fetch(c.info.replace(/\/$/,'')+asset.url)).arrayBuffer()),originalBytes);
  await p.click('#clip-retime');await p.select('#clip-retime-mode','100');
  assert.equal(await p.$eval('#clip-retime-apply',n=>n.disabled),false);
  await p.click('#clip-retime-apply');
  await p.click('#clip-retime');
  assert.equal(await p.$eval('#clip-retime-mode',n=>n.value),'100');
  assert.deepEqual(c.errors,[]);
  console.log('CUT-21 silent reverse: trimmed source frames 7..2, reloaded and decoded: '+JSON.stringify({first,actual,mutedSamples:audio.length/2}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
