// Mac: CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_OTIO_PYTHON=/tmp/qa/bin/python node qa/test_otio_export_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
(async()=>{
 const parser=process.env.CUT_STUDIO_OTIO_PYTHON;
 if(!parser)throw Error('Set CUT_STUDIO_OTIO_PYTHON to an isolated official OpenTimelineIO 0.18.1 interpreter');
 const c=await launch(),p=c.page;
 try{
  let accepted=false,dialogs=0;
  p.removeAllListeners('dialog');
  p.on('dialog',d=>{assert.match(d.message(),/원본 파일 경로|original file paths/);dialogs++;
   void (accepted?d.accept():d.dismiss());});
  const post=async(route,data,name)=>fetch(c.info+route,{method:'POST',
    headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',
    ...(name?{'X-Filename':name}:{})},body:name?data:JSON.stringify(data)});
  const source=async(color,audio=false)=>{
   const f=path.join(c.store,color+'.mp4');
   execFileSync(ff,['-v','error','-f','lavfi','-i','color='+color+':s=1280x720:r=24:d=2',
     ...(audio?['-f','lavfi','-i','sine=frequency=401:duration=2']:[]),
     '-t','2','-pix_fmt','yuv420p','-c:v','libx264','-threads','1',f]);
   const r=await post('api/assets',fs.readFileSync(f),color+'.mp4');
   assert.ok(r.ok,await r.clone().text());return (await r.json()).asset;
  };
  const red=await source('red'),blue=await source('blue'),audible=await source('green',true);
  const id='otio-test',project={version:1,id,name:id,width:1280,height:720,fps:24,
    tracks:[{id:'v',type:'visual',name:'Main'}],assets:[red,blue],
    clips:[{id:'a',trackId:'v',assetId:red.id,kind:'video',start:3/24,duration:8/24,sourceIn:4/24},
           {id:'b',trackId:'v',assetId:blue.id,kind:'video',start:17/24,duration:12/24,sourceIn:6/24}]};
  const r=await post('api/save',project);assert.ok(r.ok,await r.clone().text());
  const disk=path.join(c.store,'projects',id+'.cutstudio.json'),orig=fs.readFileSync(disk);
  const check=await post('api/exchange/preflight',{format:'otio',project});assert.equal(check.status,200);
  const review=await check.json();
  assert.equal(review.status,'review');assert.deepEqual(review.warnings,[{code:'local-media-paths',count:1}]);
  for(const bad of [
   {...project,clips:[project.clips[0],{...project.clips[1],brightness:.20}]},
   {...project,clips:[project.clips[0],{...project.clips[1],start:8/24}]},
   {...project,assets:[red,audible],clips:[project.clips[0],{...project.clips[1],assetId:audible.id}]},
   {...project,markers:[{id:'a',name:'Marker',time:0}]},
  ]){
   const reply=await post('api/exchange/otio/export',bad);assert.equal(reply.status,400,await reply.clone().text());
   assert.ok(!('otio' in await reply.json()));
  }
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
  const dl=path.join(c.store,'dl');fs.mkdirSync(dl);
  const cdp=await p.createCDPSession();await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dl});
  const click=async()=>{await p.click('#exchange-menu summary');await p.click('[data-action=export-otio]');};
  async function wait(check){for(let i=0;i<120;i++){const hit=check();if(hit)return hit;await new Promise(r=>setTimeout(r,60));}throw Error('Export dialog/download timeout');}
  await click();await wait(()=>dialogs===1);assert.deepEqual(fs.readdirSync(dl),[]);
  accepted=true;await click();
  const file=path.join(dl,await wait(()=>fs.readdirSync(dl).find(f=>f.endsWith('.otio'))));
  const parsed=JSON.parse(execFileSync(parser,['-c',`
import json,sys,opentimelineio as otio
s=otio.adapters.read_from_file(sys.argv[1])
v=s.tracks[0]
def frames(t): return int(t.to_frames(24))
print(json.dumps(dict(version=otio.__version__,timeline=s.name,track=v.kind,n=len(s.tracks),
 spans=[[type(i).__name__,frames(i.range_in_parent().start_time),frames(i.duration()),
         frames(i.trimmed_range().start_time)] for i in v],
 urls=[i.media_reference.target_url for i in v if isinstance(i,otio.schema.Clip)])))
`,file],{encoding:'utf8'}));
  assert.equal(parsed.version,'0.18.1');assert.equal(parsed.timeline,id);assert.equal(parsed.n,1);assert.equal(parsed.track,'Video');
  assert.deepEqual(parsed.spans,[['Gap',0,3,0],['Clip',3,8,4],['Gap',11,6,0],['Clip',17,12,6]]);
  assert.equal(parsed.urls.length,2);
  assert.ok(parsed.urls.every(u=>u.startsWith('file://')&&decodeURIComponent(u).includes(c.store+'/media/')));
  const request={otio:fs.readFileSync(file,'utf8'),fps:24,width:1280,height:720,assetIds:[red.id,blue.id]};
  const projects=()=>fs.readdirSync(path.dirname(disk)).sort();
  const before=projects();
  const inspect=body=>post('api/exchange/otio/import-preview',body);
  const successful=await inspect(request);assert.equal(successful.status,200,await successful.clone().text());
  const plan=await successful.json();
  assert.deepEqual([plan.cuts,plan.gaps,plan.frames],[2,2,29]);
  const rejectEdit=async mutate=>{
   const otio=JSON.parse(request.otio);mutate(otio,otio.tracks.children[0].children);
   const r=await inspect({...request,otio:JSON.stringify(otio)});
   assert.equal(r.status,400,await r.clone().text());
   assert.ok(!('project' in await r.json()));
  };
  for(const url of ['https://does-not-resolve.invalid/test.mp4','file:///etc/passwd','file:///tmp/not-a-project-source.mp4'])
   await rejectEdit((_,cuts)=>cuts[1].media_references.DEFAULT_MEDIA.target_url=url);
  await rejectEdit((_,cuts)=>cuts[1].effects=[{OTIO_SCHEMA:'LinearTimeWarp.1'}]);
  await rejectEdit((_,cuts)=>cuts[1].markers=[{OTIO_SCHEMA:'Marker.2'}]);
  await rejectEdit((_,cuts)=>cuts[1].source_range.start_time.value=3.1);
  await rejectEdit((_,cuts)=>cuts[3].source_range.start_time.value=2000);
  await rejectEdit((_,cuts)=>cuts.push(cuts[0]));
  await rejectEdit((t)=>t.tracks.children.push(t.tracks.children[0]));
  const partial=await inspect({...request,assetIds:[red.id]});assert.equal(partial.status,400,await partial.clone().text());
  const wrongFps=await inspect({...request,fps:30});assert.equal(wrongFps.status,400,await wrongFps.clone().text());
  assert.deepEqual(projects(),before);

  let importing=false,importDialogs=0;
  p.removeAllListeners('dialog');
  p.on('dialog',d=>{assert.match(d.message(),/덮어쓰지 않아요|will not be overwritten/);
   assert.match(d.message(),/2 \/ 2 \/ 29/);importDialogs++;void (importing?d.accept():d.dismiss());});
  const choose=async()=>{
    await p.click('#exchange-menu summary');
    const [chooser]=await Promise.all([p.waitForFileChooser(),p.click('[data-action=import-otio]')]);
    await chooser.accept([file]);
  };
  await choose();await wait(()=>importDialogs===1);
  assert.deepEqual(projects(),before);
  importing=true;await choose();
  const imported=path.join(path.dirname(disk),await wait(()=>projects().find(f=>!before.includes(f))));
  const saved=JSON.parse(fs.readFileSync(imported,'utf8'));
  assert.notEqual(saved.id,id);assert.equal(saved.fps,24);
  assert.deepEqual(saved.clips.map(x=>[x.assetId,x.start*24,x.duration*24,x.sourceIn*24]),
   [[red.id,3,8,4],[blue.id,17,12,6]]);
  await p.waitForFunction(id=>localStorage.getItem('cutStudioLast')===id,{},saved.id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
  // Independent inbound case: author a different layout using only the official
  // writer's object model; no structures copied from the Cut Studio download.
  const officialFile=path.join(dl,'official-writer.otio');
  execFileSync(parser,['-c',`
import sys
import opentimelineio as otio
s=otio.schema
t=otio.opentime
def tr(start,length): return t.TimeRange(t.RationalTime(start,24),t.RationalTime(length,24))
timeline=s.Timeline(name='Official writer')
track=s.Track(name='Writer video',kind=s.TrackKind.Video)
timeline.tracks.append(track)
track.append(s.Clip(name='Second source first',media_reference=s.ExternalReference(target_url=sys.argv[2]),
                    source_range=tr(2,5)))
track.append(s.Gap(source_range=tr(0,4)))
track.append(s.Clip(name='First source second',media_reference=s.ExternalReference(target_url=sys.argv[3],
                    available_range=tr(0,48)),source_range=tr(14,7)))
otio.adapters.write_to_file(timeline,sys.argv[1])
`,officialFile,parsed.urls[1],parsed.urls[0]]);
  const official=await inspect({...request,otio:fs.readFileSync(officialFile,'utf8')});
  assert.equal(official.status,200,await official.clone().text());
  const authored=await official.json();
  assert.deepEqual([authored.cuts,authored.gaps,authored.frames],[2,1,16]);
  assert.deepEqual(authored.project.clips.map(x=>[x.assetId,x.start*24,x.duration*24,x.sourceIn*24]),
   [[blue.id,0,5,2],[red.id,9,7,14]]);

  assert.deepEqual(fs.readFileSync(disk),orig);
  assert.deepEqual(c.errors,[]);
  console.log('OTIO 0.18.1 parsed actual Chrome download; guarded import cancels without saving, reopens exact source/sequence frames; independent official-writer timeline and atomic rejection passed');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
