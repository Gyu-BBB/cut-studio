'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const {createHash}=require('node:crypto');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const python=process.env.CUT_STUDIO_AAF_PYTHON;
const run=args=>execFileSync(ff,['-v','error','-nostdin','-xerror',...args],{timeout:40000,maxBuffer:8*1024*1024});
(async()=>{
 assert.ok(python,'Isolated pyaaf2 worker required');
 const c=await launch(),p=c.page;
 await p.setViewport({width:1480,height:1200});
 try{
   const video=path.join(c.store,'private-video-path.mp4'),wav=path.join(c.store,'private-audio-path.wav');
   run(['-f','lavfi','-i','testsrc2=size=320x180:rate=25','-an','-vf','setsar=1','-t','1.00','-pix_fmt','yuv420p',
     '-field_order','progressive','-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
     '-c:v','libx264','-bsf:v','h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1:video_full_range_flag=0','-threads','1',video]);
   run(['-f','lavfi','-i','sine=f=823:sample_rate=48000','-t','1.00','-c:a','pcm_s16le',wav]);
   const originals=[video,wav].map(f=>fs.readFileSync(f));
   const call=(route,body,headers={})=>fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local',
     'Content-Type':Buffer.isBuffer(body)?'application/octet-stream':'application/json',...headers},body:Buffer.isBuffer(body)?body:JSON.stringify(body)});
   const assets=[];
   for(const [i,f] of [video,wav].entries()){
     const r=await call('api/assets',originals[i],{'X-Filename':path.basename(f)});
     assert.equal(r.status,201,await r.clone().text());assets.push((await r.json()).asset);
   }
   assert.deepEqual(assets[0].rgbVideoSource,{fps:25,frames:25});
   assert.deepEqual(assets[1].aafPcmSource,{samples:48000});
   const project={version:1,id:'offline-aaf-fixture',name:'private-project-label',width:1280,height:720,fps:25,assets,
     tracks:[{id:'v1',type:'visual'},{id:'a1',type:'audio'}],clips:[
       {id:'vcut',trackId:'v1',kind:'video',assetId:assets[0].id,start:2/25,sourceIn:4/25,duration:11/25},
       {id:'acut',trackId:'a1',kind:'audio',assetId:assets[1].id,start:3/25,sourceIn:5/25,duration:9/25},
     ]};
   const receipt=await call('api/save',project);
   assert.ok(receipt.ok,await receipt.text());
   const saved=path.join(c.store,'projects',project.id+'.cutstudio.json'),projectBefore=fs.readFileSync(saved);
   const inv=()=>fs.readdirSync(path.join(c.store,'media')).sort();let mediaBefore=inv();
   const fixtureDir=path.join(c.store,'downloads');fs.mkdirSync(fixtureDir);
   const session=await p.createCDPSession();await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:fixtureDir});
   await p.goto(c.info,{waitUntil:'networkidle0'});
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),project.id); await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
   await p.click('#aaf-export-open');
   assert.equal(await p.$eval('#aaf-export-save',e=>e.disabled),true);
   assert.equal(await p.$eval('#aaf-export-timing',e=>e.disabled),true);
   assert.match(await p.$eval('#aaf-export-ack',e=>e.textContent),/수동으로 연결/);
   const route='api/exchange/aaf/export-offline';
   let denied=await call(route,{project,acknowledgeOffline:false});
   assert.equal(denied.status,422);assert.equal((await denied.json()).reason,'consent');
   await p.click('#aaf-export-approved');await p.click('#aaf-export-save');
   await p.waitForFunction(()=>document.querySelector('#aaf-export-status').textContent.includes('저장했어요'));
   const output=path.join(fixtureDir,'cut-studio-offline-cuts.aaf');
   for(let i=0;i<40&&!fs.existsSync(output);i++)await new Promise(r=>setTimeout(r,100));
   const details=JSON.parse(execFileSync(python,['-I','-B','-c',`
import sys,json,aaf2
with aaf2.open(sys.argv[1],'r') as f:
    c=list(f.content.compositionmobs())[0]
    source=list(f.content.sourcemobs())
    def timing(slot):
        s=slot.segment
        a=s.components[-1]
        return (slot.edit_rate.numerator, slot.edit_rate.denominator,s.components[0].length,s.length,a.start,a.length,a.mob.slot_at(a.slot_id).segment.length)
    print(json.dumps(dict(vid=timing(c.slots[0]),snd=timing(c.slots[1]),time=[c.slots[2].segment.start,c.slots[2].segment.length],essence=len(f.content.essencedata),locator=[len(m.descriptor.locator) for m in source],names=[m.name for m in f.content.mobs])))
`,output],{encoding:'utf8'}));
   assert.deepEqual(details.vid,[25,1,2,13,4,11,25]);
   assert.deepEqual(details.snd,[48000,1,5760,23040,9600,17280,48000]);
   assert.deepEqual(details.time,[0,13]);
   assert.equal(details.essence,0);assert.deepEqual(details.locator,[0,0]);
   assert.ok(details.names.every(n=>!n.includes('private')));
   assert.deepEqual(fs.readdirSync(fixtureDir),['cut-studio-offline-cuts.aaf']);
   await p.click('#aaf-export-timing');
   const csvFile=path.join(fixtureDir,'cut-studio-offline-aaf-timing.csv');
   for(let i=0;i<60&&!fs.existsSync(csvFile);i++)await new Promise(r=>setTimeout(r,100));
   const csv=fs.readFileSync(csvFile,'utf8');
   const digest='sha256:'+createHash('sha256').update(fs.readFileSync(output)).digest('hex');
   const [csvHead,picture,sound]=csv.trim().split('\r\n').map(line=>line.split(','));
   assert.equal(csvHead.length,15);
   assert.deepEqual(picture,['video','frame','25','1','2','13','4','15','11','25','4','10','13','25',digest]);
   assert.deepEqual(sound,['audio','sample','48000','1','5760','23040','9600','26880','17280','48000','9600','21120','13','25',digest]);
   assert.doesNotMatch(csv,/private|\.mp4|\.wav|\/|urn:/i);
   assert.deepEqual(fs.readFileSync(saved),projectBefore);
   assert.deepEqual(inv(),mediaBefore);
   for(const [mutate,reason] of [
     [d=>d.clips[1].volume=.8123456,'unsupported'],[d=>d.tracks[1].audioSolo=true,'unsupported'],
     [d=>d.clips[0].effects=[{type:'gaussianBlur',radius:2}],'unsupported'],
     [d=>d.exportRange={in:0,out:.1},'unsupported'],
     [d=>d.clips.push({...d.clips[0],id:'extra-1'},{...d.clips[0],id:'extra-2'}),'scope'],
     [d=>d.clips[1].duration=1,'timing'],[d=>d.clips[0].translationPreset='invented','unsupported'],
   ]){
     const draft=structuredClone(project);mutate(draft);
     denied=await call(route,{project:draft,acknowledgeOffline:true});
     assert.equal(denied.status,422);assert.equal((await denied.json()).reason,reason);
   }
   await p.click('#aaf-export-close');
   await p.click('#aaf-export-open');
   assert.equal(await p.$eval('#aaf-export-timing',e=>e.disabled),true);
   await p.click('#aaf-export-close');
   if(process.env.CUT_STUDIO_QA_AAF_METADATA_ONLY==='1'){
     assert.deepEqual(fs.readFileSync(saved),projectBefore);
     assert.deepEqual(inv(),mediaBefore);
     assert.deepEqual(c.errors,[]);
     console.log('Offline single-cut AAF metadata/CSV verified; timeline render omitted.');
     return;
   }
   if(process.env.CUT_STUDIO_QA_AAF_RELINK==='1'){
     mediaBefore=await require('./aaf_relink_cases.cjs')({c,p,call,project,assets,output,video,wav});
   }
   await p.click('#project-export');
   await p.waitForSelector('#export-link:not([hidden])',{timeout:45000});
   const reference=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   const rgba=run(['-i',reference,'-an','-vf','scale=1:1','-pix_fmt','rgb24','-f','rawvideo','-']);
   assert.equal(rgba.length,13*3);assert.deepEqual([...rgba.subarray(0,6)],[0,0,0,0,0,0]);
   assert.ok(rgba[6]+rgba[7]+rgba[8]>100);
   const pcm=run(['-i',reference,'-vn','-ac','1','-f','s16le','-']);
   const rms=(from,to)=>{
     let x=0;for(let i=from;i<to;i++)x+=pcm.readInt16LE(i*2)**2;
     return Math.sqrt(x/(to-from));
   };
   assert.ok(rms(500,4300)<5&&rms(6600,21600)>300&&rms(23700,24600)<20);
   // Check actual sample-domain parity without AAC priming or quantization.
   await p.click('#export-format-open');
   await p.click('input[name=format][value=prores422]');
   await p.click('#export-format-form button[type=submit]');
   await p.waitForSelector('#export-format-dialog[open]',{hidden:true});
   const prior=await p.$eval('#export-link',e=>e.download);
   await p.click('#project-export');
   await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return !e.hidden&&e.download!==old;},{timeout:45000},prior);
   const mov=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   const actual=run(['-i',mov,'-vn','-ac','1','-f','s16le','-']);
   const clean=run(['-i',wav,'-vn','-ac','1','-f','s16le','-']);
   assert.equal(actual.length,24960*2);
   assert.deepEqual(actual.subarray(0,5760*2),Buffer.alloc(5760*2));
   assert.deepEqual(actual.subarray(23040*2),Buffer.alloc((24960-23040)*2));
   const wave=(a,offset,i)=>a.readInt16LE((offset+i)*2);
   let cross=0,energy=0;
   for(let i=0;i<17280;i++){
     const x=wave(clean,9600,i);
     cross+=x*wave(actual,5760,i);energy+=x*x;
   }
   const panLaw=cross/energy;
   let sampleDelta=0;
   for(let i=0;i<17280;i++)sampleDelta=Math.max(sampleDelta,
     Math.abs(wave(actual,5760,i)-panLaw*wave(clean,9600,i)));
   assert.ok(Math.abs(panLaw-Math.SQRT1_2)<.03&&sampleDelta<=3,JSON.stringify({sampleDelta,panLaw}));
   assert.deepEqual(fs.readFileSync(saved),projectBefore);
   assert.deepEqual(inv(),mediaBefore);
   assert.deepEqual([video,wav].map(f=>fs.readFileSync(f)),originals);
   assert.deepEqual(c.errors,[]);
   console.log('Offline AAF verified: exact video frame and WAV sample cut/handle positions, true Cut Studio MP4 and exact PCM timing, no locators or essence, 2-row digest-bound timing CSV over readback, seven explicit refusals, original unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
