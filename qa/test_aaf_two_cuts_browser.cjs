'use strict';
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const {execFileSync}=require('node:child_process'), {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', python=process.env.CUT_STUDIO_AAF_PYTHON;
const run=args=>execFileSync(ff,['-v','error','-nostdin','-threads','1',...args],{timeout:15000});
const gain=process.env.CUT_STUDIO_QA_AAF_MONO_GAIN==='1';
const trackGain=process.env.CUT_STUDIO_QA_AAF_TRACK_GAIN==='1';
const dissolve=process.env.CUT_STUDIO_QA_AAF_MONO_DISSOLVE==='1';
const multi=process.env.CUT_STUDIO_QA_AAF_DISTINCT_SOURCES==='1';
const wait=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 assert.ok(python);
 const c=await launch(),p=c.page;
 try{
  const root=c.store,v=path.join(root,'multicut-video.mp4'),a=path.join(root,'multicut-audio.wav');
  const v2=path.join(root,'multicut-second-video.mp4'),a2=path.join(root,'multicut-second-audio.wav');
  const makeVideo=(source,target)=>run(['-f','lavfi','-i',source,'-an','-vf','setsar=1','-t','1','-pix_fmt','yuv420p',
    '-field_order','progressive','-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
    '-c:v','libx264','-bsf:v','h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1:video_full_range_flag=0','-threads','1',target]);
  makeVideo('testsrc2=size=160x90:rate=25',v);
  run(['-f','lavfi','-i','sine=f=427:sample_rate=48000','-t','1','-c:a','pcm_s16le',a]);
  if(multi){
   makeVideo('color=yellow:size=160x90:rate=25',v2);
   run(['-f','lavfi','-i','sine=f=703:sample_rate=48000','-t','1','-c:a','pcm_s16le',a2]);
   assert.ok(!fs.readFileSync(v).equals(fs.readFileSync(v2))&&!fs.readFileSync(a).equals(fs.readFileSync(a2)));
  }
  const post=(route,body,name,extra={})=>fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':Buffer.isBuffer(body)?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{}),...extra},
   body:Buffer.isBuffer(body)?body:JSON.stringify(body)});
  async function register(file,name){
   const r=await post('assets',fs.readFileSync(file),name||path.basename(file));assert.ok(r.ok,await r.clone().text());
   return (await r.json()).asset;
  }
  const video=await register(v),audio=await register(a),videoB=multi?await register(v2):video,
        audioB=multi?await register(a2):audio;
  assert.deepEqual(video.rgbVideoSource,{fps:25,frames:25});
  assert.deepEqual(audio.aafPcmSource,{samples:48000});
  if(multi){
   assert.deepEqual(videoB.rgbVideoSource,video.rgbVideoSource);assert.deepEqual(audioB.aafPcmSource,audio.aafPcmSource);
   assert.notEqual(videoB.id,video.id);assert.notEqual(audioB.id,audio.id);
  }
  const id='aaf-multicut-qa';
  const clip=(id,kind,trackId,asset,start,sourceIn,duration)=>({id,kind,trackId,assetId:asset.id,start:start/25,sourceIn:sourceIn/25,duration:duration/25});
  const project={id,name:id,version:1,width:1280,height:720,fps:25,assets:multi?[video,audio,videoB,audioB]:[video,audio],
   tracks:[{type:'visual',id:'v'},{type:'audio',id:'a'}],
   clips:[clip('v2','video','v',videoB,7,8,4),clip('a2','audio','a',audioB,9,5,5),
          clip('a1','audio','a',audio,2,1,2),clip('v1','video','v',video,1,2,2)]};
  if(gain){assert.equal(audio.aafMonoSource,true);project.clips[1].volume=.5;project.clips[2].volume=1.25;}
  if(trackGain){assert.ok(audio.aafMonoSource);project.tracks[1].audioGainDb=-2;}
  if(dissolve){
   assert.ok(!gain&&!trackGain&&audio.aafMonoSource);
   project.clips[1].start=5/25;project.clips[2].duration=5/25;
   project.clips[1].audioCrossfade={fromId:'a1',kind:'gain',duration:2/25};
  }
  const route='exchange/aaf/export-offline';
  for(const [change,reason] of [
    [d=>{d.tracks.push({type:'visual',id:'v-other'});d.clips[0].trackId='v-other';},'scope'],
    [d=>d.clips[0].start=2/25,'timing'],
    [d=>d.clips[1].volume=.7654321,'unsupported'],
    [d=>d.clips[0].effects=[{type:'photoGray'}],'unsupported'],
    [d=>d.clips[0].sourceIn=24/25,'timing'],
  ]){
   const draft=structuredClone(project);change(draft);
   const bad=await post(route,{project:draft,acknowledgeOffline:true});
   assert.equal(bad.status,422,await bad.clone().text());assert.equal((await bad.json()).reason,reason);
  }
  if(gain||trackGain||dissolve){
   const stereoFile=path.join(root,'stereo.wav');
   run(['-f','lavfi','-i','sine=f=523:sample_rate=48000','-t','1','-ac','2','-c:a','pcm_s16le',stereoFile]);
   const stereo=await register(stereoFile);assert.equal(stereo.aafMonoSource,undefined);
   const stereoProject={...project,assets:[...project.assets,stereo],
    clips:project.clips.map(x=>x.kind==='audio'?{...x,assetId:stereo.id}:x)};
   const refused=await post(route,{project:stereoProject,acknowledgeOffline:true});
   assert.equal(refused.status,422);assert.equal((await refused.json()).reason,'unsupported');
   if(dissolve){
    for(const patch of [{kind:'power'},{duration:3/25},{fromId:'v1'}]){
     const draft=structuredClone(project);Object.assign(draft.clips[1].audioCrossfade,patch);
     const invalid=await post(route,{project:draft,acknowledgeOffline:true});
     assert.equal(invalid.status,422);
    }
   }
   for(const [db,volume] of [[-2,.750001],[12,2]]){
    const trackProject=structuredClone(project);
    trackProject.tracks[1].audioGainDb=db;trackProject.clips[1].volume=volume;
    const rejected=await post(route,{project:trackProject,acknowledgeOffline:true});
    assert.equal(rejected.status,422);assert.equal((await rejected.json()).reason,'unsupported');
   }
  }
  const ok=await post('save',project);assert.ok(ok.ok,await ok.clone().text());
  const projects=path.join(root,'projects'),saved=path.join(projects,id+'.cutstudio.json'),before=fs.readFileSync(saved);
  const exports=path.join(root,'exports'),exportsBefore=fs.readdirSync(exports),inputs=multi?[v,a,v2,a2]:[v,a],src=inputs.map(x=>fs.readFileSync(x));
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
 count=int(sys.argv[2])
 gain=sys.argv[3] in ('gain','stack')
 track_gain=sys.argv[3] in ('track','stack')
 if track_gain:
  k=c.slots[1].segment
  assert type(k).__name__=='OperationGroup' and str(k.operation.auid)=='9d2ea894-0968-11d3-8a38-0050040ef7d2'
  assert k.media_kind=='Sound' and k.length==26880 and len(k.parameters)==len(k.segments)==1
  assert type(k.segments[0]).__name__=='Sequence' and k.segments[0].length==k.length
  p=next(iter(k.parameters))
  assert type(p).__name__=='ConstantValue' and str(p.parameterdef.auid)=='e4962321-2267-11d3-8a4c-0050040ef7d2'
  assert str(p.parameterdef.typedef.auid)=='03010100-0000-0000-060e-2b3401040101'
  assert (p.value.numerator,p.value.denominator)==(99291,125000)
 def seq(slot): return slot.segment if type(slot.segment).__name__=='Sequence' else slot.segment.segments[0]
 def lane(slot):
  s=seq(slot)
  rows=[]
  for k in s.components:
   if type(k).__name__=='OperationGroup':
    assert gain and str(k.operation.auid)=='9d2ea894-0968-11d3-8a38-0050040ef7d2'
    assert len(k.parameters)==len(k.segments)==1
    p=next(iter(k.parameters))
    assert type(p).__name__=='ConstantValue'
    assert str(p.parameterdef.auid)=='e4962321-2267-11d3-8a4c-0050040ef7d2'
    assert str(p.parameterdef.typedef.auid)=='03010100-0000-0000-060e-2b3401040101'
    assert k.length==k.segments[0].length
    if track_gain:
     from fractions import Fraction
     assert p.value * Fraction(99291,125000) in (Fraction(99291,100000),Fraction(99291,250000))
    rows.append([type(k).__name__,k.length,k.segments[0].start,p.value.numerator,p.value.denominator])
   elif type(k).__name__=='Transition':
    assert sys.argv[3]=='dissolve' and k.media_kind=='Sound'
    g=k['OperationGroup'].value
    assert str(g.operation.auid)=='0c3bea41-fc05-11d2-8a29-0050040ef7d2' and g.operation.number_inputs==2
    assert str(next(iter(g.operation.parameters)).auid)=='e4962320-2267-11d3-8a4c-0050040ef7d2'
    assert len(g.parameters)==len(g.segments)==0 and g.length==k.length
    rows.append(['Transition',k.length,k.cutpoint])
   else: rows.append([type(k).__name__,k.length,getattr(k,'start',None)])
  return rows
 assert len(f.content.mobs)==1+4*count and not list(f.content.essencedata)
 assert all(not list(m.descriptor.locator) for m in f.content.sourcemobs())
 for s in list(c.slots)[:2]:
  cuts=[(k if type(k).__name__=='SourceClip' else k.segments[0]) for k in seq(s).components
         if type(k).__name__ in ('SourceClip','OperationGroup')]
  assert len({str(k.mob_id) for k in cuts})==count
 print(json.dumps([lane(c.slots[0]),lane(c.slots[1]),c.slots[2].segment.length]))
