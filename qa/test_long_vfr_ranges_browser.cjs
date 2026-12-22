'use strict';
const assert=require('node:assert/strict'), fs=require('node:fs'),path=require('node:path');
const {launch}=require('./test_audio_meter_browser.cjs'),{execFileSync}=require('node:child_process');
const ff='/opt/homebrew/bin/ffmpeg',fp='/opt/homebrew/bin/ffprobe',fps=30, step=1600,n=8;
const run=(tool,args)=>execFileSync(tool,['-v','error',...(tool===ff?['-nostdin']:[]),...args],{timeout:30000,maxBuffer:12*1024*1024});
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const input=path.join(c.store,'long-events.mp4');
  run(ff,['-f','lavfi','-i',"nullsrc=s=96x54:r=4:d=301,geq=lum='if(mod(floor(N/pow(2,floor(X/12))),2),200,37)':cb=128:cr=128",
   '-f','lavfi','-i','aevalsrc=.12*sin(2*PI*(113*t+17*sin(0.9*t)))*(.55+.45*sin(2.3*t)):s=48000:d=301',
   '-vf',"select=not(eq(mod(n\\,8)\\,1))",'-fps_mode','vfr','-c:v','libx264','-preset','ultrafast','-g','10','-bf','2',
   '-threads','1','-c:a','aac','-b:a','96k','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
   '-movflags','+faststart',input]);
  const raw=fs.readFileSync(input);
  const frames=JSON.parse(run(fp,['-select_streams','v:0','-show_frames','-show_entries',
    'frame=best_effort_timestamp_time','-of','json',input])).frames.map(f=>Number(f.best_effort_timestamp_time));
  const decodeIds=(file,filter)=>[...run(ff,['-i',file,'-map','0:v:0','-vf',filter,'-pix_fmt','gray',
    '-fps_mode','passthrough','-f','rawvideo','-'])].reduce((ids,pixel,i,a)=>{
      if(i%8===0)ids.push(a.slice(i,i+8).reduce((sum,b,bit)=>sum+(b>115?1<<bit:0),0));return ids;
    },[]);
  const originalIds=decodeIds(input,'scale=8:1:flags=area');
  assert.equal(originalIds.length,frames.length);
  const post=async(route,body,file)=>{
   const r=await fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local',
     'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':path.basename(file)}:{})},
     body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const {asset}=await post('assets',raw,input);assert.equal(asset.integerVfrSeek,true);
  const findJob=async receipt=>p.waitForFunction(async id=>{
    const j=await fetch('/api/render/'+id).then(r=>r.json());return ['complete','failed'].includes(j.state)?j:false;
   },{timeout:21000,polling:100},receipt.id).then(x=>x.jsonValue());
  const stats=[];
  for(const at of [39,4513,9013]){
   const id='long-range-'+at,project={id,name:id,version:1,width:1280,height:720,fps,assets:[asset],
    tracks:[{id:'v',name:'V',type:'visual'}],
    clips:[{id:'cut',kind:'video',trackId:'v',assetId:asset.id,start:0,sourceIn:at/30,duration:n/30}]};
   await post('save',project);
   await p.goto(c.info,{waitUntil:'domcontentloaded'});
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'domcontentloaded'});
   await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
   await p.$eval('.asset-card[data-asset-id="'+asset.id+'"] .asset-info',e=>e.click());
   await p.waitForSelector('#source-overlay[open]');
   const time=(at+.05)/fps;
   const shown=await p.$eval('#source-screen video',async(v,t)=>{
    await new Promise((resolve,reject)=>{
     const timeout=setTimeout(()=>reject(Error('source frame unavailable')),3000);
     v.requestVideoFrameCallback((_,metadata)=>{clearTimeout(timeout);resolve(metadata.mediaTime);});
     v.currentTime=t;
    }).then(time=>v.dataset.lastPresented=time);
    return Number(v.dataset.lastPresented);
   },time);
   const expectedAt=t=>frames.findLastIndex(x=>x<=t+1e-7);
   assert.ok(Math.abs(shown-frames[expectedAt(time)])<0.000002,JSON.stringify({shown,time,expected:frames[expectedAt(time)]}));
   await p.click('#source-close');await p.waitForFunction(()=>!document.querySelector('#source-overlay').open);
   const result=await findJob(await post('render',{...project,exportFormat:'mp4'}));
   assert.equal(result.state,'complete',JSON.stringify(result));
   const resultFile=path.join(c.store,'exports',result.filename);
   const preview=decodeIds(resultFile,'scale=8:1:flags=area');
   const expected=Array.from({length:n},(_,i)=>originalIds[expectedAt((at+i)/fps)]);
   const wav=await findJob(await post('render',{...project,exportFormat:'wavPcm24'}));
   assert.equal(wav.state,'complete',JSON.stringify(wav));
   const pwm=run(ff,['-i',path.join(c.store,'exports',wav.filename),'-c:a','pcm_s24le','-f','s24le','-']);
   const reference=run(ff,['-i',input,'-vn','-af','atrim=start_sample='+(at*step)+':end_sample='+((at+n)*step),
     '-c:a','pcm_f32le','-f','f32le','-']);
   assert.equal(pwm.length,n*step*6);assert.equal(reference.length,n*step*4);
   let worst=0, rmse=0;
   for(let i=0;i<n*step;i++){
    const e=Math.round(reference.readFloatLE(i*4)*(1<<23)/.97*Math.SQRT1_2);
    const difference=pwm.readIntLE(i*6,3)-e;
    worst=Math.max(worst,Math.abs(difference));rmse+=difference**2;
   }
   const mp4audio=run(ff,['-i',resultFile,'-vn','-c:a','pcm_f32le','-f','f32le','-']);
   let best=[Infinity,0];
   for(let offset=-12;offset<=12;offset++){
    let sum=0;
    for(let i=1600;i<(n-2)*step;i++){
     const e=reference.readFloatLE(i*4)/.97*Math.SQRT1_2;
     sum+=(mp4audio.readFloatLE((i+offset)*8)-e)**2;
    }
    if(sum<best[0])best=[sum,offset];
   }
   const loss=best[0]/((n-3)*step);
   assert.ok(Math.abs(best[1])<=1&&loss<0.00001,JSON.stringify({at,best,loss}));
   stats.push({at,preview,expected,shown,heldFrame:frames[expectedAt(time)],worst,aacOffset:best[1],aacLoss:loss,rmse:Math.sqrt(rmse/(n*step)),
     adjustments:result.heldFramePredecessorAdjustments});
  }
  assert.deepEqual(fs.readFileSync(input),raw);
  console.log(JSON.stringify(stats));
  for(const s of stats){assert.deepEqual(s.preview,s.expected);assert.ok(s.worst<=2,JSON.stringify(s));}
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
