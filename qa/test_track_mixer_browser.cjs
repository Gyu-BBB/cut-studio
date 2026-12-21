const fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process'),assert=require('node:assert/strict');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const track=id=>'.cs-am-track-row[data-track-id="'+id+'"]';
const eps=.007;
function same(a,b){assert.ok(Math.abs(a-b)<eps,JSON.stringify([a,b]));}
(async()=>{
  const c=await launch(),p=c.page;
  try{
    const fixture=(name,color,hz,level)=>{
      const f=path.join(c.store,name+'.mp4');
      execFileSync(ff,['-v','error','-f','lavfi','-i','color=c='+color+':s=320x180:r=30','-f','lavfi','-i',
        'aevalsrc='+level+'*sin(2*PI*'+hz+'*t)|'+level+'*sin(2*PI*'+hz+'*t):s=48000',
        '-t','2.8','-c:v','libx264','-preset','ultrafast','-c:a','aac',f]);
      return f;
    };
    const assets=[fixture('track-a','red',360,.26),fixture('track-b','cyan',810,.20)];
    await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
    await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
    await (await p.$('#media-input')).uploadFile(...assets);
    await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===2);
    const asset=async name=>p.$$eval('.asset-card',(a,name)=>a.find(e=>e.querySelector('.asset-name')?.textContent===name+'.mp4')?.dataset.assetId,name);
    async function put(id,name){
      await p.click('.tl-track[data-track-id="'+id+'"] .tl-track-name');
      await p.click('.asset-card[data-asset-id="'+await asset(name)+'"] .asset-add');
      await p.waitForSelector('.tl-track[data-track-id="'+id+'"] .tl-clip');
    }
    await put('v1','track-a');await put('v2','track-b');
    const open=()=>p.$eval('#audio-meter-tracks',e=>e.open=true);
    await open();
    const pulse=async(id,expected)=>{
      await p.waitForFunction((selector,expected)=>{
        const val=document.querySelector(selector+' [data-channel=left]')?.dataset.db;
        return expected===null?val==='−∞':Math.abs(Number(val)-expected)<.7;
      },{timeout:2000},track(id),expected);
    };
    const visible=async()=>{
      await p.waitForFunction(()=>{
        const c=document.getElementById('viewer-canvas'), rgb=c.getContext('2d').getImageData(c.width/2,c.height/2,1,1).data;
        return rgb[0]<20&&rgb[1]>200&&rgb[2]>200;
      });
    };
    const current=async()=>p.evaluate(()=>localStorage.getItem('cutStudioLast'));
    const save=async()=>{
      await p.click('#project-save');
      await p.waitForFunction(()=>!document.querySelector('#project-save').disabled&&document.querySelector('#project-status').textContent.includes('저장했어요'));
      return JSON.parse(fs.readFileSync(path.join(c.store,'projects',(await current())+'.cutstudio.json'),'utf8'));
    };
    const measure=async()=>{
      const previous=await p.$eval('#export-link',x=>x.getAttribute('href'));
      await p.click('#project-export');
      await p.waitForFunction(previous=>{
        const h=document.querySelector('#export-link'), e=document.querySelector('#project-status');
        return (!h.hidden&&h.getAttribute('href')!==previous)||e.dataset.state==='error';
      },{timeout:30000},previous);
      if(await p.$eval('#export-link',x=>x.hidden||!x.getAttribute('href')))throw Error(await p.$eval('#project-status',e=>e.textContent));
      const file=path.join(c.store,'exports',await p.$eval('#export-link',x=>x.download));
      const data=execFileSync(ff,['-v','error','-ss','0.5','-i',file,'-t','1','-vn','-af','pan=mono|c0=FL','-ar','8000','-f','f32le','-']);
      const frame=execFileSync(ff,['-v','error','-ss','0.5','-i',file,'-frames:v','1','-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','-']);
      const energy=freq=>{
        let sin=0,cos=0;
        for(let i=0;i<data.length/4;i++){const v=data.readFloatLE(i*4),theta=i*2*Math.PI*freq/8000;sin+=v*Math.sin(theta);cos+=v*Math.cos(theta);}
        return Math.hypot(sin,cos)*8/data.length;
      };
      return {a:energy(360),b:energy(810),color:[...frame.subarray(0,3)]};
    };
    const none=await save();assert.ok(none.tracks.every(t=>!('audioGainDb'in t)&&!('audioSolo'in t)));
    const normal=await measure();assert.ok(Math.abs(normal.a-.26)<.012&&Math.abs(normal.b-.20)<.012,JSON.stringify(normal));
    const gain=track('v1')+' .cs-am-gain', button=track('v1')+' .cs-am-solo';
    await p.$eval(gain,e=>{e.value='-6';e.dispatchEvent(new Event('change',{bubbles:true}));});
    await p.click('#seek-start');await p.click('#playback-toggle');
    await pulse('v1',-17.7);await pulse('v2',-14);
    await p.click(button);
    await pulse('v1',-17.7);await pulse('v2',null);await visible();
    assert.equal(await p.$eval(track('v2'),e=>e.dataset.inMix),'false');
    const live=await p.$$eval('.cs-am-program .cs-am-row',a=>a.map(e=>Number(e.dataset.db)));
    assert.ok(live.every(x=>Math.abs(x+17.7)<.7),JSON.stringify(live));
    await p.click('#playback-toggle');
    const saved=await save(), row=saved.tracks.find(t=>t.id==='v1');
    assert.equal(row.audioGainDb,-6);assert.equal(row.audioSolo,true);
    await p.reload({waitUntil:'networkidle0'});
    await p.waitForSelector('.tl-track[data-track-id=v1] .tl-clip');await open();
    assert.equal(await p.$eval(gain,e=>e.value),'-6');assert.equal(await p.$eval(button,e=>e.getAttribute('aria-pressed')),'true');
    const solo=await measure();
    same(solo.a,normal.a*10**(-6/20));assert.ok(solo.b<.002,JSON.stringify(solo));assert.deepEqual(solo.color,normal.color);
    await p.click('.tl-track[data-track-id=v1] .tl-track-mute');
    const mutedSolo=await measure();
    assert.ok(mutedSolo.a<.002,JSON.stringify(mutedSolo));same(mutedSolo.b,normal.b);assert.deepEqual(mutedSolo.color,normal.color);
    await p.click('.tl-track[data-track-id=v1] .tl-track-mute');
    const reenabled=await measure();same(reenabled.a,solo.a);same(reenabled.b,solo.b);
    await p.click(button);
    const gainOnly=await measure();same(gainOnly.a,solo.a);same(gainOnly.b,normal.b);assert.deepEqual(gainOnly.color,normal.color);
    await p.$eval(gain,e=>{e.value='0';e.dispatchEvent(new Event('change',{bubbles:true}));});
    const restored=await measure();same(restored.a,normal.a);same(restored.b,normal.b);assert.deepEqual(restored.color,normal.color);

    await p.click('#undo');assert.equal(await p.$eval(gain,e=>e.value),'-6');
    await p.click('#redo');assert.equal(await p.$eval(gain,e=>e.value),'0');
    await p.click('.tl-track[data-track-id=v2] .tl-track-mute');
    const topMuted=await measure();same(topMuted.a,normal.a);assert.ok(topMuted.b<.002,JSON.stringify(topMuted));
    assert.ok(topMuted.color[0]>220&&topMuted.color[1]<20&&topMuted.color[2]<20,JSON.stringify(topMuted.color));
    await p.click('.tl-track[data-track-id=v2] .tl-track-mute');
    await p.select('#ui-language','en');
    assert.match(await p.$eval(gain,e=>e.getAttribute('aria-label')),/Gain \(dB\)/);
    assert.equal(await p.$eval(button,e=>e.textContent),'Solo');
    assert.deepEqual(c.errors,[]);
    console.log('PASS Chrome gain/solo + reload, mute priority, actual H.264/AAC restored, visual unaffected '+JSON.stringify({normal,solo,mutedSolo,reenabled,gainOnly,restored,topMuted}));
  }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
