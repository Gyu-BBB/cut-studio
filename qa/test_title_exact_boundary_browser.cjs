'use strict';
// Regression: ordinary static CFR title generator must appear on every
// whole frame in its half-open timeline interval, not rounded seconds.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const id='title-integer-boundary', project={id,name:id,version:1,width:1280,height:720,fps:30,assets:[],
   tracks:[{id:'v1',type:'visual',name:'Titles'}], clips:[[1,5],[7,4]].map(([start,duration],i)=>({
    id:'title-'+i,kind:'text',trackId:'v1',start:start/30,duration:duration/30,sourceIn:0,
    text:'FRAME CLOCK',color:'#ee6633',fontFamily:'Georgia',fontSize:100,textAlign:'center',lineSpacing:8
   }))};
  const saved=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(project)});
  assert.ok(saved.ok,await saved.text());
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind=text]').length===2);
  await p.click('#project-export');
  await p.waitForFunction(()=>!document.querySelector('#export-link').hidden,{timeout:45000});
  const file=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
  const data=execFileSync(ff,['-v','error','-nostdin','-threads','1','-i',file,'-map','0:v:0',
    '-vf','scale=160:90,format=rgb24','-f','rawvideo','-'],{timeout:25000});
  const stride=160*90*3;
  assert.equal(data.length,11*stride);
  const seen=Array.from({length:11},(_,i)=>data.subarray(i*stride,(i+1)*stride).some(v=>v>40));
  assert.deepEqual(seen,[false,true,true,true,true,true,false,true,true,true,true]);
  assert.deepEqual(c.errors,[]);
  console.log('Static native title integer boundaries: 1–5 and 7–10 exactly, with 0 and 6 black.');
 }finally{await c.cleanup();}
})().catch(err=>{console.error(err);process.exitCode=1;});
