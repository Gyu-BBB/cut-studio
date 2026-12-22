'use strict';
// CUT_STUDIO_AAF_PYTHON=/path/to/pinned/python CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_aaf_four_audio_cuts_browser.cjs
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.CUT_STUDIO_AAF_PYTHON;
const run=(args)=>execFileSync(ff,['-v','error','-nostdin','-threads','1',...args],{timeout:15000});
const wait=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 assert.ok(py);
 const c=await launch(),p=c.page;
 try{
  const root=c.store,video=path.join(root,'picture.mp4');
  run(['-f','lavfi','-i','testsrc2=size=160x90:rate=25','-an','-t','1','-pix_fmt','yuv420p',
   '-field_order','progressive','-color_range','tv','-colorspace','bt709','-color_primaries','bt709',
   '-color_trc','bt709','-c:v','libx264','-bsf:v','h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1:video_full_range_flag=0',video]);
  const files=[video,...['a','b','c','stereo'].map(s=>path.join(root,s+'.wav'))];
  for(const [i,f] of files.slice(1).entries()){
   run(['-f','lavfi','-i','sine=f='+[427,701,811,901][i]+':sample_rate=48000','-t','1','-ac',i===3?'2':'1','-c:a','pcm_s16le',f]);
  }
  const originals=files.map(f=>fs.readFileSync(f)),post=(route,payload,name,extra={})=>fetch(c.info+'api/'+route,
   {method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':Buffer.isBuffer(payload)?
    'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{}),...extra},
    body:Buffer.isBuffer(payload)?payload:JSON.stringify(payload)});
  const [v,a,b,z,stereo]=await Promise.all(originals.map(async (bytes,i)=>{
   const r=await post('assets',bytes,path.basename(files[i]));assert.equal(r.status,201,await r.clone().text());return (await r.json()).asset;
  }));
  assert.ok(a.aafMonoSource&&b.aafMonoSource&&z.aafMonoSource&&!stereo.aafMonoSource);
  const cuts=[[2,1,2,a],[7,5,3,b],[12,13,3,a],[20,9,4,b]];
  const id='four-aaf-audio-cuts',project={version:1,id,name:id,width:1280,height:720,fps:25,assets:[v,a,b,z,stereo],
   tracks:[{id:'v',type:'visual'},{id:'a',type:'audio'}],
   clips:[{id:'v',kind:'video',trackId:'v',assetId:v.id,start:0,sourceIn:0,duration:18/25},
    ...cuts.map(([at,start,len,asset],i)=>({id:'a'+i,kind:'audio',trackId:'a',assetId:asset.id,
                                  start:at/25,sourceIn:start/25,duration:len/25}))]};
  const route='exchange/aaf/export-offline',exportDraft=draft=>post(route,{project:draft,acknowledgeOffline:true});
  for(const [edit,reason] of [
   [d=>{d.clips.push({...d.clips[1],id:'a4',start:18/25});},'scope'],
   [d=>{d.clips[3].assetId=z.id;},'scope'],
   [d=>{d.clips[3].assetId=stereo.id;},'audio'],
   [d=>{d.clips[4].start=14/25;},'timing'],
  ]){
   const d=structuredClone(project);edit(d);
   const r=await exportDraft(d);assert.equal(r.status,422,await r.clone().text());assert.equal((await r.json()).reason,reason);
  }
  const src=await post('save',project);assert.equal(src.status,200,await src.clone().text());
  const projectFile=path.join(root,'projects',id+'.cutstudio.json'),before=fs.readFileSync(projectFile);
  const dl=path.join(root,'test-downloads');fs.mkdirSync(dl);
  const cdp=await p.createCDPSession();await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dl});
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===5);
  const download=async name=>{
   const f=path.join(dl,name);
   for(let i=0;i<100;i++){if(fs.existsSync(f)&&fs.statSync(f).size>0){const n=fs.statSync(f).size;await wait(100);if(fs.existsSync(f)&&fs.statSync(f).size===n)return f;}await wait(60);}
   throw Error("Incomplete download: "+name);
  };
  await p.click('#aaf-export-open');await p.click('#aaf-export-approved');await p.click('#aaf-export-save');
  const file=await download('cut-studio-offline-cuts.aaf'),actual=JSON.parse(execFileSync(py,['-I','-B','-c',`
import aaf2,json,sys
with aaf2.open(sys.argv[1], 'r') as f:
 assert not list(f.content.essencedata) and len(f.content.mobs)==7
 assert all(not list(m.descriptor.locator) for m in f.content.sourcemobs())
 comp=next(f.content.compositionmobs())
 s=comp.slots[1];seq=s.segment
 assert s.edit_rate==48000 and s.origin==0 and seq.length==46080
 sources=[]; rows=[]; pos=0
 for child in seq.components:
  if type(child).__name__=='Filler':
   rows.append(['gap',pos,child.length])
  else:
   assert type(child).__name__=='SourceClip'
   m=child.mob_id
   if m not in sources:sources.append(m)
   rows.append(['cut',pos,child.length,child.start,sources.index(m)])
  pos+=child.length
 print(json.dumps(rows))
`,file],{encoding:'utf8'}));
  assert.deepEqual(actual,[
   ['gap',0,3840],['cut',3840,3840,1920,0],['gap',7680,5760],['cut',13440,5760,9600,1],
   ['gap',19200,3840],['cut',23040,5760,24960,0],['gap',28800,9600],['cut',38400,7680,17280,1]
  ]);
  await p.click('#aaf-export-timing');
  const csv=fs.readFileSync(await download('cut-studio-offline-aaf-timing.csv'),'utf8').trim().split('\r\n').slice(-4);
  assert.deepEqual(csv.map(row=>row.split(',').at(-1)),['audio-1','audio-2','audio-1','audio-2']);
  const raw=fs.readFileSync(file),response=await post('exchange/aaf/relink-check',raw);assert.ok(response.ok);
  const report=await response.json();
  const refused=await post('exchange/aaf/relink-plan',raw,null,{'X-AAF-Approve':'1','X-AAF-Revision':report.revision,
   'X-AAF-Size':'1280x720','X-AAF-Sources':JSON.stringify({'video-1':v.id,'audio-1':a.id,'audio-2':stereo.id})});
  assert.equal(refused.status,422);assert.equal((await refused.json()).reason,'audio');
  await p.$eval("#aaf-export-close",n=>n.focus());await p.keyboard.press("Enter");
  await p.waitForFunction(()=>!document.querySelector("#aaf-export-dialog").open);
  await p.$eval("#aaf-relink-open",n=>n.focus());await p.keyboard.press("Enter");await p.waitForSelector("#aaf-relink-dialog[open]");
  const review=p.waitForResponse(r=>r.request().method()==="POST"&&new URL(r.url()).pathname==="/api/exchange/aaf/relink-check");
  await (await p.$('#aaf-relink-file')).uploadFile(file);
  assert.equal((await review).status(),200);
  await p.waitForFunction(()=>document.querySelector('#aaf-relink-audio-info').textContent.includes('[4]'));
  assert.equal(await p.$$eval('#aaf-relink-audio-2 option',(xs,id)=>xs.some(o=>o.value===id),stereo.id),false);
  await p.select('#aaf-relink-video',v.id);await p.select('#aaf-relink-audio',a.id);await p.select('#aaf-relink-audio-2',b.id);
  await p.click('#aaf-relink-confirm');await p.click('#aaf-relink-apply');
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='AAF cuts');
  const newId=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));assert.notEqual(newId,id);
  const checked=JSON.parse(fs.readFileSync(path.join(root,'projects',newId+'.cutstudio.json')));
  assert.deepEqual(checked.clips.filter(x=>x.kind==='audio').map(x=>[x.start,x.sourceIn,x.duration,x.assetId]),
   cuts.map(([at,start,len,asset])=>[at/25,start/25,len/25,asset.id]));
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===5&&document.querySelector('#project-name').value==='AAF cuts');
  async function pcm(draft){
   const r=await post('render',{...draft,exportFormat:'wavPcm24'});assert.ok(r.ok,await r.clone().text());const {id}=await r.json();
   for(let i=0;i<80;i++){
    const e=await (await fetch(c.info+'api/render/'+id)).json();
    if(e.state==='complete')return run(['-i',path.join(root,'exports',e.filename),'-f','s24le','-']);
    assert.notEqual(e.state,'failed',JSON.stringify(e));await wait(100);
   }throw Error('audio render timeout');
  }
  const out=await pcm(checked),ref=await pcm(project);
  assert.deepEqual(out,ref);assert.equal(out.length,46080*6);
  for(const [start,end] of [[0,3840],[7680,13440],[19200,23040],[28800,38400]]){
   assert.ok(out.subarray(start*6,end*6).every(x=>x===0));
  }
  const sources=new Map([[a.id,run(['-i',files[1],'-f','s16le','-'])],[b.id,run(['-i',files[2],'-f','s16le','-'])]]);
  for(const [at,start,len,asset] of cuts){
   for(let k=0;k<len*1920;k++){
    const expected=sources.get(asset.id).readInt16LE((start*1920+k)*2)*256*Math.SQRT1_2/.97;
    for(let ch=0;ch<2;ch++)assert.ok(Math.abs(out.readIntLE((at*1920+k)*6+ch*3,3)-expected)<3);
   }
  }
  assert.deepEqual(fs.readFileSync(projectFile),before);
  assert.deepEqual(files.map(f=>fs.readFileSync(f)),originals);assert.deepEqual(c.errors,[]);
  console.log('Four native mono AAF cuts: two explicit originals, exact gaps and source sample spans through re-open, independent pyaaf2 and PCM24 samples.');
 }finally{await c.cleanup();}
})().catch(err=>{console.error(err);process.exitCode=1;});
