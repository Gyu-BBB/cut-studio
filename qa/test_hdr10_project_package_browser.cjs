'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',fp='/opt/homebrew/bin/ffprobe',n=15;
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const run=(tool,args)=>execFileSync(tool,['-v','error',...args],{timeout:30000,maxBuffer:6*1024*1024});
const py=(code,...args)=>execFileSync('python3',['-c',code,...args],{maxBuffer:8*1024*1024});
function source(file,level=150){
 const md='G(13250,34500)B(7500,3000)R(34000,16000)WP(15635,16450)L(10000000,50)';
 run(ff,['-f','lavfi','-i','nullsrc=s=1280x720:r=30:d=0.5,format=yuv420p10le,geq=lum='+level+'+30*N+floor(X/320)*120:cb=512:cr=512',
  '-t','0.5','-c:v','libx265','-threads','1','-x265-params',
  'pools=1:frame-threads=1:log-level=error:lossless=1:bframes=0:keyint=4:min-keyint=4:scenecut=0:open-gop=0:colorprim=9:transfer=16:colormatrix=9:hdr10=1:master-display='+md+':max-cll=1000,400',
  '-tag:v','hvc1','-color_range','tv','-color_primaries','bt2020','-color_trc','smpte2084','-colorspace','bt2020nc',
  '-movflags','+write_colr+faststart',file]);
}
const packetRows=file=>JSON.parse(run(fp,['-select_streams','v:0','-show_packets','-show_entries','packet=pts,dts,duration,data_hash','-show_data_hash','sha256','-of','json',file])).packets;
const decoded=file=>run(ff,['-i',file,'-map','0:v:0','-pix_fmt','yuv420p10le','-f','framemd5','-'])
 .toString().split('\n').filter(x=>/^\s*0,/.test(x)).map(line=>line.split(',').at(-1).trim());
