const fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process'),assert=require('node:assert/strict');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const ffprobe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const clip=path.join(c.store,'manual-range-colors.mp4');
  execFileSync(ff,['-v','error','-f','lavfi','-i',"color=red:s=160x90:r=30,drawbox=x=0:y=0:w=iw:h=ih:color=cyan:t=fill:enable='gte(t,1.2)'",
    '-f','lavfi','-i','sine=frequency=430:sample_rate=48000','-t','3','-c:v','libx264','-preset','ultrafast','-c:a','aac',clip]);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(clip);
  await p.waitForSelector('.asset-add');await p.click('.asset-add');await p.waitForSelector('.tl-clip[data-kind=video]');
  const seek=async t=>{
    const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{
      const r=e.getBoundingClientRect();return [r.left+t*Number(document.querySelector('#timeline-zoom').value),r.top+r.height/2];
    },t);
    await p.mouse.click(...xy);
  };
  const bound=async (k,t)=>{
    await seek(t);await p.click('#sequence-marks');await p.click('#range-'+k);
    if(k==='in')await p.click('#marks-close');
  };
  const renderRange=async(start,end,frames,color)=>{
    await bound('in',start);await bound('out',end);
    assert.ok(await p.$eval('#range-export',e=>!e.disabled));
    const response=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/render-range');
    const previous=await p.$eval('#export-link',e=>e.getAttribute('href'));
    await p.click('#range-export');
    const queued=await response;assert.equal(queued.status(),202);
    const {id}=await queued.json();assert.match(id,/^[a-f0-9]{32}$/);
    await p.waitForFunction(previous=>{
      const h=document.querySelector('#export-link'),e=document.querySelector('#project-status');
      return !h.hidden&&h.getAttribute('href')!==previous||e.dataset.state==='error';
    },{timeout:30000},previous);
    if(await p.$eval('#export-link',e=>e.hidden))throw Error(await p.$eval('#project-status',e=>e.textContent));
    const status=await p.evaluate(async id=>(await fetch('/api/render/'+id)).json(),id);
    assert.equal(status.state,'complete');assert.equal(status.percent,100);
    const file=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
    assert.match(file,/ · range · .*\.mp4$/);
    const probe=JSON.parse(execFileSync(ffprobe,['-v','error','-count_frames','-show_streams','-of','json',file]));
    const v=probe.streams.find(x=>x.codec_type==='video'),a=probe.streams.find(x=>x.codec_type==='audio');
    assert.equal(v.codec_name,'h264');assert.equal(a.codec_name,'aac');
    assert.equal(Number(v.nb_read_frames),frames);assert.equal(Number(v.start_time),0);
    assert.ok(Math.abs(Number(v.duration)-frames/30)<1e-5);
    const px=execFileSync(ff,['-v','error','-i',file,'-frames:v','1','-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','-']).subarray(0,3);
    if(color==='cyan')assert.ok(px[0]<15&&px[1]>225&&px[2]>225,JSON.stringify([...px]));
    else assert.ok(px[0]>225&&px[1]<15&&px[2]<15,JSON.stringify([...px]));
    return {frames:+v.nb_read_frames,codec:[v.codec_name,a.codec_name],firstPixel:[...px],seconds:+v.duration};
  };
  const half=await renderRange(1.5,2,15,'cyan');
  const one=await renderRange(.5,.5+1/30,1,'red');
  assert.deepEqual(c.errors,[]);
  console.log('PASS existing manual range export in Chrome -> actual MP4, including one frame:',{half,one});
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
