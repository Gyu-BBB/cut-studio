const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const cases=[
  {name:'minute-30',rate:30,tc:'00:00:59;28',index:[0,1,2,3],labels:['00:00:59;28','00:00:59;29','00:01:00;02','00:01:00;03']},
  {name:'ten-30',rate:30,tc:'00:09:59;28',index:[0,1,2,3],labels:['00:09:59;28','00:09:59;29','00:10:00;00','00:10:00;01']},
  {name:'minute-60',rate:60,tc:'00:00:59;58',index:[0,1,2,3],labels:['00:00:59;58','00:00:59;59','00:01:00;04','00:01:00;05']},
  {name:'hour-60',rate:60,tc:'00:59:59;58',index:[0,1,2,3],labels:['00:59:59;58','00:59:59;59','01:00:00;00','01:00:00;01']},
  {name:'minute-ndf-24',ext:'mov',rate:24, tc:'00:00:59:22',audio:true,index:[0,1,2,3],labels:['00:00:59:22','00:00:59:23','00:01:00:00','00:01:00:01']},
  {name:'hour-ndf-24',ext:'mov',rate:24,tc:'00:59:59:22',index:[0,1,2,3],labels:['00:59:59:22','00:59:59:23','01:00:00:00','01:00:00:01']},
  {name:'wrap-ndf-24',ext:'mp4',rate:24,tc:'23:59:59:22',index:[0,1,2,3],labels:['23:59:59:22','23:59:59:23','00:00:00:00','00:00:00:01']},
  {name:'step-mov-30',ext:'mov',rate:30,tc:'00:00:59;28',audio:true,index:[0,1,2,3],labels:['00:00:59;28','00:00:59;29','00:01:00;02','00:01:00;03']},
  {name:'step-mov-60',ext:'mov',rate:60,tc:'00:59:59;58',audio:true,index:[0,1,2,3],labels:['00:59:59;58','00:59:59;59','01:00:00;00','01:00:00;01']},
  {name:'exact-24-not-fractional',rate:24,integer:true,tc:'00:59:59:22'},
  {name:'vfr-24',rate:24,tc:'00:59:59:22',vfr:true},
  {name:'untagged',rate:30},
  {name:'non-drop',rate:30,tc:'00:00:59:28'},
  {name:'vfr',rate:30,tc:'00:00:59;28',vfr:true}
];
function create(dir,c){
  const file=path.join(dir,c.name+'.'+(c.ext||'mp4'));
  // Green starts at the physical third frame, proving labels follow video content
  // rather than the project In/Out countdown or an elapsed wall clock.
  const filter="drawbox=x=0:y=0:w=iw:h=ih:color=lime:t=fill:enable='gte(n,2)'"+(c.vfr?",select='not(eq(n,5))'":'');
  execFileSync(ff,['-v','error','-f','lavfi','-i',`color=red:s=64x64:r=${c.integer?c.rate:c.rate*1000+'/1001'}`,
    ...(c.audio?['-f','lavfi','-i','sine=frequency=550:sample_rate=48000','-c:a','aac']:[]),
    '-vf',filter,'-fps_mode','passthrough','-t','1.2','-c:v','libx264','-pix_fmt','yuv420p','-bf','2',
    '-g','18','-video_track_timescale',String(c.rate*1000),...(c.tc?['-timecode',c.tc]:[]),file]);
  return file;
}
(async()=>{
const c=await launch(),p=c.page;
try{
  const clips=cases.map(x=>create(c.store,x));
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');
  await p.$eval('#new-project-form [name=name]',e=>e.value='Source DF QA');
  await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(...clips);
  await p.waitForFunction(n=>document.querySelectorAll('.asset-card').length===n,{},clips.length);
  const card=i=>`.asset-card:nth-child(${i+1})`;
  const seek=async t=>p.$eval('#source-screen video',async(v,t)=>{
    await new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>reject(new Error('missing video frame '+t)),3000);
      v.requestVideoFrameCallback(function wait(_now,meta){
        if(Math.abs(meta.mediaTime-t)<.012){clearTimeout(timer);resolve();}
        else v.requestVideoFrameCallback(wait);
      });
      v.currentTime=t;
    });
  },t);
  const seen=[];
  const close=async()=>{
    await p.click('#source-close');
    await p.waitForFunction(()=>!document.querySelector('#source-overlay').open&&!document.querySelector('#source-screen video'));
  };
  for(const [i,x] of cases.entries()){
    await p.$eval(card(i)+' .asset-info',e=>e.click());
    try{await p.waitForFunction(()=>document.querySelector('#source-screen video')?.readyState>=2,{timeout:4000});}
    catch(error){throw Error(x.name+': '+JSON.stringify(await p.evaluate(()=>({
       name:document.querySelector('#source-name').textContent, open:document.querySelector('#source-overlay').open,
       src:document.querySelector('#source-screen video')?.getAttribute('src'),error:document.querySelector('#source-error').textContent
    })))+' '+JSON.stringify(c.errors),{cause:error});}
    assert.equal(await p.$eval('#source-df-result',e=>e.textContent),'');
    if(x.ext==='mov'){
      const src=await p.$eval('#source-screen video',e=>e.getAttribute('src'));
      assert.match(src,/^\/media\//); // never use the derivative for native frame labels
    }
    const response=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/source-df');
    await p.click('#source-df-enable'); const r=await response;
    assert.equal(r.status(),x.labels?200:400);
    if(!x.labels){
      await p.waitForFunction(()=>document.querySelector('#source-df-result').textContent.includes('없어요'));
      assert.ok(await p.$eval('#source-df-step',e=>e.hidden));
      await close();continue;
    }
    await p.waitForFunction(label=>document.querySelector('#source-df-result').textContent.startsWith(label),{timeout:5000},x.labels[0]);
    const step=async(dir,n)=>{
      const button='#source-df-'+dir;
      await p.waitForFunction(id=>!document.querySelector(id).disabled,{},button);
      await p.click(button);
      try{await p.waitForFunction((label,n)=>{
        const v=document.querySelector('#source-df-result').textContent;
        return v.startsWith(label)&&v.endsWith(' '+n);
      },{timeout:4000},x.labels[n],n);}catch(e){throw Error(x.name+' '+dir+' '+n+' '+await p.evaluate(()=>JSON.stringify({label:document.querySelector('#source-df-result').textContent,time:document.querySelector('#source-screen video').currentTime,error:document.querySelector('#source-error').textContent,seeking:document.querySelector('#source-screen video').seeking})),{cause:e});}
    };
    assert.ok(await p.$eval('#source-df-prev',e=>e.disabled));
    const markValues=()=>p.evaluate(()=>['#source-in-frame','#source-out-frame','#project-name'].map(k=>document.querySelector(k).value));
    const initialMarks=await markValues();
    for(const n of x.index.slice(1)){
      if(x.name==='hour-ndf-24')await seek((n+.15)*1001/(x.rate*1000));
      else await step('next',n);
      await p.waitForFunction((label,n,rate)=>{
        const value=document.querySelector('#source-df-result').textContent;
        return value.startsWith(label)&&value.endsWith(' '+n)&&(rate!==24||value.includes('23.976 NDF'));
      },{timeout:5000},x.labels[n],n,x.rate);
      if(n===1||n===2){
        const [r,g]=await p.$eval('#source-screen video',v=>{
          const c=document.createElement('canvas');c.width=c.height=64;
          const q=c.getContext('2d');q.drawImage(v,0,0);return Array.from(q.getImageData(16,16,1,1).data);
        });
        assert.ok(n===1?r>180&&g<25:g>180&&r<25,JSON.stringify({n,r,g}));
      }
    }
    if(x.name!=='hour-ndf-24'){
      await step('prev',2);await step('prev',1);await step('prev',0);
      assert.ok(await p.$eval('#source-df-prev',e=>e.disabled));
      assert.deepEqual(await markValues(),initialMarks);
    }
    if(x.name.startsWith('step-mov')){
      const id=await p.$eval(card(i),e=>e.dataset.assetId);
      const metadata=JSON.parse(fs.readFileSync(path.join(c.store,'media',id+'.json')));
      const registered=path.join(c.store,'media',metadata.filename);
      assert.ok(metadata.previewUrl&&metadata.originalClockPreview);
      assert.ok(fs.readFileSync(registered).equals(fs.readFileSync(clips[i])));
      const pcm=f=>execFileSync(ff,['-v','error','-i',f,'-map','0:a:0','-c:a','pcm_s16le','-f','s16le','-']);
      assert.ok(pcm(clips[i]).length>0&&pcm(clips[i]).equals(pcm(registered)));
      assert.ok(await p.$eval('#source-screen video',v=>v.paused&&!v.muted&&v.volume===1));
      const peak=await p.$eval('#source-screen video',async v=>{
        const a=new AudioContext();await a.resume();
        const node=a.createMediaElementSource(v), analyser=a.createAnalyser(), quiet=a.createGain();quiet.gain.value=0;
        node.connect(analyser).connect(quiet).connect(a.destination);
        try{
          await v.play();
          const wave=new Float32Array(analyser.fftSize);
          for(let j=0;j<30;j++){
            await new Promise(resolve=>setTimeout(resolve,20));
            analyser.getFloatTimeDomainData(wave);
            const peak=Math.max(...wave.map(Math.abs));
            if(peak>.025)return peak;
          }
          return 0;
        }finally{v.pause();await a.close();}
      });
      assert.ok(peak>.025,'native MOV AAC decoded by Chromium');
      const frames=Number(execFileSync('/opt/homebrew/bin/ffprobe',['-v','error','-select_streams','v:0','-show_entries','stream=nb_frames','-of','csv=p=0',registered],{encoding:'utf8'}).trim());
      await seek((frames-1+.15)*1001/(x.rate*1000));
      await p.waitForFunction(n=>document.querySelector('#source-df-result').textContent.endsWith(' '+n),{},frames-1);
      assert.ok(await p.$eval('#source-df-next',e=>e.disabled));

    }
    seen.push(x.labels);
    if(x.name==='hour-ndf-24'){
      // The NDF clock uses native 24-count labels, but a native frame
      // at 3.15×1001/24000 seconds falls on the integer project's tick 4.
      await p.click('#source-mark-in');assert.equal(await p.$eval('#source-in-frame',e=>e.valueAsNumber),4);
      await seek(7.15*1001/24000);await p.click('#source-mark-out');
      assert.equal(await p.$eval('#source-out-frame',e=>e.valueAsNumber),9);
      await p.click('#source-add');
      await p.waitForSelector('.tl-clip[data-kind="video"]');
      const saving=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
      await p.click('#project-save');assert.equal((await saving).status(),200);
      await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
      const prj=fs.readdirSync(path.join(c.store,'projects')).map(f=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',f)))).find(d=>d.name==='Source DF QA');
      const movie=prj.assets.find(a=>a.id===prj.clips[0].assetId);
      assert.ok(movie.previewUrl&&movie.originalClockPreview);
      assert.equal(prj.fps,30);assert.equal(prj.clips[0].sourceIn,4/30);assert.equal(prj.clips[0].duration,5/30);
    }else await close();
  }
  // Switching to the compatibility derivative never transfers the clock.
  await p.$eval('#proxy-mode',e=>{e.checked=true;e.dispatchEvent(new Event('change',{bubbles:true}));});
  await p.$eval(card(4)+' .asset-info',e=>e.click());
  await p.waitForFunction(()=>document.querySelector('#source-screen video')?.getAttribute('src')?.startsWith('/preview/'));
  assert.equal(await p.$eval('#source-df-section',e=>e.hidden),true);
  await close();
  assert.deepEqual(c.errors,[]);
  console.log({verifiedPresentedLabels:seen,explicitNegative:['untagged','unsupported non-drop','VFR','integer 24'],projectEdit:{fps:30,in:4,out:9,duration:5}});
}finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
