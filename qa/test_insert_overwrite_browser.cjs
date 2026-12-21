const fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process'),assert=require('node:assert/strict');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const tr=id=>'.tl-track[data-track-id='+id+']';
const prop=k=>'[data-clip-field="'+k+'"]';
(async()=>{
  const c=await launch(),p=c.page;
  try{
    const colors=(name,patterns)=>{
      const args=patterns.flatMap(([color,s])=>['-f','lavfi','-i','color=c='+color+':s=320x180:r=30:d='+s]);
      const file=path.join(c.store,name+'.mp4');
      execFileSync(ff,['-v','error',...args,'-filter_complex',patterns.map((_,i)=>'['+i+':v]').join('')+'concat=n='+patterns.length+':v=1:a=0[v]',
         '-map','[v]','-c:v','libx264','-preset','ultrafast',file]);
      return file;
    };
    const original=colors('base-cut',[['red',1.5],['blue',2.5]]);
    const source=colors('new-cut',[['yellow',.5],['cyan',.5],['green',1]]);
    const audio=path.join(c.store,'protected-tone.wav');
    execFileSync(ff,['-v','error','-f','lavfi','-i','sine=frequency=360:duration=2',audio]);
    await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
    await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
    await (await p.$('#media-input')).uploadFile(original,source,audio);
    await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===3);
    const asset=async name=>p.$$eval('.asset-card',(a,name)=>a.find(e=>e.querySelector('.asset-name')?.textContent===name)?.dataset.assetId,name);
    const add=async name=>{await p.click('.asset-card[data-asset-id="'+await asset(name)+'"] .asset-add');};
    const applyInput=(sel,value,event='change')=>p.$eval(sel,(e,[v,event])=>{e.value=String(v);e.dispatchEvent(new Event(event,{bubbles:true}));},[value,event]);
    const selectTrack=id=>p.click(tr(id)+' .tl-track-name');
    await selectTrack('v1');await add('base-cut.mp4');
    await applyInput(prop('duration'),3);await applyInput(prop('sourceIn'),.5);
    await selectTrack('a1');await add('protected-tone.wav');
    const trackLock=async id=>{
      await p.click('#manage-tracks');await p.click('[data-track-settings="'+id+'"] .track-lock-setting');await p.click('#tracks-close');
    };
    await trackLock('a1');
    await selectTrack('v1');
    const timelineAt=async t=>{
      const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{
        const r=e.getBoundingClientRect(),z=+document.querySelector('#timeline-zoom').value;return [r.left+t*z,r.top+5];
      },t);
      await p.mouse.click(...xy);
    };
    const save=async()=>{
      await p.click('#project-save');await p.waitForFunction(()=>!document.querySelector('#project-save').disabled&&document.querySelector('#project-status').textContent.includes('저장했어요'));
      const id=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
      return JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'),'utf8'));
    };
    const tuples=d=>d.clips.filter(c=>c.trackId==='v1').sort((a,b)=>a.start-b.start).map(({start,duration,sourceIn})=>[start,duration,sourceIn].map(n=>Math.round(n*30)));
    const stable=d=>[d.tracks.find(t=>t.id==='a1'),d.clips.find(x=>x.trackId==='a1'),d.assets];
    const base=await save();assert.deepEqual(tuples(base),[[0,90,15]]);
    const open=async(name='new-cut.mp4')=>{
      await p.click('.asset-card[data-asset-id="'+await asset(name)+'"] .asset-info');
      await p.waitForSelector('#source-overlay[open]');
      await applyInput('#source-in-frame',15,'input');await applyInput('#source-out-frame',30,'input');
      assert.equal(await p.$eval('#source-frame-count',x=>x.textContent),'선택 15프레임 · 시퀀스 30fps');
    };
    const use=async mode=>{
      await timelineAt(1);
      assert.equal(await p.$eval('#playhead-time',x=>x.textContent),'00:01:00');
      await open();
      assert.match(await p.$eval('#source-edit-target',e=>e.textContent),/00:01:00/);
      await p.click('#source-'+mode);await p.waitForSelector('#source-overlay[open]',{hidden:true});
    };
    const render=async()=>{
      const prev=await p.$eval('#export-link',e=>e.getAttribute('href'));
      await p.click('#project-export');
      await p.waitForFunction(prev=>!document.querySelector('#export-link').hidden&&document.querySelector('#export-link').getAttribute('href')!==prev,{timeout:30000},prev);
      const f=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
      const duration=Number(execFileSync(ff.replace(/ffmpeg$/,'ffprobe'),['-v','error','-show_entries','format=duration','-of','csv=p=0',f],{encoding:'utf8'}));
      const pixel=t=>[...execFileSync(ff,['-v','error','-ss',String(t),'-i',f,'-frames:v','1','-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','-']).subarray(0,3)];
      return {duration,before:pixel(.5), middle:pixel(1.2), after:pixel(1.72)};
    };
    function colorsOk(result){
      const {before,middle,after}=result;
      assert.ok(before[0]>220&&before[1]<20&&before[2]<20,JSON.stringify(result));
      assert.ok(middle[0]<20&&middle[1]>220&&middle[2]>220,JSON.stringify(result));
      assert.ok(after[0]<20&&after[1]<20&&after[2]>220,JSON.stringify(result));
    }
    await use('insert');
    const inserted=await save();assert.deepEqual(tuples(inserted),[[0,30,15],[30,15,15],[45,60,45]]);assert.deepEqual(stable(inserted),stable(base));
    const ir=await render();assert.ok(Math.abs(ir.duration-3.5)<.08,JSON.stringify(ir));colorsOk(ir);
    const count=()=>p.$$eval('.tl-track[data-track-id=v1] .tl-clip',a=>a.length);
    await p.click('#undo');assert.equal(await count(),1);
    await p.click('#redo');assert.equal(await count(),3);
    await p.click('#undo');assert.equal(await count(),1);
    await selectTrack('v1');
    await use('overwrite');
    const replaced=await save();assert.deepEqual(tuples(replaced),[[0,30,15],[30,15,15],[45,45,60]]);assert.deepEqual(stable(replaced),stable(base));
    const or=await render();assert.ok(Math.abs(or.duration-3)<.08,JSON.stringify(or));colorsOk(or);
    await p.reload({waitUntil:'networkidle0'});
    await p.waitForFunction(()=>document.querySelectorAll('.tl-track[data-track-id=v1] .tl-clip').length===3);
    assert.deepEqual(tuples(await save()),tuples(replaced));
    // Wrong track and locked compatible track fail closed and stay in Source Monitor.
    await selectTrack('a1');await timelineAt(.5);await open();await p.click('#source-insert');
    assert.match(await p.$eval('#source-error',e=>e.textContent),/잠겨/);
    await p.click('#source-close');await trackLock('a1');await selectTrack('a1');await open();await p.click('#source-overwrite');
    assert.match(await p.$eval('#source-error',e=>e.textContent),/호환/);
    await p.click('#source-close');assert.equal(await count(),3);
    // Cutting an existing fade would change its interpolation; preserve the whole edit.
    await p.click(tr('v1')+' .tl-clip');await applyInput(prop('fadeIn'),.25);await timelineAt(.5);
    await open();await p.click('#source-insert');
    assert.match(await p.$eval('#source-error',e=>e.textContent),/키프레임.*페이드/);
    await p.click('#source-close');assert.equal(await count(),3);
    await selectTrack('a1');await timelineAt(.5);await open('protected-tone.wav');
    await p.click('#source-insert');await p.waitForSelector('#source-overlay[open]',{hidden:true});
    const audioEdit=await save();
    const audioFrames=audioEdit.clips.filter(x=>x.trackId==='a1').sort((a,b)=>a.start-b.start)
      .map(({start,duration,sourceIn})=>[start,duration,sourceIn].map(n=>Math.round(n*30)));
    assert.deepEqual(audioFrames,[[0,15,0],[15,15,15],[30,45,15]]);
    assert.deepEqual(tuples(audioEdit),tuples(replaced));
    await p.select('#ui-language','en');
    assert.equal(await p.$eval('#source-insert',e=>e.textContent),'Insert');
    assert.equal(await p.$eval('#source-overwrite',e=>e.textContent),'Overwrite');
    assert.deepEqual(c.errors,[]);
    console.log('PASS Chrome CUT-18: same source frames [15,30), same 30f timeline position: insert='+JSON.stringify(ir)+' overwrite='+JSON.stringify(or)+'; locked/incompatible/fade refuse, source/assets/other locked track unchanged, undo/redo and reload exact.');
  }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
