'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const run=(...args)=>execFileSync(ff,['-v','error',...args],{maxBuffer:4*1024*1024,timeout:30000});
const rounds=process.argv.includes('--inspect')?null:true;
(async()=>{
 const c=await launch(),p=c.page,id='exact-cut-boundary';
 try{
  const input=path.join(c.store,'cut-ids.mp4'),w=160,h=90,frames=20;
  const raw=Buffer.alloc(w*h*3*frames,32);
  for(let i=0;i<frames;i++)for(let y=0;y<h;y++)for(let j=0;j<5;j++){
   if(!((i+1)&(1<<j)))continue;
   const k=(i*w*h+y*w+10+25*j)*3;raw.fill(224,k,k+13*3);
  }
  execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgb24','-s','160x90','-r','30','-i','-',
    '-c:v','libx264','-pix_fmt','yuv420p','-threads','1',input],{input:raw});
  const bytes=fs.readFileSync(input);
  const request=(route,data,file)=>fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?data:JSON.stringify(data)});
  const upload=await request('api/assets',bytes,'cut-ids.mp4');assert.ok(upload.ok);
  const {asset}=await upload.json();assert.deepEqual(asset.reverseSource,{fps:30,frames});
  const tests=[
   {name:'plain frame2, source6',at:2,src:6},
   {name:'gray effect frame2, source6',at:2,src:6,fx:true},
   {name:'gray effect frame1, source6',at:1,src:6,fx:true},
   {name:'gray effect frame2, source0',at:2,src:0,fx:true},
   {name:'gray effect frame1, source0',at:1,src:0,fx:true},
  ];
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  for(const row of tests){
   const count=8;
   const clip={id:'c',kind:'video',trackId:'v',assetId:asset.id,start:row.at/30,sourceIn:row.src/30,duration:count/30,
     scale:.125,...(row.fx?{effects:[{type:'photoGray',enabled:true}]}:{})};
   const saved=await request('api/save',{version:1,id,name:id,width:1280,height:720,fps:30,
     tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],clips:[clip]});
   assert.ok(saved.ok,await saved.clone().text());
   await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id="c"]');
   await p.click('#project-export');
   await p.waitForFunction(()=>!document.querySelector('#export-link').hidden,{timeout:30000});
   const file=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   const out=run('-i',file,'-an','-vf','format=rgb24,crop=160:1:560:360','-threads','1','-f','rawvideo','-');
   assert.equal(out.length,(row.at+count)*160*3,row.name);
   const actual=Array.from({length:row.at+count},(_,f)=>[16,41,66,91,116]
    .reduce((acc,i,j)=>acc+((out[(f*160+i)*3]>130?1:0)<<j),0));
   const expected=[...Array(row.at).fill(0),...Array.from({length:count},(_,i)=>row.src+i+1)];
   console.log(row.name,JSON.stringify({actual,expected}));
   if(rounds)assert.deepEqual(actual,expected,row.name);
  }
  assert.deepEqual(c.errors,[]);
  assert.deepEqual(fs.readFileSync(input),bytes);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
