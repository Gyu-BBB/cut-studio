'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const run=(tool,args,input)=>execFileSync(tool,['-v','error',...args],{input,maxBuffer:5*1024*1024,timeout:30000});
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const file=path.join(c.store,'hour-df.mp4'),w=320,h=180,n=16,shade=i=>25+(i*37)%191;
  const raw=Buffer.alloc(w*h*3*n);
  for(let i=0;i<n;i++)raw.fill(shade(i),i*w*h*3,(i+1)*w*h*3);
  run(ff,['-f','rawvideo','-pixel_format','rgb24','-s',w+'x'+h,'-r','30000/1001','-i','-','-vf','setsar=1',
   '-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-bf','2','-video_track_timescale','30000','-movie_timescale','30000',
   '-color_range','tv','-colorspace','bt709','-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709',
   '-movflags','+write_colr','-timecode','00:59:59;28',file],raw);
  const original=fs.readFileSync(file);
  await p.goto(c.info+'fractional-workbench.html',{waitUntil:'networkidle0'});
  await p.click('#frac-new');await p.waitForFunction(()=>document.querySelector('#frac-id').value.length===32);
  const id=await p.$eval('#frac-id',e=>e.value),read=()=>fetch(c.info+'api/fractional/projects/'+id).then(r=>r.json()).then(x=>x.project);
  const applyTc=async label=>{
   await p.$eval('#frac-start-tc',(e,v)=>e.value=v,label);await p.click('#frac-start-apply');
  };
  await applyTc('00:01:00;01');assert.match(await p.$eval('#frac-status',e=>e.textContent),/올바른/);
  await applyTc('23:59:59;28');assert.match(await p.$eval('#frac-clock',e=>e.textContent),/23:59:59;28/);
  await (await p.$('#frac-upload')).uploadFile(file);
  const waitFor=(label,index)=>p.waitForFunction((label,index)=>{
   const clock=document.querySelector('#frac-source-clock').textContent;
   return clock.startsWith(label+' · '+index+' ·');
  },{timeout:6000},label,index);
  const next=async(label,n)=>{
   await p.waitForFunction(()=>!document.querySelector('#frac-source-next').disabled);
   await p.$eval('#frac-source-next',e=>e.click());
   try{await waitFor(label,n);}catch(err){throw Error(JSON.stringify({label,n,seen:await p.evaluate(()=>{
    const v=document.querySelector('#frac-source-preview');
    return {clock:document.querySelector('#frac-source-clock').textContent,t:v.currentTime,ready:v.readyState,seeking:v.seeking};
   })}),{cause:err});}
  };
  async function readPixel(expected){
   const actual=await p.$eval('#frac-source-preview',v=>{
    const canvas=document.createElement('canvas');canvas.width=canvas.height=1;
    const x=canvas.getContext('2d');x.drawImage(v,0,0,1,1);return x.getImageData(0,0,1,1).data[0];
   });
   assert.ok(Math.abs(actual-shade(expected))<=4,{expected,actual});
  }
  await waitFor('00:59:59;28',0);
  await next('00:59:59;29',1);await next('01:00:00;00',2);await readPixel(2);
  await p.click('#frac-source-in');assert.equal(await p.$eval('#frac-add',e=>e.disabled),true);
  for(let j=3;j<=6;j++)await next('01:00:00;0'+(j-2),j);
  await readPixel(6);await p.click('#frac-source-out');await p.click('#frac-add');
  // Out is exclusive: frame 6 begins the next cut, not the first cut's tail.
  await p.click('#frac-source-in');
  for(let j=7;j<=9;j++)await next('01:00:00;0'+(j-2),j);
  await readPixel(9);await p.click('#frac-source-out');await p.click('#frac-add');
  assert.match(await p.$eval('#frac-cuts tr:nth-child(2) td:nth-child(2)',e=>e.textContent),/00:00:00;02/);
  assert.match(await p.$eval('#frac-clock',e=>e.textContent),/00:00:00;05/);
  const save=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/fractional/save');
  await p.click('#frac-save');const ack=await save;if(!ack.ok())throw Error(await ack.text());
  const saved=await read(),assetId=saved.cuts[0].assetId;
  assert.equal(saved.startTimecode,'23:59:59;28');assert.deepEqual(saved.cuts,[{assetId,sourceInFrame:2,lengthFrames:4},{assetId,sourceInFrame:6,lengthFrames:3}]);
  const invalid=await fetch(c.info+'api/fractional/save',{method:'POST',headers:{'Content-Type':'application/json','X-Cut-Studio':'local'},
   body:JSON.stringify({...saved,startTimecode:'00:01:00;01'})});
  assert.equal(invalid.status,400);
  await p.reload({waitUntil:'networkidle0'});await p.click('#frac-open');await p.waitForSelector('#frac-cuts tr:nth-child(2)');
  assert.equal(await p.$eval('#frac-start-tc',e=>e.value),'23:59:59;28');
  await p.$eval('#frac-cuts tr:nth-child(2) td:last-child button:nth-last-child(2)',e=>e.click());
  await waitFor('00:59:59;28',0);
  const response=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/fractional/render');
  await p.click('#frac-render');const result=await response;if(!result.ok())throw Error(await result.text());
  const out=path.join(c.store,'hour-cut.mp4');fs.writeFileSync(out,await result.buffer());
  const decoded=run(ff,['-i',out,'-vf','format=rgb24,crop=1:1:160:90','-threads','1','-f','rawvideo','-']);
  assert.equal(decoded.length,21);
  for(let i=0;i<7;i++)assert.ok(Math.abs(decoded[i*3]-shade(i+2))<=4,{i,actual:decoded[i*3]});
  const meta=JSON.parse(run(fp,['-show_frames','-show_streams','-of','json',out]));
  assert.equal(meta.streams.length,2);
  const [picture,track]=meta.streams;
  assert.deepEqual([picture.start_pts,picture.tags.timecode], [0,'23:59:59;28']);
  assert.deepEqual([track.codec_tag_string,track.avg_frame_rate,track.time_base,track.start_pts,track.duration_ts,track.nb_frames,track.tags.timecode],
   ['tmcd','30000/1001','1/30000',0,7007,'1','23:59:59;28']);
  const tags=JSON.parse(run(fp,['-select_streams','d:0','-show_packets','-show_data','-of','json',out])).packets;
  assert.equal(tags.length,1);
  assert.deepEqual([tags[0].pts,tags[0].duration,tags[0].size],[0,7007,'4']);
  assert.equal(fs.readFileSync(out).readUInt32BE(Number(tags[0].pos)),2589406);
  assert.equal((await fetch(c.info+'api/fractional/projects/extra/'+id)).status,404);
  const forged=await fetch(c.info+'api/fractional/save',{method:'POST',headers:{'Content-Type':'application/json',
   'X-Cut-Studio':'local','Origin':'https://external.example'},body:JSON.stringify(saved)});
  assert.equal(forged.status,403);
  assert.deepEqual(meta.frames.map(x=>[x.best_effort_timestamp,x.duration]),Array.from({length:7},(_,i)=>[i*1001,1001]));
  assert.deepEqual(fs.readFileSync(file),original);assert.deepEqual(await read(),saved);assert.deepEqual(c.errors,[]);
  console.log('Native source DF hour transition used actual decoded frames 2,6,9; trims [2,6)/[6,9), project DF wrap and exact output 7 frame identities / 1001-tick cadence.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
