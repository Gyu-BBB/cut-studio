const fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process'),assert=require('node:assert/strict');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const field=k=>'[data-clip-field="'+k+'"]';
(async()=>{
  const c=await launch(),p=c.page;
  try{
    const media=path.join(c.store,'sync-fixture.mp4');
    execFileSync(ff,['-v','error','-f','lavfi','-i','color=c=red:s=320x180:r=30:d=1','-f','lavfi','-i','color=c=cyan:s=320x180:r=30:d=2',
      '-f','lavfi','-i','aevalsrc=if(between(t\\,1\\,1.85)\\,.25*sin(2*PI*460*t)\\,0)|if(between(t\\,1\\,1.85)\\,.25*sin(2*PI*460*t)\\,0):s=48000:d=3',
      '-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0[v]','-map','[v]','-map','2:a','-c:v','libx264','-preset','ultrafast','-c:a','aac',media]);
    await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
    await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
    await (await p.$('#media-input')).uploadFile(media);
    await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===1);
    await p.click('.tl-track[data-track-id=v1] .tl-track-name');
    await p.click('.asset-card .asset-add');
    const set=(sel,value)=>p.$eval(sel,(e,value)=>{e.value=String(value);e.dispatchEvent(new Event('change',{bubbles:true}));},value);
    await set(field('duration'),1.5);await set(field('sourceIn'),.5);await set(field('start'),.25);await set(field('volume'),80);
    await p.$eval('#audio-meter-tracks',e=>e.open=true);
    await set('.cs-am-track-row[data-track-id=v1] .cs-am-gain',-6);
    await p.click('.cs-am-track-row[data-track-id=v1] .cs-am-solo');
    const save=async()=>{
      await p.click('#project-save');
      await p.waitForFunction(()=>!document.querySelector('#project-save').disabled&&document.querySelector('#project-status').textContent.includes('저장했어요'),{timeout:7000});
      const id=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
      return JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'),'utf8'));
    };
    const render=async()=>{
      const prev=await p.$eval('#export-link',e=>e.getAttribute('href'));
      await p.click('#project-export');
      await p.waitForFunction(prev=>!document.querySelector('#export-link').hidden&&document.querySelector('#export-link').getAttribute('href')!==prev,{timeout:25000},prev);
      return path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
    };
    const rgb=(file,t)=>[...execFileSync(ff,['-v','error','-ss',String(t),'-i',file,'-frames:v','1','-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','-']).subarray(0,3)];
    const tone=(file,t)=>{
      const data=execFileSync(ff,['-v','error','-ss',String(t),'-i',file,'-t','0.18','-vn','-af','pan=mono|c0=FL','-ar','8000','-f','f32le','-']);
      let sin=0,cos=0;for(let i=0;i<data.length/4;i++){
        const x=data.readFloatLE(i*4),u=i*2*Math.PI*460/8000;sin+=x*Math.sin(u);cos+=x*Math.cos(u);
      }
      return Math.hypot(sin,cos)*8/data.length;
    };
    const sha=f=>require('node:crypto').createHash('sha256').update(fs.readFileSync(f)).digest('hex');
    const sourceSha=sha(media);
    const base=await save();
    const baseline=await render(), baselineAmp=tone(baseline,1.05);
    assert.ok(baselineAmp>.09&&baselineAmp<.11,baselineAmp);
    assert.ok(tone(baseline,.40)<.002);
    await p.click('#av-detach');
    await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-av-linked=true]').length===2,{timeout:4000});
    assert.equal(await p.$$eval('.tl-clip[data-kind=audio].is-av-partner',a=>a.length),1);
    const detached=await save(), video=detached.clips.find(x=>x.kind==='video'), audio=detached.clips.find(x=>x.kind==='audio');
    assert.equal(video.audioDetached,true);
    assert.equal(audio.audioFromVideo,true);assert.equal(audio.avOriginId,video.id);
    assert.equal(video.avPeerId,audio.id);assert.equal(audio.avPeerId,video.id);
    assert.deepEqual([audio.assetId,audio.duration,audio.sourceIn,audio.start,audio.volume],[video.assetId,video.duration,video.sourceIn,video.start,video.volume]);
    const track=detached.tracks.find(t=>t.id===audio.trackId);
    assert.equal(track.audioGainDb,-6);assert.equal(track.audioSolo,true);
    assert.deepEqual(detached.assets,base.assets);
    assert.equal(sha(media),sourceSha);
    const renderDetached=await render(), amp=tone(renderDetached,1.05);
    assert.ok(Math.abs(amp-baselineAmp)<.005,JSON.stringify({amp,baselineAmp}));
    assert.deepEqual(rgb(renderDetached,1.05),rgb(baseline,1.05));
    await p.click('#seek-start');await p.click('#playback-toggle');
    await p.waitForFunction(()=>{const v=Number(document.querySelector('.cs-am-program [data-channel=left]')?.dataset.db);return v>=-20.8&&v<=-19.2;},{timeout:4500});
    assert.equal(await p.$eval('.cs-am-track-row[data-track-id=v1] [data-channel=left]',x=>x.dataset.db),'−∞');
    await p.click('#playback-toggle');
    const videoSel='.tl-clip[data-clip-id="'+video.id+'"]', audioSel='.tl-clip[data-clip-id="'+audio.id+'"]';
    const clickClip=async sel=>{await p.focus(sel);await p.keyboard.press('Enter');};
    await clickClip(videoSel);
    await set(field('duration'),1.1);
    assert.match(await p.$eval('#project-status',e=>e.textContent),/링크를 해제/);
    // Real linked horizontal drag, using the edited clip's center to avoid the trim handles.
    const point=await p.$eval(videoSel,e=>{const r=e.getBoundingClientRect(); return [r.left+r.width*.48,r.top+r.height*.5,+document.getElementById('timeline-zoom').value];});
    await p.mouse.move(point[0],point[1]);await p.mouse.down();await p.mouse.move(point[0]+point[2]*.5,point[1],{steps:8});await p.mouse.up();
    let moved=await save();
    const starts=d=>d.clips.map(x=>Math.round(x.start*30));
    // .25 is normalized to frame 8 (0.2666...), then both move +15 frames.
    assert.deepEqual(starts(moved),[23,23]);
    await p.click('#undo');assert.deepEqual(starts(await save()),[8,8]);
    await p.click('#redo');assert.deepEqual(starts(await save()),[23,23]);
    const toggleLock=async()=>{
      await p.click('#manage-tracks');await p.click('[data-track-settings="'+audio.trackId+'"] .track-lock-setting');await p.click('#tracks-close');
    };
    await toggleLock();
    await clickClip(videoSel);await set(field('start'),1.4);
    assert.match(await p.$eval('#project-status',e=>e.textContent),/잠긴/);
    assert.deepEqual(starts(await save()),[23,23]);
    await toggleLock();
    await clickClip(videoSel);await p.click('.asset-card .asset-info');
    await p.waitForSelector('#source-overlay[open]');
    await p.click('#source-overwrite');
    assert.match(await p.$eval('#source-error',e=>e.textContent),/링크를 해제/);
    await p.click('#source-close');await p.waitForSelector('#source-overlay[open]',{hidden:true});
    await clickClip(videoSel);await p.click('#av-unlink');
    await clickClip(audioSel);await set(field('start'),1.1);
    const separate=await save();
    assert.deepEqual(starts(separate),[23,33]);assert.ok(separate.clips.every(x=>!x.avPeerId));
    await clickClip(audioSel);await p.click('#av-relink');moved=await save();
    assert.deepEqual(starts(moved),[23,23]);assert.ok(moved.clips.every(x=>x.avPeerId));
    await p.reload({waitUntil:'networkidle0'});await p.waitForSelector(videoSel);
    assert.deepEqual(starts(await save()),[23,23]);
    const again=await render(), early=tone(again,.96), late=tone(again,1.52);
    assert.ok(early<.002&&Math.abs(late-baselineAmp)<.005,JSON.stringify({early,late,baselineAmp}));
    assert.ok(rgb(again,.96)[0]>220&&rgb(again,1.52)[1]>220&&rgb(again,1.52)[2]>220);
    const film=execFileSync(ff,['-v','error','-i',again,'-an','-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','-']);
    const wave=execFileSync(ff,['-v','error','-i',again,'-vn','-af','pan=mono|c0=FL','-ar','16000','-f','f32le','-']);
    let visualOnset=-1,audioOnset=-1;
    for(let i=0;i<film.length;i+=12)if(film[i]<20&&film[i+1]>220&&film[i+2]>220){visualOnset=i/12/30;break;}
    for(let i=0;i<wave.length;i+=4)if(Math.abs(wave.readFloatLE(i))>.02){audioOnset=i/4/16000;break;}
    assert.ok(visualOnset>0&&audioOnset>0&&Math.abs(visualOnset-audioOnset)<1/30,JSON.stringify({visualOnset,audioOnset}));

    const xch=await p.evaluate(async payload=>{
      const r=await fetch('/api/exchange/export',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(payload)});return [r.status,(await r.json()).error];
    },moved);
    assert.equal(xch[0],400);assert.match(xch[1],/분리 오디오/);
    const broken=structuredClone(moved);
    delete broken.clips.find(x=>x.kind==='audio').avPeerId;
    const invalid=await p.evaluate(async payload=>{
      const r=await fetch('/api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(payload)});return [r.status,(await r.json()).error];
    },broken);
    assert.equal(invalid[0],400);assert.match(invalid[1],/링크가 일치하지/);
    // Existing ripple delete may not shift only the picture side of a later pair.
    await p.click('#seek-start');
    await p.click('.tl-track[data-track-id=v1] .tl-track-name');await p.click('.asset-card .asset-add');
    await set(field('duration'),.20);
    await p.$$eval('.ceiActions button',a=>a.find(b=>b.textContent==='리플 삭제').click());
    assert.match(await p.$eval('#project-status',e=>e.textContent),/링크를 해제/);
    const ripple=await save();
    assert.equal(ripple.clips.length,3);
    assert.deepEqual(ripple.clips.filter(x=>x.avPeerId).map(x=>Math.round(x.start*30)),[23,23]);

    assert.deepEqual(c.errors,[]);
    console.log('PASS Mac Chrome CUT-20 detach without doubling, gain/solo preserved, actual A/V re-sync, LOCK/range refusal, drag+undo/redo, separate/relink/reload. '+JSON.stringify({baselineAmp,amp,early,late,visualOnset,audioOnset,videoBefore:rgb(again,.96),videoAfter:rgb(again,1.52)}));
  }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