`,offline,multi?'2':'1',dissolve?'dissolve':gain&&trackGain?'stack':gain?'gain':trackGain?'track':'flat'],{encoding:'utf8'}));
  assert.deepEqual(parsed,[
   [['Filler',1,null],['SourceClip',2,2],['Filler',4,null],['SourceClip',4,8]],
   dissolve?[['Filler',3840,null],['SourceClip',9600,1920],['Transition',3840,1920],['SourceClip',9600,9600]]:
   [['Filler',3840,null],(gain?['OperationGroup',3840,1920,5,4]:['SourceClip',3840,1920]),['Filler',9600,null],(gain?['OperationGroup',9600,9600,1,2]:['SourceClip',9600,9600])],dissolve?11:14]);
  await p.click('#aaf-export-timing');
  const csv=fs.readFileSync(await download('cut-studio-offline-aaf-timing.csv'),'utf8');
  assert.deepEqual(csv.trim().split('\r\n').slice(1).map(r=>r.split(',').slice(0,10)),[
    ['video','frame','25','1','1','3','2','4','2','25'],
    ['video','frame','25','1','7','11','8','12','4','25'],
    dissolve?['audio','sample','48000','1','3840','13440','1920','11520','9600','48000']:
      ['audio','sample','48000','1','3840','7680','1920','5760','3840','48000'],
    dissolve?['audio','sample','48000','1','9600','19200','9600','19200','9600','48000']:
      ['audio','sample','48000','1','17280','26880','9600','19200','9600','48000'],
  ]);
  if(dissolve){
   assert.match(csv,/linear_dissolve_samples/);
   assert.deepEqual(csv.trim().split('\r\n').slice(-2).map(row=>row.split(',').at(-1)),['','3840']);
  }
  if(gain){
   assert.match(csv,/linear_gain_ppm/);
   assert.deepEqual(csv.trim().split('\r\n').slice(-2).map(row=>row.split(',').at(trackGain?-2:-1)),['1250000','500000']);
  }
  if(trackGain){
   assert.match(csv,/track_gain_ppm/);
   assert.deepEqual(csv.trim().split('\r\n').slice(-2).map(row=>row.split(',').at(-1)),['794328','794328']);
  }
  if(multi&&!gain&&!trackGain){
   assert.deepEqual(csv.trim().split('\r\n').map(row=>row.split(',').at(dissolve?-2:-1)),
      ['source_key','video-1','video-2','audio-1','audio-2']);
   const raw=fs.readFileSync(offline);
   const checked=await post('exchange/aaf/relink-check',raw);
   assert.ok(checked.ok,await checked.clone().text());const report=await checked.json();
   assert.deepEqual(report.tracks.video.sources,[{key:'video-1',sourceTotal:25},{key:'video-2',sourceTotal:25}]);
   assert.deepEqual(report.tracks.audio.cuts.map(c=>c.sourceKey),['audio-1','audio-2']);
   // Same-length sources may be explicitly swapped, but never auto-matched or reused for both.
   const sourceMap={'video-1':videoB.id,'video-2':video.id,'audio-1':audio.id,'audio-2':audioB.id};
   async function plan(mapping){
    return post('exchange/aaf/relink-plan',raw,null,{'X-AAF-Approve':'1','X-AAF-Revision':report.revision,
      'X-AAF-Size':'1280x720','X-AAF-Sources':JSON.stringify(mapping)});
   }
   const swapped=await plan(sourceMap);assert.ok(swapped.ok,await swapped.clone().text());
   assert.deepEqual((await swapped.json()).project.clips.slice(0,2).map(x=>x.assetId),[videoB.id,video.id]);
   const duplicate=await plan({...sourceMap,'video-2':videoB.id});
   assert.equal(duplicate.status,422);assert.equal((await duplicate.json()).reason,'selection');
   const wrongKind=await plan({...sourceMap,'video-2':audioB.id,'audio-2':video.id});
   assert.equal(wrongKind.status,422);assert.equal((await wrongKind.json()).reason,'video');
  }
  await p.$eval("#aaf-export-close",n=>n.focus());await p.keyboard.press("Enter");
  await p.waitForFunction(()=>!document.querySelector("#aaf-export-dialog").open);
  await p.$eval("#aaf-relink-open",n=>n.focus());await p.keyboard.press("Enter");
  await p.waitForSelector("#aaf-relink-dialog[open]");
  const review=p.waitForResponse(r=>r.request().method()==="POST"&&new URL(r.url()).pathname==="/api/exchange/aaf/relink-check");
  await (await p.$('#aaf-relink-file')).uploadFile(offline);
  const checkedReview=await review;assert.ok(checkedReview.ok(),await checkedReview.text());
  await p.waitForFunction(()=>document.querySelector('#aaf-relink-video-info').textContent.includes('[2]'));
  assert.match(await p.$eval('#aaf-relink-audio-info',n=>n.textContent),dissolve?/\[2\].*9600.*선형 오디오 전환 3840/:/\[2\].*17280.*9600/);
  if(gain)assert.match(await p.$eval('#aaf-relink-audio-info',n=>n.textContent),/×1.25.*×0.5/);
  if(trackGain)assert.match(await p.$eval('#aaf-relink-audio-info',n=>n.textContent),/트랙 음량 ×0.794328/);
  assert.equal(await p.$eval('#aaf-relink-apply',n=>n.disabled),true);
  await p.select('#aaf-relink-video',video.id);await p.select('#aaf-relink-audio',audio.id);
  if(multi){
   await p.select('#aaf-relink-video-2',video.id);
   await p.select('#aaf-relink-audio-2',audioB.id);
   await p.click('#aaf-relink-confirm');
   assert.equal(await p.$eval('#aaf-relink-apply',n=>n.disabled),true);
   await p.select('#aaf-relink-video-2',videoB.id);
   assert.equal(await p.$eval('#aaf-relink-confirm',n=>n.checked),false);
  }
  await p.click('#aaf-relink-confirm');await p.click('#aaf-relink-apply');
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='AAF cuts');
  const outId=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
  const draft=JSON.parse(fs.readFileSync(path.join(projects,outId+'.cutstudio.json')));
  assert.notEqual(outId,id);assert.equal(draft.fps,25);
  assert.deepEqual(draft.clips.map(x=>[x.assetId,x.start,x.sourceIn,x.duration]),[
   [video.id,1/25,2/25,2/25],[videoB.id,7/25,8/25,4/25],
   [audio.id,2/25,1/25,dissolve?5/25:2/25],[audioB.id,dissolve?5/25:9/25,5/25,5/25],
  ]);
  if(gain||trackGain||dissolve){
   if(dissolve)assert.deepEqual(draft.clips[3].audioCrossfade,{fromId:draft.clips[2].id,kind:'gain',duration:.08});
   assert.deepEqual(draft.clips.map(x=>x.volume),gain?[1,1,1.25,.5]:[1,1,1,1]);
   assert.equal(draft.tracks[1].audioGainDb,trackGain?-2:undefined);
   async function pcm(proj){
    const res=await post('render',{...proj,exportFormat:'wavPcm24'});
    assert.equal(res.status,202,await res.clone().text());
    const {id}=await res.json();
    for(let j=0;j<90;j++){
     const task=await (await fetch(c.info+'api/render/'+id)).json();
     if(task.state==='complete')return run(['-i',path.join(exports,task.filename),'-f','s24le','-']);
     assert.notEqual(task.state,'failed',JSON.stringify(task));await wait(75);
    } throw Error('audio export timeout');
   }
   const original=await pcm(project),relinked=await pcm(draft);
   assert.deepEqual(relinked,original);assert.equal(relinked.length,(dissolve?21120:26880)*6);
   if(dissolve){
    const mono=run(['-i',a,'-f','s16le','-']);
    const incoming=multi?run(['-i',a2,'-f','s16le','-']):mono;
    const stereoWeight=Math.SQRT1_2/.97;
    for(let n=9600;n<13440;n++){
     const t=(n-9600)/3840;
     const A=mono.readInt16LE((1920+n-3840)*2),B=incoming.readInt16LE((9600+n-9600)*2);
     const expected=(A*(1-t)+B*t)*256*stereoWeight;
     for(let ch=0;ch<2;ch++)assert.ok(Math.abs(relinked.readIntLE(n*6+ch*3,3)-expected)<3);
    }
   }else{
   const unity=structuredClone(project);for(const x of unity.clips)x.volume=1;delete unity.tracks[1].audioGainDb;
   const ref=await pcm(unity);
   for(const [begin,end,mul] of [[3840,7680,(trackGain ? .794328 : 1)*(gain?1.25:1)],[17280,26880,(trackGain ? .794328 : 1)*(gain ? .5 : 1)]]){
    assert.ok(relinked.subarray(begin*6,end*6).some(x=>x!==0));
    for(let k=begin*6;k<end*6;k+=3)assert.ok(Math.abs(relinked.readIntLE(k,3)-ref.readIntLE(k,3)*mul)<2);
   }
   }
  }
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===4&&document.querySelector('#project-name').value==='AAF cuts');
  assert.equal(await p.evaluate(()=>localStorage.getItem('cutStudioLast')),outId);
  assert.deepEqual(fs.readFileSync(saved),before);
  assert.deepEqual(inputs.map(x=>fs.readFileSync(x)),src);
  if(!gain&&!trackGain&&!dissolve)assert.deepEqual(fs.readdirSync(exports),exportsBefore);
  assert.deepEqual(c.errors,[]);
  console.log('Offline AAF '+(multi?'distinct sources':'same sources')+': verified fillers, frame/sample intervals, CSV, approved relink and safe refusals.'+(dissolve?' Linear dissolve verified independently and sample-identical after relink.':gain||trackGain?' Both gain cuts are sample-identical after relink and match independent gain ratios.':' No timeline media render run.'));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
