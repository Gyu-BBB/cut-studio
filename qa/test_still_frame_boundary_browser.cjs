const assert=require('node:assert/strict'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg';
(async()=>{
 const c=await launch(),p=c.page,headers={'X-Cut-Studio':'local','Content-Type':'application/json'};
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const colors=[[32,163,84],[208,32,64],[228,182,27]],assets=[];
  for(const [i,rgb] of colors.entries()){
   const b64=await p.evaluate(color=>{
    const a=document.createElement('canvas');a.width=64;a.height=36;
    const g=a.getContext('2d');g.fillStyle='rgb('+color.join(',')+')';g.fillRect(0,0,64,36);return a.toDataURL().split(',')[1];
   },rgb);
   const upload=await fetch(c.info+'api/assets',{method:'POST',headers:{...headers,'Content-Type':'application/octet-stream','X-Filename':'edge-'+i+'.png'},body:Buffer.from(b64,'base64')});
   assert.ok(upload.ok);assets.push((await upload.json()).asset);
  }
  for(const fps of [30,25]){
   const clips=[[0,2,0],[2,3,1],[7,3,1],[10,2,2]].map(([start,len,asset],i)=>({
     id:'c'+i,trackId:'v',kind:'image',assetId:assets[asset].id,start:start/fps,duration:len/fps}));
   const project={version:1,id:'exact-still-'+fps,name:'Exact still '+fps,width:1280,height:720,fps,
    tracks:[{id:'v',name:'Visual',type:'visual'}],assets,clips};
   const submitted=await fetch(c.info+'api/render',{method:'POST',headers,body:JSON.stringify(project)});
   assert.equal(submitted.status,202,await submitted.clone().text());const id=(await submitted.json()).id;
   let file;
   for(let i=0;i<140&&!file;i++){
    const r=await (await fetch(c.info+'api/render/'+id)).json();
    assert.notEqual(r.state,'failed',r.error);if(r.state==='complete')file=path.join(c.store,'exports',r.filename);
    else await new Promise(r=>setTimeout(r,100));
   }
   assert.ok(file);
   const raw=execFileSync(ff,['-v','error','-i',file,'-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','-']);
   assert.equal(raw.length,12*2*2*3);
   const all=Array.from({length:12},(_,i)=>[...raw.subarray(i*12,i*12+3)]);
   const wanted=[0,0,1,1,1,-1,-1,1,1,1,2,2].map(i=>colors[i]??[0,0,0]);
   assert.ok(all.every((p,i)=>p.every((v,k)=>Math.abs(v-wanted[i][k])<=5)),JSON.stringify({fps,all,wanted}));
   console.log('Exact still MP4 first to final frames',fps,all);
  }
  assert.deepEqual(c.errors,[]);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
