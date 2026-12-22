'use strict';
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';

module.exports=async function relink({c,p,call,project,assets,output,video,wav}){
 const clips=()=>p.$$eval('.tl-clip',x=>x.length);
 const projectFiles=()=>fs.readdirSync(path.join(c.store,'projects')).sort();
 const original=fs.readFileSync(output),before=projectFiles();
 const preview='api/exchange/aaf/relink-check',apply='api/exchange/aaf/relink-plan';
 const check=await call(preview,original);
 assert.equal(check.status,200,await check.clone().text());
 const plan=await check.json();
 assert.deepEqual([plan.fps,plan.tracks.video.offset,plan.tracks.audio.offset,plan.tracks.audio.length],[25,2,5760,17280]);
 const headers={'X-AAF-Approve':'1','X-AAF-Revision':plan.revision,'X-AAF-Size':'1280x720',
   'X-AAF-Video':assets[0].id,'X-AAF-Audio':assets[1].id};
 for(const [changes,why] of [[{'X-AAF-Approve':''},'consent'],[{'X-AAF-Revision':'0'.repeat(64)},'revision']]){
   const res=await call(apply,original,{...headers,...changes});assert.equal(res.status,422);
   assert.equal((await res.json()).reason,why);
 }
 const linked=path.join(c.store,'ordinary-linked-source.aaf');
 fs.copyFileSync(output,linked);
 execFileSync(process.env.CUT_STUDIO_AAF_PYTHON,['-I','-B','-c',`
import aaf2,sys
with aaf2.open(sys.argv[1],'r+') as f:
    source=next(f.content.sourcemobs())
    locator=f.create.NetworkLocator()
    locator['URLString'].value='https://example.invalid/sample.wav'
    source.descriptor['Locator'].append(locator)
`,linked]);
 const locatorResponse=await call(preview,fs.readFileSync(linked));
 assert.equal(locatorResponse.status,422);
 const locatorBody=await locatorResponse.json();
 assert.equal(locatorBody.reason,'offline');
 assert.doesNotMatch(JSON.stringify(locatorBody),/example.invalid/);
 if(process.env.CUT_STUDIO_AAF_FIXTURE){
   const standard=await call(preview,fs.readFileSync(process.env.CUT_STUDIO_AAF_FIXTURE));
   assert.equal(standard.status,422);assert.equal((await standard.json()).reason,'offline');
 }
 // Real registered but incompatible sources, not crafted parser inputs.
 const otherAudio=path.join(c.store,'other-duration.wav'),otherVideo=path.join(c.store,'other-rate.mp4');
 execFileSync(ff,['-v','error','-i',wav,'-t','0.8','-c:a','pcm_s16le',otherAudio]);
 execFileSync(ff,['-v','error','-i',video,'-r','30','-c:v','libx264','-threads','1',
   '-bsf:v','h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1:video_full_range_flag=0',otherVideo]);
 for(const [file,kind,header] of [[otherAudio,'audio','X-AAF-Audio'],[otherVideo,'video','X-AAF-Video']]){
   const stored=await call('api/assets',fs.readFileSync(file),{'X-Filename':path.basename(file)});
   assert.equal(stored.status,201);
   const {asset}=await stored.json();
   if(kind==='audio')assert.equal(asset.aafPcmSource.samples,38400);
   if(kind==='video')assert.equal(asset.rgbVideoSource.fps,30);
   const r=await call(apply,original,{...headers,[header]:asset.id});
   assert.equal(r.status,422);assert.equal((await r.json()).reason,kind);
 }
 assert.deepEqual(projectFiles(),before);
 const beforeMedia=fs.readdirSync(path.join(c.store,'media')).sort();
 const originalProject=fs.readFileSync(path.join(c.store,'projects',project.id+'.cutstudio.json'));
 let fixture=output;
 const ndf=process.env.CUT_STUDIO_QA_AAF_NDF_ORIGIN==='1';
 if(ndf){
   fixture=path.join(c.store,'reference-ndf-origin.aaf');
   execFileSync(process.env.CUT_STUDIO_AAF_PYTHON,['-I','-B',path.join(__dirname,'aaf_ndf_origin_fixture.py'),fixture]);
   const checked=await call(preview,fs.readFileSync(fixture));assert.equal(checked.status,200,await checked.clone().text());
   assert.equal((await checked.json()).compositionStartFrame,93103);
   for(const [field,value] of [['Drop','True'],['Start','25*86400-12'],['FPS','30']]){
     const invalid=path.join(c.store,'other-clock-'+field+'.aaf');fs.copyFileSync(fixture,invalid);
     execFileSync(process.env.CUT_STUDIO_AAF_PYTHON,['-I','-B','-c',`
import aaf2,sys
with aaf2.open(sys.argv[1],'r+') as f:
    tc=list(f.content.compositionmobs())[0].slots[-1].segment
    tc[${JSON.stringify(field)}].value=${value}
`,invalid]);
     const rejected=await call(preview,fs.readFileSync(invalid));assert.equal(rejected.status,422);
     assert.equal((await rejected.json()).reason,'offline');
   }
 }
 await p.click('#aaf-relink-open');
 await (await p.$('#aaf-relink-file')).uploadFile(fixture);
 await p.waitForSelector('#aaf-relink-choices:not([hidden])');
 if(ndf)assert.match(await p.$eval('#aaf-relink-origin',e=>e.textContent),/01:02:04:03.*25 fps/);
 assert.equal(await p.$eval('#aaf-relink-video',e=>e.value),'');
 assert.equal(await p.$eval('#aaf-relink-audio',e=>e.value),'');
 assert.equal(await p.$eval('#aaf-relink-apply',e=>e.disabled),true);
 assert.match(await p.$eval('#aaf-relink-audio-info',e=>e.textContent),/48000.*5760.*9600.*17280/);
 await p.select('#aaf-relink-video',assets[0].id);await p.select('#aaf-relink-audio',assets[1].id);
 assert.equal(await p.$eval('#aaf-relink-apply',e=>e.disabled),true);
 assert.deepEqual(projectFiles(),before);
 await p.click('#aaf-relink-close');
 assert.deepEqual(projectFiles(),before);
 await p.click('#aaf-relink-open');await (await p.$('#aaf-relink-file')).uploadFile(fixture);
 await p.waitForSelector('#aaf-relink-choices:not([hidden])');
 await p.select('#aaf-relink-video',assets[0].id);await p.select('#aaf-relink-audio',assets[1].id);
 await p.click('#aaf-relink-confirm');await p.click('#aaf-relink-apply');
 await p.waitForFunction(old=>localStorage.getItem('cutStudioLast')!==old,{},project.id);
 const newId=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
 const restored=JSON.parse(fs.readFileSync(path.join(c.store,'projects',newId+'.cutstudio.json')));
 assert.equal(restored.fps,25);
 const snap=c=>[c.assetId,c.start,c.sourceIn,c.duration];
 assert.deepEqual(restored.clips.map(snap),project.clips.map(snap));
 assert.equal(projectFiles().length,before.length+1);
 await p.reload({waitUntil:'networkidle0'});
 assert.equal(await clips(),2);
 await p.click('#seek-start');await p.keyboard.press('ArrowRight');await p.keyboard.press('ArrowRight');
 await p.waitForFunction(()=>{
   const cv=document.querySelector('#viewer-canvas'),ctx=cv.getContext('2d');
   const values=[...ctx.getImageData(cv.width*.2,cv.height*.2,1,1).data];return values[0]+values[1]+values[2]>50;
 });
 if(ndf){
   assert.deepEqual(restored.aafTimecode,{fps:25,startFrame:93103});
   const pending=p.waitForResponse(r=>r.url()===c.info+'api/save'&&r.request().method()==='POST');
   await p.click('#project-save');assert.equal((await pending).status(),200);
   const disk=path.join(c.store,'projects',newId+'.cutstudio.json'),again=JSON.parse(fs.readFileSync(disk));
   assert.deepEqual(again.aafTimecode,restored.aafTimecode);
   assert.deepEqual(again.clips.map(snap),project.clips.map(snap));
   const invalid=await call('api/save',{...again,aafTimecode:{...again.aafTimecode,fps:24}});
   assert.equal(invalid.status,400);
   assert.deepEqual(JSON.parse(fs.readFileSync(disk)).aafTimecode,restored.aafTimecode);
   await p.click('#aaf-export-open');
   assert.match(await p.$eval('#aaf-export-origin',e=>e.textContent),/01:02:04:03.*25 fps/);
   const outputDir=path.join(c.store,'ndf-downloads');fs.mkdirSync(outputDir);
   const session=await p.createCDPSession();await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:outputDir});
   await p.click('#aaf-export-approved');await p.click('#aaf-export-save');
   await p.waitForFunction(()=>!document.querySelector('#aaf-export-timing').disabled,{timeout:8000});
   await p.click('#aaf-export-timing');
   const outputCSV=path.join(outputDir,'cut-studio-offline-aaf-timing.csv');
   for(let i=0;i<60&&!fs.existsSync(outputCSV);i++)await new Promise(r=>setTimeout(r,100));
   const [head,...rows]=fs.readFileSync(outputCSV,'utf8').trim().split('\r\n').map(line=>line.split(','));
   const col=head.indexOf('composition_start_frame_ndf');assert.equal(col,15);
   assert.deepEqual(rows.map(row=>row[col]),['93103','93103']);
   await p.click('#aaf-export-close');
   const identity=process.env.CUT_STUDIO_QA_AAF_REFERENCE_BINDING==='1';
   let expectedReferences;
   function refs(file){
    return JSON.parse(execFileSync(process.env.CUT_STUDIO_AAF_PYTHON,['-I','-B','-c',`
import aaf2,sys,json
with aaf2.open(sys.argv[1],'r') as f:
    comp=list(f.content.compositionmobs())[0]
    result=[]
    for lane in list(comp.slots)[:2]:
        gap,cut=lane.segment.components
        master=cut.mob
        ref=master.slot_at(cut.slot_id).segment
        result.append([str(master.mob_id),cut.slot_id,str(ref.mob.mob_id),ref.slot_id,
                       cut.start,cut.length,ref.length,cut.start,ref.length-cut.start-cut.length])
    print(json.dumps(result))
`,file],{encoding:'utf8'}));
   }
   if(identity){
     expectedReferences=refs(fixture);
     assert.deepEqual(expectedReferences.map(r=>r.slice(1,2)),[[7],[7]]);
     assert.deepEqual(expectedReferences.map(r=>r.slice(3)),[[11,4,11,25,4,10],[11,9600,17280,48000,9600,21120]]);
     assert.ok(again.aafReferenceBinding);
     const check=await call(preview,fs.readFileSync(fixture));
     const publicData=await check.json();
     assert.equal(publicData.referenceBindings,undefined);
     assert.ok(!JSON.stringify(publicData).includes(expectedReferences[0][2]));
     const used=new Set(Object.values(again.aafReferenceBinding).map(x=>x.assetId));
     assert.deepEqual(used,new Set(assets.map(x=>x.id)));
     await p.click('#aaf-export-open');
     assert.equal(await p.$eval('#aaf-export-references-row',x=>x.hidden),false);
     assert.equal(await p.$eval('#aaf-export-references',x=>x.checked),false);
     await p.click('#aaf-export-references');
     await p.click('#aaf-export-approved');
     const response=p.waitForResponse(r=>r.url()===c.info+'api/exchange/aaf/export-offline'&&r.request().method()==='POST');
     await p.click('#aaf-export-save');
     const file=await response;
     assert.equal(file.status(),200);
     const preserved=path.join(c.store,'preserved-aaf-references.aaf');
     fs.writeFileSync(preserved,await file.buffer());
     assert.deepEqual(refs(preserved),expectedReferences);
     await p.click('#aaf-export-close');
     const twin=await call('api/assets',fs.readFileSync(video),{'X-Filename':'same-format-other-registration.mp4'});
     assert.equal(twin.status,201);
     const candidate=(await twin.json()).asset;
     const replacement=structuredClone(again);
     replacement.assets.push(candidate);
     replacement.clips.find(x=>x.kind==='video').assetId=candidate.id;
     const denied=await call('api/exchange/aaf/export-offline',{project:replacement,acknowledgeOffline:true,preserveReferences:true});
     assert.equal(denied.status,422);assert.equal((await denied.json()).reason,'referenceBinding');
     const added=fs.readdirSync(path.join(c.store,'media')).filter(name=>!beforeMedia.includes(name));
     assert.ok(added.length>=2&&added.every(name=>name.startsWith(candidate.id)));
     for(const name of added)fs.unlinkSync(path.join(c.store,'media',name));
   }
   const handoff=await call('api/exchange/aaf/export-offline',{project:again,acknowledgeOffline:true});
   assert.equal(handoff.status,200,await handoff.clone().text());
   const reexport=path.join(c.store,'retained-ndf-origin.aaf');
   fs.writeFileSync(reexport,Buffer.from(await handoff.arrayBuffer()));
   const decoded=JSON.parse(execFileSync(process.env.CUT_STUDIO_AAF_PYTHON,['-I','-B','-c',`
import aaf2,sys,json
with aaf2.open(sys.argv[1],'r') as f:
    video,audio,tc=list(f.content.compositionmobs())[0].slots
    data=[tc.segment.start,tc.segment.fps,tc.segment.drop,tc.segment.length]
    for lane in (video,audio):
        gap,cut=lane.segment.components
        data.append([gap.length,cut.start,cut.length])
    print(json.dumps(data))
`,reexport],{encoding:'utf8'}));
   assert.deepEqual(decoded,[93103,25,false,13,[2,4,11],[5760,9600,17280]]);
   if(identity){
     const fresh=refs(reexport);
     assert.ok(fresh.every((r,i)=>r[0]!==expectedReferences[i][0]&&r[2]!==expectedReferences[i][2]));
     assert.deepEqual(fresh.map(r=>r.slice(4)),expectedReferences.map(r=>r.slice(4)));
   }
   const checked=await call(preview,fs.readFileSync(reexport));
   assert.equal((await checked.json()).compositionStartFrame,93103);
 }
 assert.deepEqual(fs.readFileSync(path.join(c.store,'projects',project.id+'.cutstudio.json')),originalProject);
 assert.deepEqual(fs.readFileSync(output),original);
 assert.deepEqual(fs.readdirSync(path.join(c.store,'media')).sort(),beforeMedia);
 console.log('AAF relink: exact original video/audio metadata, explicit selection, ack, cancel, mismatches refused, new project save/reopen and actual edited video preview.');
 return beforeMedia;
};
