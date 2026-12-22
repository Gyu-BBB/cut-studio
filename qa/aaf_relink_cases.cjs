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
 await p.click('#aaf-relink-open');
 await (await p.$('#aaf-relink-file')).uploadFile(output);
 await p.waitForSelector('#aaf-relink-choices:not([hidden])');
 assert.equal(await p.$eval('#aaf-relink-video',e=>e.value),'');
 assert.equal(await p.$eval('#aaf-relink-audio',e=>e.value),'');
 assert.equal(await p.$eval('#aaf-relink-apply',e=>e.disabled),true);
 assert.match(await p.$eval('#aaf-relink-audio-info',e=>e.textContent),/5760.*9600.*17280.*48000/);
 await p.select('#aaf-relink-video',assets[0].id);await p.select('#aaf-relink-audio',assets[1].id);
 assert.equal(await p.$eval('#aaf-relink-apply',e=>e.disabled),true);
 assert.deepEqual(projectFiles(),before);
 await p.click('#aaf-relink-close');
 assert.deepEqual(projectFiles(),before);
 await p.click('#aaf-relink-open');await (await p.$('#aaf-relink-file')).uploadFile(output);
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
 assert.deepEqual(fs.readFileSync(path.join(c.store,'projects',project.id+'.cutstudio.json')),originalProject);
 assert.deepEqual(fs.readFileSync(output),original);
 assert.deepEqual(fs.readdirSync(path.join(c.store,'media')).sort(),beforeMedia);
 console.log('AAF relink: exact original video/audio metadata, explicit selection, ack, cancel, mismatches refused, new project save/reopen and actual edited video preview.');
 return beforeMedia;
};
