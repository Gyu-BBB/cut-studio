'use strict';
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const {execFileSync}=require('node:child_process'), {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', python=process.env.CUT_STUDIO_AAF_PYTHON;
const run=args=>execFileSync(ff,['-v','error','-nostdin','-threads','1',...args],{timeout:15000});
const wait=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 assert.ok(python);
 const c=await launch(),p=c.page;
 try{
  const root=c.store,v=path.join(root,'multicut-video.mp4'),a=path.join(root,'multicut-audio.wav');
  run(['-f','lavfi','-i','testsrc2=size=160x90:rate=25','-an','-vf','setsar=1','-t','1','-pix_fmt','yuv420p',
    '-field_order','progressive','-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
    '-c:v','libx264','-bsf:v','h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1:video_full_range_flag=0','-threads','1',v]);
  run(['-f','lavfi','-i','sine=f=427:sample_rate=48000','-t','1','-c:a','pcm_s16le',a]);
  const post=(route,body,name)=>fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':Buffer.isBuffer(body)?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
   body:Buffer.isBuffer(body)?body:JSON.stringify(body)});
  async function register(file,name){
   const r=await post('assets',fs.readFileSync(file),name||path.basename(file));assert.ok(r.ok,await r.clone().text());
   return (await r.json()).asset;
  }
  const video=await register(v),audio=await register(a),alternate=await register(v,'alternate.mp4');
  assert.deepEqual(video.rgbVideoSource,{fps:25,frames:25});
  assert.deepEqual(audio.aafPcmSource,{samples:48000});
  assert.notEqual(alternate.id,video.id);
  const id='aaf-multicut-qa';
  const clip=(id,kind,trackId,asset,start,sourceIn,duration)=>({id,kind,trackId,assetId:asset.id,start:start/25,sourceIn:sourceIn/25,duration:duration/25});
  const project={id,name:id,version:1,width:1280,height:720,fps:25,assets:[video,audio,alternate],
   tracks:[{type:'visual',id:'v'},{type:'audio',id:'a'}],
   clips:[clip('v2','video','v',video,7,8,4),clip('a2','audio','a',audio,9,5,5),
          clip('a1','audio','a',audio,2,1,2),clip('v1','video','v',video,1,2,2)]};
  const route='exchange/aaf/export-offline';
  for(const [change,reason] of [
    [d=>d.clips[0].assetId=alternate.id,'scope'],
    [d=>d.clips[0].start=2/25,'timing'],
    [d=>d.clips[1].volume=.7,'unsupported'],
    [d=>d.clips[0].effects=[{type:'photoGray'}],'unsupported'],
    [d=>d.clips[0].sourceIn=24/25,'timing'],
  ]){
   const draft=structuredClone(project);change(draft);
   const bad=await post(route,{project:draft,acknowledgeOffline:true});
   assert.equal(bad.status,422,await bad.clone().text());assert.equal((await bad.json()).reason,reason);
  }
  const ok=await post('save',project);assert.ok(ok.ok,await ok.clone().text());
  const projects=path.join(root,'projects'),saved=path.join(projects,id+'.cutstudio.json'),before=fs.readFileSync(saved);
  const exports=path.join(root,'exports'),exportsBefore=fs.readdirSync(exports),src=[v,a].map(x=>fs.readFileSync(x));
  const dl=path.join(root,'downloads');fs.mkdirSync(dl);
  const cdp=await p.createCDPSession();await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dl});
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===4);
  const download=async name=>{
   const file=path.join(dl,name);
   for(let i=0;i<120&&!fs.existsSync(file);i++)await wait(50);
   assert.ok(fs.existsSync(file),name);return file;
  };
  await p.click('#aaf-export-open');await p.click('#aaf-export-approved');await p.click('#aaf-export-save');
  const offline=await download('cut-studio-offline-cuts.aaf');
  const parsed=JSON.parse(execFileSync(python,['-I','-B','-c',`
import aaf2, json, sys
with aaf2.open(sys.argv[1], 'r') as f:
 c=list(f.content.compositionmobs())[0]
 def lane(slot):
  s=slot.segment
  return [[type(k).__name__, k.length, getattr(k, 'start', None)] for k in s.components]
 assert len(f.content.mobs)==5 and not list(f.content.essencedata)
 assert all(not list(m.descriptor.locator) for m in f.content.sourcemobs())
 for s in list(c.slots)[:2]:
  cuts=[k for k in s.segment.components if type(k).__name__=='SourceClip']
  assert len({str(k.mob_id) for k in cuts})==1
 print(json.dumps([lane(c.slots[0]),lane(c.slots[1]),c.slots[2].segment.length]))
`,offline],{encoding:'utf8'}));
  assert.deepEqual(parsed,[
   [['Filler',1,null],['SourceClip',2,2],['Filler',4,null],['SourceClip',4,8]],
   [['Filler',3840,null],['SourceClip',3840,1920],['Filler',9600,null],['SourceClip',9600,9600]],14]);
  await p.click('#aaf-export-timing');
  const csv=fs.readFileSync(await download('cut-studio-offline-aaf-timing.csv'),'utf8');
  assert.deepEqual(csv.trim().split('\r\n').slice(1).map(r=>r.split(',').slice(0,10)),[
    ['video','frame','25','1','1','3','2','4','2','25'],
    ['video','frame','25','1','7','11','8','12','4','25'],
    ['audio','sample','48000','1','3840','7680','1920','5760','3840','48000'],
    ['audio','sample','48000','1','17280','26880','9600','19200','9600','48000'],
  ]);
  await p.click('#aaf-export-close');await p.click('#aaf-relink-open');
  await (await p.$('#aaf-relink-file')).uploadFile(offline);
  await p.waitForFunction(()=>document.querySelector('#aaf-relink-video-info').textContent.includes('[2]'));
  assert.match(await p.$eval('#aaf-relink-audio-info',n=>n.textContent),/\[2\].*17280.*9600/);
  assert.equal(await p.$eval('#aaf-relink-apply',n=>n.disabled),true);
  await p.select('#aaf-relink-video',video.id);await p.select('#aaf-relink-audio',audio.id);
  await p.click('#aaf-relink-confirm');await p.click('#aaf-relink-apply');
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='AAF cuts');
  const outId=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
  const draft=JSON.parse(fs.readFileSync(path.join(projects,outId+'.cutstudio.json')));
  assert.notEqual(outId,id);assert.equal(draft.fps,25);
  assert.deepEqual(draft.clips.map(x=>[x.assetId,x.start,x.sourceIn,x.duration]),[
   [video.id,1/25,2/25,2/25],[video.id,7/25,8/25,4/25],
   [audio.id,2/25,1/25,2/25],[audio.id,9/25,5/25,5/25],
  ]);
  assert.deepEqual(fs.readFileSync(saved),before);
  assert.deepEqual([v,a].map(x=>fs.readFileSync(x)),src);
  assert.deepEqual(fs.readdirSync(exports),exportsBefore);
  assert.deepEqual(c.errors,[]);
  console.log('Offline AAF two cuts per source: verified fillers, frame/sample intervals, CSV, approved relink and safe refusals; no timeline media render run.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
