const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const cases=[
  {name:'minute-30',rate:30,tc:'00:00:59;28',index:[0,1,2,3],labels:['00:00:59;28','00:00:59;29','00:01:00;02','00:01:00;03']},
  {name:'ten-30',rate:30,tc:'00:09:59;28',index:[0,1,2,3],labels:['00:09:59;28','00:09:59;29','00:10:00;00','00:10:00;01']},
  {name:'minute-60',rate:60,tc:'00:00:59;58',index:[0,1,2,3],labels:['00:00:59;58','00:00:59;59','00:01:00;04','00:01:00;05']},
  {name:'hour-60',rate:60,tc:'00:59:59;58',index:[0,1,2,3],labels:['00:59:59;58','00:59:59;59','01:00:00;00','01:00:00;01']},
  {name:'untagged',rate:30},
  {name:'non-drop',rate:30,tc:'00:00:59:28'},
  {name:'vfr',rate:30,tc:'00:00:59;28',vfr:true}
];
function create(dir,c){
  const file=path.join(dir,c.name+'.mp4');
  // Green starts at the physical third frame, proving labels follow video content
  // rather than the project In/Out countdown or an elapsed wall clock.
  const filter="drawbox=x=0:y=0:w=iw:h=ih:color=lime:t=fill:enable='gte(n,2)'"+(c.vfr?",select='not(eq(n,5))'":'');
  execFileSync(ff,['-v','error','-f','lavfi','-i',`color=red:s=64x64:r=${c.rate*1000}/1001`,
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
  for(const [i,x] of cases.entries()){
    await p.click(card(i)+' .asset-info');
    await p.waitForFunction(()=>document.querySelector('#source-screen video')?.readyState>=2);
    assert.equal(await p.$eval('#source-df-result',e=>e.textContent),'');
    const response=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/source-df');
    await p.click('#source-df-enable'); const r=await response;
    assert.equal(r.status(),x.labels?200:400);
    if(!x.labels){
      await p.waitForFunction(()=>document.querySelector('#source-df-result').textContent.includes('없어요'));
      await p.click('#source-close');continue;
    }
    await p.waitForFunction(label=>document.querySelector('#source-df-result').textContent.startsWith(label),{timeout:5000},x.labels[0]);
    for(const n of x.index.slice(1)){
      await seek((n+.15)*1001/(x.rate*1000));
      await p.waitForFunction((label,n)=>{
        const value=document.querySelector('#source-df-result').textContent;
        return value.startsWith(label)&&value.endsWith(' '+n);
      },{timeout:5000},x.labels[n],n);
      if(n===1||n===2){
        const [r,g]=await p.$eval('#source-screen video',v=>{
          const c=document.createElement('canvas');c.width=c.height=64;
          const q=c.getContext('2d');q.drawImage(v,0,0);return Array.from(q.getImageData(16,16,1,1).data);
        });
        assert.ok(n===1?r>180&&g<25:g>180&&r<25,JSON.stringify({n,r,g}));
      }
    }
    seen.push(x.labels);
    if(i===0){
      // Mark an actual decoded source moment, but leave the program's project
      // frame arithmetic exactly as before. Here 3 native frames is ~3 project frames.
      await p.click('#source-mark-in');assert.equal(await p.$eval('#source-in-frame',e=>e.valueAsNumber),3);
      await seek(8.15*1001/30000);await p.click('#source-mark-out');
      assert.equal(await p.$eval('#source-out-frame',e=>e.valueAsNumber),8);
      await p.click('#source-add');
      await p.waitForSelector('.tl-clip[data-kind="video"]');await p.click('#project-save');
      await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
      const prj=fs.readdirSync(path.join(c.store,'projects')).map(f=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',f)))).find(d=>d.name==='Source DF QA');
      assert.equal(prj.fps,30);assert.equal(prj.clips[0].sourceIn,3/30);assert.equal(prj.clips[0].duration,5/30);
    }else await p.click('#source-close');
  }
  assert.deepEqual(c.errors,[]);
  console.log({verifiedPresentedLabels:seen,explicitNegative:['untagged','non-drop','VFR'],projectEdit:{fps:30,in:3,out:8,duration:5}});
}finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
