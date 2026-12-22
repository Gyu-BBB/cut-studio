'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const {createHash}=require('node:crypto');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const run=(tool,args)=>execFileSync(tool,args,{maxBuffer:8*1024*1024,timeout:45000});
const at=7+10/30, prior=6.9,next=7.6,cue=7.8,fps=30;
function make(file){
 const box=(at,color)=>`drawbox=x=0:y=0:w=iw:h=ih:color=${color}:t=fill:enable='gte(n,${at})'`;
 const scene=[box(828,'magenta'),box(912,'lime'),box(936,'cyan'),
  "select='if(lt(n,828),not(mod(n,if(lt(mod(n,240),110),5,13))),eq(n,828)+eq(n,912)+eq(n,936)+eq(n,948)+eq(n,959))'"];
 run(ff,['-v','error','-f','lavfi','-i','color=red:s=160x90:r=120:d=8',
  '-f','lavfi','-i',"aevalsrc=exprs='if(gte(t,7.8),0.4*sin(2*PI*800*t),0)':s=44100:d=8",
  '-vf',scene.join(','),'-fps_mode','passthrough','-c:v','libx265','-threads','1','-preset','ultrafast',
  '-pix_fmt','yuv420p','-x265-params','pools=1:frame-threads=1:log-level=error:bframes=2:scenecut=0:colorprim=bt709:transfer=bt709:colormatrix=bt709',
  '-color_range','tv','-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709',
  '-tag:v','hvc1','-c:a','aac','-movflags','+write_colr+faststart',file]);
}
function times(file){
 const r=JSON.parse(run(fp,['-v','error','-select_streams','v:0','-show_frames','-show_entries','frame=best_effort_timestamp_time','-of','json',file]));
 return r.frames.map(f=>+f.best_effort_timestamp_time);
}
function color(x){const [r,g,b]=x;return r>180&&g<70&&b>180?'magenta':g>180&&b>180&&r<70?'cyan':r>180&&g<70?'red':g>180&&r<70?'lime':'unknown';}
function pixels(f){
 const p=run(ff,['-v','error','-i',f,'-an','-vf','crop=2:2,format=rgb24','-fps_mode','passthrough','-f','rawvideo','-']);
 return Array.from({length:p.length/12},(_,i)=>color(p.subarray(i*12,i*12+3)));
}
function audioCue(file,begin,duration){
 const p=run(ff,['-v','error','-ss',String(begin),'-i',file,'-t',String(duration),'-map','0:a:0','-ac','1','-ar','8000','-f','f32le','-']);
 for(let i=0;i<p.length/4-24;i++){
  let n=0;for(let j=0;j<24;j++)n+=Math.abs(p.readFloatLE((i+j)*4));
  if(n/24>.10)return begin+(i+12)/8000;
 }
 return null;
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const input=path.join(c.store,'held-source.mov');make(input);
  const original=fs.readFileSync(input), origTimes=times(input), origColors=pixels(input);
  const stream=JSON.parse(run(fp,['-v','error','-show_streams','-of','json',input])).streams[0];
  assert.deepEqual([stream.codec_name,stream.codec_tag_string,stream.profile,stream.pix_fmt,stream.color_primaries,stream.color_range],
   ['hevc','hvc1','Main','yuv420p','bt709','tv']);
  assert.equal(origTimes.findLast(t=>t<at),prior);assert.equal(origTimes.find(t=>t>at),next);
  const visualAt=t=>origColors[origTimes.findLastIndex(pts=>pts<=t+1e-6)];
  assert.equal(visualAt(at),'magenta');assert.ok(Math.abs(audioCue(input,7.58,.40)-cue)<.01);
  const post=async(endpoint,body,file)=>{
   const r=await fetch(c.info+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const imported=(await post('api/assets',original,'held-source.mov')).asset;
  assert.ok(imported.previewUrl);
  const media=path.join(c.store,'media'), record=JSON.parse(fs.readFileSync(path.join(media,imported.id+'.json')));
  assert.ok(original.equals(fs.readFileSync(path.join(media,record.filename))));
  const preview=path.join(media,record.previewFilename);
  assert.deepEqual(times(preview),origTimes,'all browser derivative video PTS match source');
  assert.ok(Math.abs(audioCue(preview,7.58,.4)-cue)<.01,'browser AAC compatibility cue retains timing');
  const id='hevc-vfr-cut';
  const edit={version:1,id,name:id,width:1280,height:720,fps,assets:[imported],
   tracks:[{id:'v',type:'visual'}],clips:[{id:'A',trackId:'v',kind:'video',assetId:imported.id,start:0,sourceIn:.3,duration:.5},
     {id:'B',trackId:'v',kind:'video',assetId:imported.id,start:.5,sourceIn:at,duration:.6}]};
  const saved=await post('api/save',edit);
  assert.equal(saved.project.clips[1].sourceIn,at);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
  await p.$eval('.asset-info',e=>e.click());
  await p.waitForFunction(()=>document.querySelector('#source-screen video')?.readyState>=2);
  const sourcePreview=await p.$eval('#source-screen video',async(v,t)=>{
    const sought=new Promise(resolve=>v.addEventListener('seeked',resolve,{once:true}));v.currentTime=t;await sought;
    const cv=document.createElement('canvas');cv.width=cv.height=1;const ctx=cv.getContext('2d');ctx.drawImage(v,0,0,1,1);
    return [v.getAttribute('src'),[...ctx.getImageData(0,0,1,1).data]];
  },at);
  assert.match(sourcePreview[0],/^\/preview\//);assert.equal(color(sourcePreview[1]),'magenta');
  await p.click('#source-close');
  const receipt=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/render');
  await p.click('#project-export');
  const res=await receipt;assert.equal(res.status(),202);
  await p.waitForSelector('#export-link:not([hidden])',{timeout:30000});
  const result=await res.json(),job=await fetch(c.info+'api/render/'+result.id).then(r=>r.json());
  const output=path.join(c.store,'exports',job.filename), frames=pixels(output);
  const oracle=Array.from({length:33},(_,i)=>visualAt(i<15?.3+i/fps:at+(i-15)/fps));
  const programAudio=audioCue(output,.5,.6),event=frames.indexOf('cyan');
  assert.equal(frames.length,33);
  assert.ok(programAudio!==null&&Math.abs(programAudio-(.5+cue-at))<=1/fps);
  if(process.env.CUT_HEVC_VFR_UNPATCHED==='1'){
    assert.equal(job.heldFramePredecessorAdjustments||0,0);
    assert.notEqual(frames[15],oracle[15]);
  }else{
    assert.equal(job.heldFramePredecessorAdjustments,1);
    assert.deepEqual(frames,oracle,'frame-by-frame predecessor oracle');
    assert.ok(Math.abs(programAudio*fps-event)<=1,JSON.stringify({programAudio,event}));
  }
  assert.ok(original.equals(fs.readFileSync(input)));
  assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({sourcePTSCount:origTimes.length,prior,next,cutFrame:frames[15],oracle:oracle[15],
    audio:programAudio,video:event/fps,adjustments:job.heldFramePredecessorAdjustments||0,
    outputPcm:createHash('sha256').update(run(ff,['-v','error','-i',output,'-map','0:a:0','-f','s16le','-'])).digest('hex')}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
