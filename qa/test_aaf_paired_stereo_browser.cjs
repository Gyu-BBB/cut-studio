'use strict';
const {launch}=require('./test_audio_meter_browser.cjs'),assert=require('node:assert/strict'),
 fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.CUT_STUDIO_AAF_PYTHON;
const multi=process.env.CUT_STUDIO_QA_AAF_MULTI_STEREO==='1';
const gain=process.env.CUT_STUDIO_QA_AAF_STEREO_GAIN==='1';
const clipGain=process.env.CUT_STUDIO_QA_AAF_STEREO_CLIP_GAIN==='1';
const dissolve=process.env.CUT_STUDIO_QA_AAF_STEREO_DISSOLVE==='1';
const pcm24=process.env.CUT_STUDIO_QA_AAF_STEREO_PCM24==='1';
const wait=ms=>new Promise(r=>setTimeout(r,ms));
const run=args=>execFileSync(ff,['-v','error','-nostdin','-threads','1',...args],{timeout:15000});
(async()=>{
 assert.ok(py);
 const c=await launch(),p=c.page;
 await p.setViewport({width:1480,height:1200});
 try{
  const files=['picture.mp4','stereo.wav','mono.wav',...(multi?['stereo-alt.wav','stereo-extra.wav']:[])].map(n=>path.join(c.store,n));
  run(['-f','lavfi','-i','testsrc2=size=160x90:rate=25','-an','-t','1','-pix_fmt','yuv420p',
    '-field_order','progressive','-color_range','tv','-colorspace','bt709','-color_primaries','bt709',
    '-color_trc','bt709','-c:v','libx264','-bsf:v','h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1:video_full_range_flag=0',files[0]]);
  run(['-f','lavfi','-i','aevalsrc=0.12*sin(2*PI*491*t)|0.27*sin(2*PI*823*t):s=48000:d=1','-c:a',pcm24?'pcm_s24le':'pcm_s16le',files[1]]);
  run(['-f','lavfi','-i','sine=frequency=613:sample_rate=48000:duration=1','-c:a','pcm_s16le',files[2]]);
  if(multi){
   for(const [index,file] of files.slice(3).entries())run(['-f','lavfi','-i',
    `aevalsrc=0.21*sin(2*PI*${811+index*100}*t)|0.05*sin(2*PI*${512+index*100}*t):s=48000:d=1`,
    '-c:a','pcm_s16le',file]);
  }
  const originals=files.map(f=>fs.readFileSync(f)),post=(route,body,name,extra={})=>fetch(c.info+'api/'+route,
   {method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':Buffer.isBuffer(body)?
    'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{}),...extra},
    body:Buffer.isBuffer(body)?body:JSON.stringify(body)});
  const [video,stereo,mono,alternate,extra]=await Promise.all(originals.map(async (b,i)=>{
   const r=await post('assets',b,path.basename(files[i]));assert.equal(r.status,201,await r.clone().text());return (await r.json()).asset;
  }));
  assert.ok(stereo.aafStereoSource&&!stereo.aafMonoSource&&mono.aafMonoSource&&!mono.aafStereoSource);
  assert.deepEqual(stereo.aafStereoPcmSource,{samples:48000,bits:pcm24?24:16});
  if(multi)assert.deepEqual(alternate.aafStereoPcmSource,{samples:48000,bits:16});
  const id='paired-stereo-test',project={id,name:id,version:1,width:1280,height:720,fps:25,assets:[video,stereo,mono,...(multi?[alternate,extra]:[])],
   tracks:[{id:'v',type:'visual'},{id:'a',type:'audio'}],clips:[
    {id:'p',kind:'video',trackId:'v',assetId:video.id,start:0,sourceIn:0,duration:10/25},
    {id:'s1',kind:'audio',trackId:'a',assetId:stereo.id,start:2/25,sourceIn:1/25,duration:2/25},
    {id:'s2',kind:'audio',trackId:'a',assetId:stereo.id,start:6/25,sourceIn:7/25,duration:4/25}
   ]};
  if(gain)project.tracks[1].audioGainDb=-2;
  if(multi){
   project.clips[2].assetId=alternate.id;
   if(!dissolve)project.clips.push({id:'s3',kind:'audio',trackId:'a',assetId:stereo.id,start:12/25,sourceIn:13/25,duration:3/25},
                      {id:'s4',kind:'audio',trackId:'a',assetId:alternate.id,start:20/25,sourceIn:9/25,duration:4/25});
  }
  if(dissolve){
   assert.ok(!gain&&!clipGain);
   project.clips[1].duration=5/25;
   project.clips[2].start=5/25;
   project.clips[2].audioCrossfade={fromId:'s1',duration:2/25,kind:'gain'};
   for(const issue of ['curve','gain','span']){
    const unsupported=structuredClone(project);
    if(issue==='curve')unsupported.clips[2].audioCrossfade.kind='power';
    if(issue==='gain')unsupported.clips[1].volume=.5;
    if(issue==='span')unsupported.clips[2].audioCrossfade.duration=.04;
    const r=await post('exchange/aaf/export-offline',{project:unsupported,acknowledgeOffline:true,pairedStereo:true});
    assert.equal(r.status,422);
   }
  }
  if(clipGain){
   project.clips[1].volume=.5;project.clips[2].volume=1.25;
   if(multi)project.clips[3].volume=0;
  }
  if(clipGain&&gain){
   const imprecise=structuredClone(project);imprecise.clips[1].volume=.750001;
   const r=await post('exchange/aaf/export-offline',{project:imprecise,acknowledgeOffline:true,pairedStereo:true});
   assert.equal(r.status,422);assert.equal((await r.json()).reason,'unsupported');
  }
  for(const draft of [structuredClone(project),structuredClone(project),structuredClone(project)].map((p,i)=>{
   if(i===0)p.clips[1].assetId=mono.id;
   if(i===1)p.clips[1].audioFadeIn=.04;
   if(i===2){if(multi&&!dissolve)p.clips[3].assetId=extra.id;else p.clips[2].start=3/25;}
   return p;
  })){
   const r=await post('exchange/aaf/export-offline',{project:draft,acknowledgeOffline:true,pairedStereo:true});
   assert.equal(r.status,422);assert.ok(['pairedStereo','unsupported','audio','timing','scope'].includes((await r.json()).reason));
  }
  assert.equal((await post('save',project)).status,200);
  const saved=path.join(c.store,'projects',id+'.cutstudio.json'),before=fs.readFileSync(saved);
  const dl=path.join(c.store,'downloads');fs.mkdirSync(dl);
  const cdp=await p.createCDPSession();await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dl});
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction((count)=>document.querySelectorAll('.tl-clip').length===count,{},project.clips.length);
  const download=async name=>{
   const f=path.join(dl,name);
   for(let i=0;i<100&&!fs.existsSync(f);i++)await wait(60);
   assert.ok(fs.existsSync(f),name);return f;
  };
  await p.click('#aaf-export-open');
  await p.waitForSelector('#aaf-export-dialog[open]',{timeout:5000});
  await p.click('#aaf-export-stereo-label');
  assert.equal(await p.$eval('#aaf-export-stereo',x=>x.checked),true);
  await p.click('#aaf-export-approved');await p.click('#aaf-export-save');
  const file=await download('cut-studio-offline-cuts.aaf');
  const independent=JSON.parse(execFileSync(py,['-I','-B','-c',`
import aaf2,json,sys
with aaf2.open(sys.argv[1],'r') as f:
 multi=sys.argv[2]=='multi'
 gain=sys.argv[3]=='gain'
 clip_gain=sys.argv[4]=='clipgain'
 dissolve=sys.argv[5]=='dissolve'
 pcm24=sys.argv[6]=='pcm24'
 assert len(f.content.mobs)==(7 if multi else 5) and not list(f.content.essencedata)
 m=next(f.content.compositionmobs()); assert len(m.slots)==4
 report=[]
 for channel in (1,2):
  t=m.slots[channel]; assert t['PhysicalTrackNumber'].value==channel and t.edit_rate==48000
  sequence=t.segment
  if gain:
   assert type(sequence).__name__=='OperationGroup' and sequence.media_kind=='Sound'
   assert str(sequence.operation.auid)=='9d2ea894-0968-11d3-8a38-0050040ef7d2'
   assert sequence.operation.number_inputs==1 and len(sequence.parameters)==len(sequence.segments)==1
   p=next(iter(sequence.parameters))
   assert type(p).__name__=='ConstantValue' and str(p.parameterdef.auid)=='e4962321-2267-11d3-8a4c-0050040ef7d2'
   assert str(p.parameterdef.typedef.auid)=='03010100-0000-0000-060e-2b3401040101'
   assert (p.value.numerator,p.value.denominator)==(99291,125000)
   assert sequence.length==sequence.segments[0].length
   sequence=sequence.segments[0]
  assert type(sequence).__name__=='Sequence'
  row=[]; pos=0
  for step in sequence.components:
   if type(step).__name__=='Filler':row.append(['gap',pos,step.length])
   elif type(step).__name__=='Transition':
    assert dissolve and step.media_kind=='Sound' and step.length==3840 and step.cutpoint==1920
    g=step['OperationGroup'].value
    assert str(g.operation.auid)=='0c3bea41-fc05-11d2-8a29-0050040ef7d2' and g.operation.number_inputs==2
    assert str(next(iter(g.operation.parameters)).auid)=='e4962320-2267-11d3-8a4c-0050040ef7d2'
    assert len(g.parameters)==len(g.segments)==0 and g.length==step.length
    pos-=step.length
    row.append(['fade',pos,step.length,step.cutpoint]);continue
   else:
    length=step.length; factor=None
    if type(step).__name__=='OperationGroup':
     assert clip_gain and str(step.operation.auid)=='9d2ea894-0968-11d3-8a38-0050040ef7d2'
     assert len(step.parameters)==len(step.segments)==1 and step.operation.number_inputs==1
     param=next(iter(step.parameters))
     assert type(param).__name__=='ConstantValue' and str(param.parameterdef.auid)=='e4962321-2267-11d3-8a4c-0050040ef7d2'
     assert str(param.parameterdef.typedef.auid)=='03010100-0000-0000-060e-2b3401040101'
     factor=[param.value.numerator,param.value.denominator]
     step=step.segments[0]
    assert step.length==length and type(step).__name__=='SourceClip'
    if clip_gain:assert factor=={3840:[1,2],11520:[5,4],23040:[0,1]}.get(pos)
    assert step.slot_id==channel and step.get('ChannelIDs',allkeys=False) is None
    slot=step.mob.slots[channel-1]
    assert slot['PhysicalTrackNumber'].value==channel
    ref=slot.segment
    src=ref.mob
    assert ref.slot_id==channel and src.slots[channel-1]['PhysicalTrackNumber'].value==channel
    d=src.descriptor
    assert type(d).__name__=='MultipleDescriptor' and not list(d.locator) and len(d['FileDescriptors'])==2
    pcm=d['FileDescriptors'][channel-1]
    assert type(pcm).__name__=='PCMDescriptor' and not list(pcm.locator)
    bits=24 if pcm24 and (not multi or pos in (3840,23040)) else 16
    assert (pcm['LinkedSlotID'].value,pcm['Channels'].value,pcm['QuantizationBits'].value,pcm.length)==(channel,1,bits,48000)
    assert pcm['BlockAlign'].value==bits//8 and pcm['AverageBPS'].value==48000*(bits//8)
    row.append(['cut',pos,step.length,step.start,str(src.mob_id)])
   pos+=step.length
  assert pos==sequence.length==(17280 if dissolve else 46080 if multi else 19200)
  report.append(row)
 print(json.dumps(report))
`,file,multi?'multi':'single',gain?'gain':'unity',clipGain?'clipgain':'flat',dissolve?'dissolve':'cuts',pcm24?'pcm24':'pcm16'],{encoding:'utf8'}));
  assert.deepEqual(independent[0],independent[1]);
  if(dissolve)assert.deepEqual(independent[0].map(x=>x.slice(0,4)),
   [['gap',0,3840],['cut',3840,9600,1920],['fade',9600,3840,1920],['cut',9600,7680,13440]]);
  else assert.deepEqual(independent[0].map(x=>x.slice(0,4)),[['gap',0,3840],['cut',3840,3840,1920],['gap',7680,3840],['cut',11520,7680,13440],
   ...(multi?[['gap',19200,3840],['cut',23040,5760,24960],['gap',28800,9600],['cut',38400,7680,17280]]:[])]);
  if(multi){
   const ids=independent[0].filter(x=>x[0]==='cut').map(x=>x.at(-1));
   assert.notEqual(ids[0],ids[1]);if(!dissolve){assert.equal(ids[0],ids[2]);assert.equal(ids[1],ids[3]);}
  }
  await p.click('#aaf-export-timing');
  const csv=fs.readFileSync(await download('cut-studio-offline-aaf-timing.csv'),'utf8');
  const table=csv.trim().split('\r\n').map(row=>row.split(',')),head=table.shift();
  const lane=table.filter(row=>row[0]==='audio'),count=multi&&!dissolve?4:2;
  const column=name=>{
   const i=head.indexOf(name);assert.notEqual(i,-1,name);return lane.map(row=>row[i]);
  };
  assert.deepEqual(column('paired_stereo_channels'),Array(count).fill('L/R'));
  assert.deepEqual(column('paired_stereo_bits'),pcm24?(multi?(dissolve?['24','16']:['24','16','24','16']):['24','24']):Array(count).fill('16'));
  if(multi)assert.deepEqual(column('source_key'),dissolve?['audio-1','audio-2']:['audio-1','audio-2','audio-1','audio-2']);
  if(dissolve)assert.deepEqual(column('linear_dissolve_samples'),['','3840']);
  if(gain)assert.deepEqual(column('track_gain_ppm'),Array(count).fill('794328'));
  if(clipGain)assert.deepEqual(column('linear_gain_ppm'),multi?['500000','1250000','0','']:['500000','1250000']);
  const raw=fs.readFileSync(file),checked=await post('exchange/aaf/relink-check',raw);
  assert.equal(checked.status,200);const report=await checked.json();assert.equal(report.tracks.audio.pairedStereo,true);
  const header={'X-AAF-Approve':'1','X-AAF-Revision':report.revision,'X-AAF-Size':'1280x720'};
  const mapping=multi?{'X-AAF-Sources':JSON.stringify({'video-1':video.id,'audio-1':stereo.id,'audio-2':mono.id})}:
                      {'X-AAF-Video':video.id,'X-AAF-Audio':mono.id};
  const denied=await post('exchange/aaf/relink-plan',raw,null,{...header,...mapping});
  assert.equal(denied.status,422);assert.equal((await denied.json()).reason,'audio');
  if(pcm24&&multi){
   assert.deepEqual(report.tracks.audio.sources.map(x=>[x.key,x.sourceBits]),[['audio-1',24],['audio-2',16]]);
   for(const wrong of [
    {'video-1':video.id,'audio-1':alternate.id,'audio-2':extra.id},
    {'video-1':video.id,'audio-1':stereo.id,'audio-2':stereo.id}]) {
    const r=await post('exchange/aaf/relink-plan',raw,null,{...header,'X-AAF-Sources':JSON.stringify(wrong)});
    assert.equal(r.status,422);assert.ok(['audio','selection'].includes((await r.json()).reason));
   }
  }
  if(multi){
   const alias=await post('exchange/aaf/relink-plan',raw,null,{...header,'X-AAF-Sources':JSON.stringify(
    {'video-1':video.id,'audio-1':stereo.id,'audio-2':stereo.id})});
   assert.equal(alias.status,422);assert.equal((await alias.json()).reason,'selection');
  }
  const asymmetric=path.join(dl,'offline-channel-shift.aaf');fs.copyFileSync(file,asymmetric);
  execFileSync(py,['-I','-B','-c',`
import aaf2,sys
with aaf2.open(sys.argv[1],'rw') as f:
 t=next(f.content.compositionmobs()).slots[2].segment
 if sys.argv[3]=='gain':t=t.segments[0]
 def source(k): return k if type(k).__name__=='SourceClip' else k.segments[0]
 if sys.argv[4]=='dissolve':
  # Valid alternate fallback position in the right transition only.
  t.components[2].cutpoint+=1920
 elif sys.argv[2]=='multi':
  source(t.components[1]).mob_id=source(t.components[3]).mob_id
 else:source(t.components[1]).start+=1920
`,asymmetric,multi?'multi':'single',gain?'gain':'unity',dissolve?'dissolve':'cuts']);
  const shift=await post('exchange/aaf/relink-check',fs.readFileSync(asymmetric));
  assert.equal(shift.status,422);assert.equal((await shift.json()).reason,'offline');
  if(gain){
   const different=path.join(dl,'different-right-gain.aaf');fs.copyFileSync(file,different);
   execFileSync(py,['-I','-B','-c',`
import aaf2,sys
from fractions import Fraction
with aaf2.open(sys.argv[1],'rw') as f:
 t=next(f.content.compositionmobs()).slots[2].segment
 next(iter(t.parameters)).value=Fraction(501187,1000000)
`,different]);
   const refused=await post('exchange/aaf/relink-check',fs.readFileSync(different));
   assert.equal(refused.status,422);assert.equal((await refused.json()).reason,'offline');
  }
  if(clipGain){
   const different=path.join(dl,'different-right-clip-gain.aaf');fs.copyFileSync(file,different);
   execFileSync(py,['-I','-B','-c',`
import aaf2,sys
from fractions import Fraction
with aaf2.open(sys.argv[1],'rw') as f:
 t=next(f.content.compositionmobs()).slots[2].segment
 if sys.argv[2]=='gain':t=t.segments[0]
 next(iter(t.components[1].parameters)).value=Fraction(3,4)
`,different,gain?'gain':'unity']);
   const refused=await post('exchange/aaf/relink-check',fs.readFileSync(different));
   assert.equal(refused.status,422);assert.equal((await refused.json()).reason,'offline');
  }
  await p.click('#aaf-export-close');await p.click('#aaf-relink-open');
  await (await p.$('#aaf-relink-file')).uploadFile(file);
  await p.waitForFunction(()=>document.querySelector('#aaf-relink-audio-info').textContent.includes('좌·우 채널'));
  assert.equal(await p.$$eval('#aaf-relink-audio option',(xs,id)=>xs.some(o=>o.value===id),mono.id),false);
  await p.select('#aaf-relink-video',video.id);await p.select('#aaf-relink-audio',stereo.id);
  if(multi)await p.select('#aaf-relink-audio-2',alternate.id);
  if(pcm24){
   assert.match(await p.$eval('#aaf-relink-audio-info',n=>n.textContent),/PCM24/);
   if(multi){
    assert.equal(await p.$$eval('#aaf-relink-audio option',(xs,id)=>xs.some(o=>o.value===id),alternate.id),false);
    assert.equal(await p.$$eval('#aaf-relink-audio-2 option',(xs,id)=>xs.some(o=>o.value===id),stereo.id),false);
   }
  }
  await p.click('#aaf-relink-confirm');await p.click('#aaf-relink-apply');
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='AAF cuts');
  const newId=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));assert.notEqual(newId,id);
  const reopened=JSON.parse(fs.readFileSync(path.join(c.store,'projects',newId+'.cutstudio.json')));
  assert.equal(reopened.tracks.length,2);
  assert.deepEqual(reopened.clips.filter(x=>x.kind==='audio').map(x=>x.volume),
   clipGain?(multi?[.5,1.25,0,1]:[.5,1.25]):Array(multi&&!dissolve?4:2).fill(1));
  assert.equal(reopened.tracks[1].audioGainDb,gain?-2:undefined);
  if(dissolve)assert.deepEqual(reopened.clips[2].audioCrossfade,{fromId:reopened.clips[1].id,kind:'gain',duration:.08});
  assert.deepEqual(reopened.clips.filter(x=>x.kind==='audio').map(x=>[x.assetId,x.start,x.sourceIn,x.duration]),[
   [stereo.id,2/25,1/25,dissolve?5/25:2/25],[multi?alternate.id:stereo.id,dissolve?5/25:6/25,7/25,4/25],
   ...(multi&&!dissolve?[[stereo.id,12/25,13/25,3/25],[alternate.id,20/25,9/25,4/25]]:[])]);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction((count)=>document.querySelector('#project-name').value==='AAF cuts'&&document.querySelectorAll('.tl-clip').length===count,{},project.clips.length);
  async function pcm(draft){
   const res=await post('render',{...draft,exportFormat:'wavPcm24'});assert.equal(res.status,202,await res.clone().text());
   const {id}=await res.json();
   for(let i=0;i<100;i++){
    const row=await (await fetch(c.info+'api/render/'+id)).json();
    if(row.state==='complete')return run(['-i',path.join(c.store,'exports',row.filename),'-f','s24le','-']);
    assert.notEqual(row.state,'failed',JSON.stringify(row));await wait(70);
   }throw Error('WAV render did not complete.');
  }
  const result=await pcm(reopened);assert.deepEqual(result,await pcm(project));assert.equal(result.length,(dissolve?19200:multi?46080:19200)*6);
  const src=run(['-i',files[1],'-f','s24le','-']);
  if(pcm24)assert.ok([...Array(200)].some((_,i)=>src.readIntLE(i*6,3)%256!==0));
  else assert.ok([...Array(200)].every((_,i)=>src.readIntLE(i*6,3)%256===0));
  const other=multi?run(['-i',files[3],'-f','s24le','-']):src;
  if(dissolve){
   for(let i=9600;i<13440;i++)for(let ch=0;ch<2;ch++){
    const t=(i-9600)/3840,A=src.readIntLE((1920+i-3840)*6+ch*3,3),B=other.readIntLE((13440+i-9600)*6+ch*3,3);
    assert.ok(Math.abs(result.readIntLE(i*6+ch*3,3)-(A*(1-t)+B*t)/.97)<3);
   }
  }else for(const [at,first,len,bin] of [[3840,1920,3840,src],[11520,13440,7680,other],
       ...(multi?[[23040,24960,5760,src],[38400,17280,7680,other]]:[])]){

   for(let k=0;k<len;k++)for(let ch=0;ch<2;ch++){
    const clipFactor=clipGain?({3840:.5,11520:1.25,23040:0}[at]??1):1;
    const original=bin.readIntLE((first+k)*6+ch*3,3)*(gain ? .794328 : 1)*clipFactor/.97;
    assert.ok(Math.abs(result.readIntLE((at+k)*6+ch*3,3)-original)<2);
   }
  }
  assert.deepEqual(fs.readFileSync(saved),before);
  assert.deepEqual(files.map(x=>fs.readFileSync(x)),originals);assert.deepEqual(c.errors,[]);
  console.log('Mac Chromium stereo AAF: standard dual mono L/R slots and PCM descriptors, matched source/time spans, exact native stereo replay, asymmetric or mono relink refused.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
