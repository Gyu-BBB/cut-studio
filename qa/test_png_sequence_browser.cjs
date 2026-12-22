const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const {createHash}=require('node:crypto');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', py=process.env.PYTHON||'python3';
const w=1280,h=720,sleep=ms=>new Promise(r=>setTimeout(r,ms));
function fixture(dir,name,rgba){
 const output=path.join(dir,name+'.png'), pixels=Buffer.alloc(w*h*4);
 for(let y=250;y<450;y++)for(let x=470;x<820;x++)pixels.set(rgba,(y*w+x)*4);
 cp.execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgba','-video_size',w+'x'+h,'-i','-',
   '-frames:v','1','-threads','1','-c:v','png',output],{input:pixels});
 return output;
}
function unpack(file,names,folder){
 const out=cp.execFileSync(py,['-c',
  "import json,sys,zipfile,pathlib; z=zipfile.ZipFile(sys.argv[1]); names=json.loads(sys.argv[2]); assert z.namelist()==names; assert z.testzip() is None; assert all(q.date_time==(1980,1,1,0,0,0) and q.compress_type==zipfile.ZIP_STORED for q in z.infolist()); root=pathlib.Path(sys.argv[3]); root.mkdir(); [(root / n).write_bytes(z.read(n)) for n in names]; print(len(names))",
  file,JSON.stringify(names),folder]);
 assert.equal(Number(out),names.length);
 return names.map(n=>{
   const d=cp.execFileSync(ff,['-v','error','-i',path.join(folder,n),'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:w*h*5});
   assert.equal(d.length,w*h*4);
   const px=(x,y)=>[...d.subarray((y*w+x)*4,(y*w+x)*4+4)];
   if(n.endsWith('.tiff'))assert.match(cp.execFileSync('/usr/bin/sips',['-g','format','-g','hasAlpha',path.join(folder,n)],{encoding:'utf8'}),/format: tiff\n\s+hasAlpha: yes/);
   return {rgbaDigest:createHash('sha256').update(d).digest('hex'),center:px(640,360),corner:px(0,0)};
 });
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const a=fixture(c.store,'red-before',[232,20,40,128]),b=fixture(c.store,'green-after',[14,228,30,196]);
  const downloads=fs.mkdtempSync(path.join(c.store,'png-downloads-'));
  const session=await p.createCDPSession();await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');
  await p.$eval('#new-project-form [name=name]',e=>{e.value='한'.repeat(80);});
  await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(a,b);await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===2);
  const getId=async name=>p.$$eval('.asset-card',(els,n)=>els.find(x=>x.querySelector('.asset-name').textContent===n).dataset.assetId,name);
  const add=async name=>p.$eval('.asset-card[data-asset-id="'+await getId(name)+'"] .asset-add',e=>e.click());
  const seek=async t=>{
   const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{
    const r=e.getBoundingClientRect();return [r.left+t*Number(document.querySelector('#timeline-zoom').value),r.top+r.height/2];
   },t);
   await p.mouse.click(...xy);
  };
  const duration=async n=>p.$eval('[data-clip-field=duration]',(e,n)=>{e.value=String(n);e.dispatchEvent(new Event('change',{bubbles:true}));},n);
  await add('red-before.png');await duration(1);await seek(1);await add('green-after.png');await duration(1);
  const bounds=async(s,e)=>{
    await seek(s);await p.click('#sequence-marks');await p.click('#range-in');await p.click('#marks-close');
    await seek(e);await p.click('#sequence-marks');await p.click('#range-out');
  };
  const exportRange=async(s,e,names,format='png')=>{
    const button='#range-'+format+'-sequence';
    await bounds(s,e);
    assert.ok(await p.$eval(button,e=>!e.disabled));
    const queued=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/render-range');
    const previous=await p.$eval('#export-link',e=>e.getAttribute('href'));
    await p.click(button);
    const req=await queued;assert.equal(req.status(),202,await req.text());
    const {id}=await req.json();
    await p.waitForFunction(previous=>{
      const h=document.querySelector('#export-link'),e=document.querySelector('#project-status');
      return !h.hidden&&h.getAttribute('href')!==previous||e.dataset.state==='error';
    },{timeout:30000},previous);
    if(await p.$eval('#export-link',e=>e.hidden))throw Error(await p.$eval('#project-status',e=>e.textContent));
    const status=await p.evaluate(async id=>(await fetch('/api/render/'+id)).json(),id);
    assert.equal(status.state,'complete');assert.equal(status.percent,100);assert.equal(status.phase,'packaging');
    const name=await p.$eval('#export-link',e=>e.download);
    assert.match(name,/ · (PNG|TIFF) sequence · range · [0-9]{8}-[0-9]{6}-[a-f0-9]{32}\.zip$/);
    assert.ok(name.includes(' · '+format.toUpperCase()+' sequence · '));
    assert.ok(Buffer.byteLength(name,'utf8')<256);
    const mime=await p.$eval('#export-link',async link=>
      (await fetch(link.href,{headers:{Range:'bytes=0-0'}})).headers.get('content-type'));
    assert.match(mime,/application\/zip/);
    await p.click('#export-link');
    const file=path.join(downloads,name);
    for(let i=0;i<100&&!fs.existsSync(file);i++)await sleep(80);
    assert.ok(fs.existsSync(file));
    return unpack(file,names,path.join(c.store,'extracted-'+id));
  };
  const boundary=await exportRange(29/30,32/30,['frame_00000029.png','frame_00000030.png','frame_00000031.png']);
  const one=await exportRange(30/30,31/30,['frame_00000030.png']);
  const tiff=await exportRange(29/30,32/30,['frame_00000029.tiff','frame_00000030.tiff','frame_00000031.tiff'],'tiff');
  assert.deepEqual(tiff,boundary,'every decoded TIFF RGBA byte must match PNG');
  function verify({center,corner}, expected){
    assert.equal(corner[3],0);assert.ok(center.every((v,i)=>Math.abs(v-expected[i])<=1),JSON.stringify({center,expected}));
  }
  verify(boundary[0],[232,20,40,128]);for(const f of [...boundary.slice(1),...one])verify(f,[14,228,30,196]);
  const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==="POST"&&new URL(r.url()).pathname==="/api/save");
  await p.click("#project-save");await saved;
  const pid=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
  const project=JSON.parse(fs.readFileSync(path.join(c.store,'projects',pid+'.cutstudio.json')));
  const post=(route,data)=>p.evaluate(async ({route,data})=>{
   const r=await fetch(route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(data)});
   return {status:r.status,body:await r.json()};
  },{route,data});
  const before=fs.readdirSync(path.join(c.store,'exports')).length;
  const full=await post('/api/render',{...project,exportFormat:'pngSequence'});
  assert.equal(full.status,400);assert.match(full.body.error,/구간에서만/);
  const fullTiff=await post('/api/render',{...project,exportFormat:'tiffSequence'});
  assert.equal(fullTiff.status,400);assert.match(fullTiff.body.error,/TIFF 시퀀스.*구간에서만/);
  const omitted=await post('/api/render-range',{...project,exportRange:{in:0,out:0},exportFormat:'pngSequence'});
  assert.equal(omitted.status,400);
  const long={...project,width:3840,height:2160,exportRange:{in:0,out:.7},exportFormat:'pngSequence'};
  const limit=await post('/api/render-range',long);
  assert.equal(limit.status,400);assert.match(limit.body.error,/512 MiB/);
  assert.equal(fs.readdirSync(path.join(c.store,'exports')).length,before);
  const dip={...project,exportFormat:'pngSequence',exportRange:{in:.9,out:1},clips:[
   {...project.clips[0],duration:1.2},{...project.clips[1],start:.8,
    transition:{kind:'dipWhite',fromId:project.clips[0].id,duration:.4}}
  ]};
  const queuedDip=await post('/api/render-range',dip);assert.equal(queuedDip.status,202);
  const failedDip=await p.waitForFunction(async id=>{
   const status=await (await fetch('/api/render/'+id)).json();return status.state==='failed'&&status.error;
  },{timeout:30000,polling:200},queuedDip.body.id).then(e=>e.jsonValue());
  assert.match(failedDip,/디프·푸시·슬라이드/);
  assert.equal(fs.readdirSync(path.join(c.store,'exports')).length,before);
  const heavy={...project,id:'png-cancel',name:'PNG Cancel',width:3840,height:2160,exportRange:{in:.8,out:1.3}};
  assert.equal((await post('/api/save',heavy)).status,200);
  await p.evaluate(()=>localStorage.setItem('cutStudioLast','png-cancel'));await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='PNG Cancel');
  await p.click('#sequence-marks');await p.click('#range-png-sequence');
  await p.waitForSelector('#export-cancel:not([hidden])');await p.click('#export-cancel');
  await p.waitForFunction(()=>document.querySelector('#export-status').textContent==='내보내기를 취소했어요.',{timeout:30000});
  for(let i=0;i<80&&fs.readdirSync(path.join(c.store,'exports')).some(x=>x.startsWith('.cut-sequence-'));i++)await sleep(60);
  assert.ok(await p.$eval('#export-link',e=>e.hidden));
  assert.equal(fs.readdirSync(path.join(c.store,'exports')).length,before);
  await p.select('#ui-language','en');await p.click('#sequence-marks');
  assert.match(await p.$eval('#range-png-sequence',e=>e.textContent),/PNG sequence ZIP/);
  assert.match(await p.$eval('#range-tiff-sequence',e=>e.textContent),/TIFF sequence ZIP/);
  assert.deepEqual(c.errors,[]);
  console.log('PASS Chrome half-open PNG/TIFF sequence ZIP (full RGBA parity), 3 frames and 1 frame, exact RGBA, bounds, no full export, disk cleanup on cancel:',JSON.stringify({boundary,one}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