const manifest=file=>JSON.parse(py("import sys,zipfile; print(zipfile.ZipFile(sys.argv[1]).read('manifest.json').decode())",file));
function send(c,route,data,{file=false,retain=false}={}){
 return fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':
    retain?'application/octet-stream':file?'application/zip':'application/json',...(retain?{'X-Filename':'fixture.mp4','X-Color-Conversion':'pq-hdr10-retain-with-sdr-v1'}:{})},
    body:file||retain?data:JSON.stringify(data)});
}
(async()=>{
 const a=await launch(),b=await launch();
 try{
  const p=a.page, dest=b.page, original=path.join(a.store,'master.mp4'),changed=path.join(a.store,'changed.mp4');
  source(original);source(changed,240);
  const bytes=fs.readFileSync(original);
  const importAsset=await send(a,'assets',bytes,{retain:true});
  assert.equal(importAsset.status,201,await importAsset.clone().text());
  const {asset}=await importAsset.json();
  const id='package-hdr10',name='Portable HDR10';
  const spec={version:1,id,name,width:1280,height:720,fps:30,assets:[asset],tracks:[{id:'v',type:'visual',name:'V'}],
   clips:[{id:'clip',trackId:'v',kind:'video',assetId:asset.id,start:0,sourceIn:0,duration:n/30}]};
  assert.ok((await send(a,'save',spec)).ok);
  await p.goto(a.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(name=>document.querySelector('#project-name').value===name&&document.querySelectorAll('.tl-clip').length===1,{},name);
  const session=await p.createCDPSession();await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:a.store});
  await p.click('#project-open');await p.waitForSelector('#open-overlay[open]');
  const download=async(id,file)=>{
   await p.waitForFunction(id=>!document.getElementById(id).disabled,{},id);
   await p.$eval('#'+id,b=>b.click());
   const dst=path.join(a.store,file);
   for(let i=0;i<160&&!fs.existsSync(dst);i++)await sleep(50);
   assert.ok(fs.existsSync(dst),await p.$eval('#project-package-status',n=>n.textContent));
   return dst;
  };
  const regular=await download('project-package-export','Cut Studio 프로젝트.zip');
  assert.equal(manifest(regular).version,1);
  assert.ok(!fs.readFileSync(regular).includes(Buffer.from('source/original-hdr10.mp4')));
  const bundle=await download('project-package-export-hdr10','Cut Studio HDR10 원본.zip');
  const m=manifest(bundle);
  assert.equal(m.version,3);assert.equal(m.hdr10Source.assetId,asset.id);
  const member=py("import sys,zipfile; sys.stdout.buffer.write(zipfile.ZipFile(sys.argv[1]).read('source/original-hdr10.mp4'))",bundle);
  assert.deepEqual(member,bytes);
  const wrong=path.join(a.store,'nonmatching-source.zip');
  py(`import sys,json,zipfile,hashlib
with zipfile.ZipFile(sys.argv[1]) as src,zipfile.ZipFile(sys.argv[3],'w') as out:
 m=json.loads(src.read('manifest.json')); field=m['hdr10Source']; data=open(sys.argv[2],'rb').read()
 field['sha256']=hashlib.sha256(data).hexdigest()
 for name in src.namelist():
  out.writestr(name,json.dumps(m) if name=='manifest.json' else data if name==field['file'] else src.read(name))
`,bundle,changed,wrong);
  await dest.goto(b.info,{waitUntil:'networkidle0'});
  const contents=()=>['projects','media','hdr10-originals'].map(d=>{
   const target=path.join(b.store,d);return fs.existsSync(target)?fs.readdirSync(target).sort():[];
  });
  const before=contents();
  const refused=await send(b,'package/import',fs.readFileSync(wrong),{file:true});
  assert.equal(refused.status,400);assert.match((await refused.json()).error,/같은 SDR 사본/);assert.deepEqual(contents(),before);
  await dest.click('#project-open');
  await (await dest.$('#project-package-input')).uploadFile(bundle);
  await dest.waitForFunction(name=>!document.querySelector('#open-overlay').open&&document.querySelector('#project-name').value===name,{},name);
  const restored=contents()[0].map(f=>JSON.parse(fs.readFileSync(path.join(b.store,'projects',f)))).find(p=>p.name===name);
  assert.ok(restored);
  assert.notEqual(restored.id,id);assert.notEqual(restored.assets[0].id,asset.id);
  const got=restored.assets[0],installed=path.join(b.store,'hdr10-originals',got.id+'.mp4');
  assert.equal(restored.clips[0].assetId,got.id);
  assert.deepEqual(fs.readFileSync(installed),bytes);
  assert.notEqual(got.colorConversion.input.color_transfer,got.sourceColor.color_transfer);
  assert.deepEqual(got.nativeHdr10.trimStartFrames,[0,4,8,12]);
  assert.deepEqual(fs.readFileSync(path.join(a.store,'media',asset.id+'.mp4')),fs.readFileSync(path.join(b.store,'media',got.id+'.mp4')));
  await dest.reload({waitUntil:'networkidle0'});
  await dest.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===1);
  const exportJob=async(goal,data)=>{
   const response=await send(b,'render',{...data,exportFormat:goal});assert.equal(response.status,202,await response.clone().text());
   const {id}=await response.json();
   const job=await dest.waitForFunction(async key=>{
    const j=await fetch('/api/render/'+key).then(r=>r.json());
    return ['failed','complete'].includes(j.state)?j:false;
   },{timeout:22000,polling:100},id).then(x=>x.jsonValue());
   assert.equal(job.state,'complete',JSON.stringify(job));
   return path.join(b.store,'exports',job.filename);
  };
  const whole=await exportJob('hdr10SourceCopy',restored);
  assert.deepEqual(packetRows(whole),packetRows(original));
  assert.deepEqual(decoded(whole),decoded(original));
  const cut=await exportJob('hdr10SourceTrim',{...restored,clips:[{...restored.clips[0],sourceIn:4/30,duration:7/30}]});
  assert.deepEqual(decoded(cut),decoded(original).slice(4,11));
  const frames=JSON.parse(run(fp,['-show_frames','-select_streams','v:0','-of','json',cut])).frames;
  assert.equal(frames[0].pts,0);assert.equal(frames.length,7);
  for(const f of frames)assert.ok(f.side_data_list?.some(s=>s.side_data_type==='Mastering display metadata'));
  assert.deepEqual(a.errors,[]);assert.deepEqual(b.errors,[]);
  console.log('Mac Chrome v3 HDR10 ZIP: explicit source only, independent SDR reproduction, new IDs/private byte-identical original, preserved full and eligible keyframe trim output; ordinary v1 and mismatched package guards.');
 }finally{await Promise.all([a.cleanup(),b.cleanup()]);}
})().then(()=>{
 // The serial runner owns this process; by now the cleanup in finally has
 // completed. Do not wait indefinitely on idle HTTP client handles.
 if(process.env.CUT_STUDIO_QA_NATIVE_SERIAL==='1')process.exit(0);
}).catch(e=>{console.error(e);process.exitCode=1;});
