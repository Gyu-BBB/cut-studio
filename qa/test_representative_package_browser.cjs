// Mac: CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_representative_package_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const w=1280,h=720,frameBytes=w*h*4, projectName='QA-01 multi-layer handoff';
const titleBefore='편집 가능한 제목',titleAfter='다시 편집한 문구';
const thresholds={rgb:1,alpha:0,pcm:0};
function media(store){
 const files=[];
 for(const [name,color,hz] of [['left.mp4','0x808080',421],['right.mp4','0x174fc9',733]]){
  const file=path.join(store,name);
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=c='+color+':s=320x180:r=30:d=0.9','-f','lavfi','-i',
    'sine=f='+hz+':r=48000:d=0.9','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-threads','1','-shortest',file]);
  files.push(file);
 }
 const image=path.join(store,'overlay.png'),raw=Buffer.alloc(160*90*4);
 for(let y=20;y<70;y++)for(let x=25;x<135;x++)raw.set([232,28,80,128],(y*160+x)*4);
 execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgba','-video_size','160x90','-i','-','-frames:v','1','-threads','1',image],{input:raw});
 const tone=path.join(store,'separate.wav');
 execFileSync(ff,['-v','error','-f','lavfi','-i','sine=f=1097:r=48000:d=0.9','-c:a','pcm_s24le',tone]);
 return [...files,image,tone];
}
function decode(file){
 const {streams}=JSON.parse(execFileSync(fp,['-v','error','-count_frames','-show_streams','-of','json',file]));
 const v=streams.find(x=>x.codec_type==='video'),a=streams.find(x=>x.codec_type==='audio');
 assert.deepEqual([v.codec_name,v.profile,v.width,v.height,v.nb_read_frames,a.codec_name,a.sample_rate,a.channels],
                  ['prores','4444',w,h,'36','pcm_s24le','48000',2]);
 const frames=execFileSync(ff,['-v','error','-i',file,'-vf',"select='eq(n,3)+eq(n,14)+eq(n,20)+eq(n,27)+eq(n,34)',format=rgba",
                              '-fps_mode','passthrough','-threads','1','-f','rawvideo','-'],{maxBuffer:frameBytes*6});
 assert.equal(frames.length,frameBytes*5);
 const pcm=execFileSync(ff,['-v','error','-i',file,'-vn','-f','s24le','-']);
 assert.equal(pcm.length,57600*6);
 return {frames,pcm};
}
const mediaPath=(store,asset)=>path.join(store,'media',asset.id+path.extname(asset.name));
function snapshot(c,id){return JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));}
function comparison(project){
 const p=structuredClone(project),name=new Map(p.assets.map(a=>[a.id,a.name]));
 delete p.id;
 p.assets=p.assets.map(({name,type,width,height,duration,hasAudio})=>({name,type,width,height,duration,hasAudio})).sort((a,b)=>a.name.localeCompare(b.name));
 for(const clip of p.clips)if(clip.assetId)clip.assetId=name.get(clip.assetId);
 return p;
}
async function render(c){
 const p=c.page;
 await p.click('#export-format-open');
 await p.click('#export-format-form input[value=prores4444Alpha]');
 await p.click('#export-format-form button[type=submit]');
 const last=await p.$eval('#export-link',e=>e.getAttribute('href'));
 await p.click('#project-export');
 await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==old;},{timeout:55000},last);
 return path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
}
// A completed browser download is the artifact under test. Listen on Chrome's
// browser target; the page session only observes application/request events.
async function downloadPackage(c){
 const p=c.page, cdp=await p.browser().target().createCDPSession();
 const downloadDir=path.join(c.store,'browser-downloads');
 fs.mkdirSync(downloadDir);
 let download, state, status, response;
 const begin=e=>{
  if(e.suggestedFilename==='Cut Studio 프로젝트.zip'&&e.url.startsWith('blob:'+c.info))download=e;
 };
 const progress=e=>{if(e.guid===download?.guid)state=e;};
 const appResponse=r=>{if(r.url()===c.info+'api/package/export')response=r.status();};
 cdp.on('Browser.downloadWillBegin',begin);cdp.on('Browser.downloadProgress',progress);
 p.on('response',appResponse);
 try{
  await cdp.send('Browser.setDownloadBehavior',{behavior:'allowAndName',downloadPath:downloadDir,eventsEnabled:true});
  await p.click('#project-open');
  await p.waitForSelector('#open-overlay[open] #project-package-export:not([disabled])',{visible:true});
  // Open-project lists load asynchronously and can move the button between
  // coordinate calculation and mouse-up; activate the real focused control.
  await p.focus('#project-package-export');
  assert.equal(await p.evaluate(()=>document.activeElement.id),'project-package-export');
  await p.keyboard.press('Enter');
  const deadline=Date.now()+25000;
  while(Date.now()<deadline&&state?.state!=='completed'&&state?.state!=='canceled'){
   if(response>=400)break;
   await new Promise(r=>setTimeout(r,50));
  }
  status=await p.$eval('#project-package-status',e=>e.textContent);
  assert.equal(state?.state,'completed',`browser package download: HTTP ${response??'not observed'}, ${status}, event=${state?.state??(download?'started':'not observed')}`);
  const completed=path.join(downloadDir,download.guid),bundle=path.join(downloadDir,download.suggestedFilename);
  const bytes=fs.readFileSync(completed);
  assert.ok(bytes.length>4&&bytes.subarray(0,4).equals(Buffer.from([0x50,0x4b,0x03,0x04])),'completed download must contain ZIP bytes');
  fs.renameSync(completed,bundle);
  return bundle;
 }finally{
  p.off('response',appResponse);
  await cdp.detach();
 }
}
function pcmPower(bytes,hz,start,end){
 let x=0,y=0;
 for(let i=Math.round(start*48000);i<Math.round(end*48000);i++){
  const v=bytes.readIntLE(i*6,3), theta=2*Math.PI*hz*i/48000;
  x+=v*Math.sin(theta);y+=v*Math.cos(theta);
 }
 return Math.hypot(x,y);
}
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const a=await launch();let b;
 try{
  b=await launch();assert.notEqual(a.store,b.store);assert.notEqual(a.info,b.info);
  const request=async(route,data,name)=>{
   const r=await fetch(a.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},body:name?data:JSON.stringify(data)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const originals=media(a.store),assets=[];
  for(const f of originals)assets.push((await request('api/assets',fs.readFileSync(f),path.basename(f))).asset);
  const [left,right,overlay,tone]=assets;
  const payload={version:1,id:'qa01-source',name:projectName,width:w,height:h,fps:30,
    tracks:[{id:'v1',name:'Cuts',type:'visual'},{id:'v2',name:'Graphic',type:'visual'},
            {id:'v3',name:'Editable title',type:'visual'},{id:'a1',name:'Independent tone',type:'audio'}],
    assets,clips:[
     {id:'left',trackId:'v1',kind:'video',assetId:left.id,start:0,sourceIn:3/30,duration:18/30,brightness:.2},
     {id:'right',trackId:'v1',kind:'video',assetId:right.id,start:18/30,sourceIn:1/30,duration:18/30,saturation:1.25,
      effects:[{type:'posterize',levels:7,enabled:true}]},
     {id:'overlay',trackId:'v2',kind:'image',assetId:overlay.id,start:8/30,duration:22/30,x:.75,y:.73,scale:.38,opacity:.8},
     {id:'title',trackId:'v3',kind:'text',text:titleBefore,start:20/30,duration:13/30,x:.43,y:.24,fontSize:58,color:'#ffffff'},
     {id:'tone',trackId:'a1',kind:'audio',assetId:tone.id,start:6/30,sourceIn:0,duration:24/30,volume:.48,
      audioFX:{eq:{enabled:true,bands:[{frequency:1097,q:1,gain:3}]}}}
    ]};
  await request('api/save',payload);
  const p=a.page, q=b.page;
  await p.goto(a.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),payload.id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(name=>document.querySelector('#project-name').value===name&&document.querySelectorAll('.tl-clip').length===5,{},projectName);
  const sourcePath=path.join(a.store,'projects',payload.id+'.cutstudio.json'),sourceBefore=fs.readFileSync(sourcePath);
  const initial=snapshot(a,payload.id);
  const unsupported=structuredClone(initial);
  unsupported.clips.find(c=>c.id==='title').fontFamily='Georgia';
  const refused=await fetch(a.info+'api/package/export',{
   method:'POST',headers:{'Content-Type':'application/json','X-Cut-Studio':'local'},body:JSON.stringify(unsupported)
  });
  assert.equal(refused.status,400);
  assert.match((await refused.json()).error,/기본 글꼴 이외의 글꼴/);
  const reference=decode(await render(a));
  const bundle=await downloadPackage(a);
  assert.ok(!fs.readFileSync(bundle).includes(Buffer.from(a.store)));
  await q.goto(b.info,{waitUntil:'networkidle0'});
  const missing=path.join(a.store,'missing-wave.zip');
  execFileSync('python3',['-c',`import json, sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as src, zipfile.ZipFile(sys.argv[2], 'w') as out:
    manifest=json.loads(src.read('manifest.json'))
    gap=next(entry['file'] for entry in manifest['media'] if entry['name']=='separate.wav')
    for item in src.namelist():
        if item != gap: out.writestr(item, src.read(item))
`,bundle,missing]);
  const files=()=>['projects','media'].map(dir=>fs.readdirSync(path.join(b.store,dir)).sort());
  const before=files();
  await q.click('#project-open');
  const transfer=q.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/package/import'));
  await (await q.$('#project-package-input')).uploadFile(missing);
  assert.equal((await transfer).status(),400);
  await q.waitForFunction(()=>document.querySelector('#project-package-status').textContent.includes('원본 미디어가 빠져'));
  assert.deepEqual(files(),before,'missing media aborts before files or project are installed');
  assert.ok(await q.$('#open-overlay[open]'));
  await (await q.$('#project-package-input')).uploadFile(bundle);
  await q.waitForFunction(name=>!document.querySelector('#open-overlay').open&&document.querySelector('#project-name').value===name,{},projectName);
  const rid=await q.evaluate(()=>localStorage.getItem('cutStudioLast'));
  assert.notEqual(rid,payload.id);
  const restored=snapshot(b,rid);
  assert.deepEqual(comparison(restored),comparison(initial));
  assert.ok(restored.clips.find(x=>x.id==='tone').audioFX.eq.enabled);
  for(const from of initial.assets){
   const to=restored.assets.find(v=>v.name===from.name);assert.notEqual(to.id,from.id);
   const bytes=fs.readFileSync(originals.find(f=>path.basename(f)===from.name));
   assert.ok(fs.readFileSync(mediaPath(a.store,from)).equals(bytes));
   assert.ok(fs.readFileSync(mediaPath(b.store,to)).equals(bytes));
  }
  await q.reload({waitUntil:'networkidle0'});
  await q.waitForFunction(name=>document.querySelector('#project-name').value===name&&document.querySelectorAll('.tl-clip').length===5,{},projectName);
  const after=decode(await render(b));
  let rgb=0,alpha=0;
  for(let i=0;i<reference.frames.length;i++){
   const d=Math.abs(reference.frames[i]-after.frames[i]);if(i%4===3)alpha=Math.max(alpha,d);else rgb=Math.max(rgb,d);
  }
  assert.ok(rgb<=thresholds.rgb&&alpha===thresholds.alpha,JSON.stringify({rgb,alpha}));
  assert.ok(reference.pcm.equals(after.pcm),'PCM tolerance is zero decoded 24-bit samples');
  const tones=[pcmPower(after.pcm,421,.31,.53),pcmPower(after.pcm,733,.71,.93),pcmPower(after.pcm,1097,.71,.93)];
  assert.ok(tones.every(x=>x>1e8),JSON.stringify(tones));
  assert.ok(tones[0]>10*pcmPower(after.pcm,733,.31,.53)&&tones[1]>10*pcmPower(after.pcm,421,.71,.93));

  await q.$eval('.tl-clip[data-kind=text]',n=>n.focus());await q.keyboard.press('Enter');
  await q.$eval('[data-clip-field=text]',(n,value)=>{n.value=value;n.dispatchEvent(new Event('change',{bubbles:true}));},titleAfter);
  const saved=q.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await q.click('#project-save');await saved;
  const edited=snapshot(b,rid);assert.equal(edited.clips.find(c=>c.id==='title').text,titleAfter);
  const intended=comparison(restored);intended.clips.find(c=>c.id==='title').text=titleAfter;
  assert.deepEqual(comparison(edited),intended);
  await q.reload({waitUntil:'networkidle0'});await q.waitForFunction(name=>document.querySelector('#project-name').value===name,{},projectName);
  const changed=decode(await render(b));
  assert.ok(after.pcm.equals(changed.pcm));
  for(const frame of [0,1,4])assert.ok(after.frames.subarray(frame*frameBytes,(frame+1)*frameBytes).equals(changed.frames.subarray(frame*frameBytes,(frame+1)*frameBytes)));
  let changedTitlePixels=0;
  for(const frame of [2,3])for(let y=100;y<260;y++)for(let x=320;x<780;x++){
   const i=(frame*w*h+y*w+x)*4;
   if(Math.abs(after.frames[i]-changed.frames[i])>8)changedTitlePixels++;
  }
  assert.ok(changedTitlePixels>300,changedTitlePixels);
  assert.deepEqual(fs.readFileSync(sourcePath),sourceBefore);
  assert.deepEqual(a.errors,[]);assert.deepEqual(b.errors,[]);
  console.log('QA-01 native editable multitrack handoff; '+JSON.stringify({media:4,tracks:4,clips:5,frames:36,sampled:[3,14,20,27,34],rgb,alpha,pcmBytes:after.pcm.length,pcmSampleDelta:0,changedTitlePixels,unsupportedFontRefused:true,missingMediaRefused:true,tones:tones.map(Math.round)}));
 }finally{await Promise.all([a.cleanup(),b?.cleanup()].filter(Boolean));}
})().then(()=>{
 // The serial runner owns this process; by now the cleanup in finally has
 // completed. Do not wait indefinitely on idle HTTP client handles.
 if(process.env.CUT_STUDIO_QA_NATIVE_SERIAL==='1')process.exit(0);
}).catch(e=>{console.error(e);process.exitCode=1;});
