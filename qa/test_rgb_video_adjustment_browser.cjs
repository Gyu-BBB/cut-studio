const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg', py='/opt/homebrew/bin/python3', wait=()=>new Promise(r=>setTimeout(r,100));
const w=1280,h=720,n=12;
const points=[[390,360],[210,265],[890,360],[640,580]];
const ages=[0,4,8,11],tones=[72,105,145,181];
function near(a,b,tol,msg){
 assert.ok(a.every((point,i)=>point.every((channel,k)=>Math.abs(channel-b[i][k])<=tol)),JSON.stringify({msg,a,b}));
}
(async()=>{
 const c=await launch(),p=c.page,headers={'X-Cut-Studio':'local','Content-Type':'application/json'};
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function upload(name,data){
    const r=await fetch(c.info+'api/assets',{method:'POST',headers:{...headers,'Content-Type':'application/octet-stream','X-Filename':name},body:data});
    assert.ok(r.ok,await r.clone().text());return (await r.json()).asset;
  }
  const input=Buffer.concat(Array.from({length:n},(_,i)=>Buffer.alloc(96*64*3,tones[Math.floor(i/3)])));
  const file=path.join(c.store,'qualified-cfr.mp4');
  execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgb24','-video_size','96x64','-framerate','30','-i','pipe:0',
   '-vf','scale=in_range=full:out_range=tv:out_color_matrix=bt709,setsar=1','-c:v','libx264','-pix_fmt','yuv420p',
   '-color_range','tv','-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709','-bsf:v','h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1:video_full_range_flag=0','-threads','1',file],{input});
  const raw=fs.readFileSync(file),video=await upload('qualified-cfr.mp4',raw);
  assert.deepEqual(video.rgbVideoSource,{fps:30,frames:n},JSON.stringify(video));
  const legacyFile=path.join(c.store,'not-certified.mp4');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=c=gray:s=96x64:r=30','-t','0.4','-c:v','libx264','-pix_fmt','yuv420p',legacyFile]);
  const unknown=await upload('not-certified.mp4',fs.readFileSync(legacyFile));
  assert.equal(unknown.rgbVideoSource,undefined);
  const png=await p.evaluate(()=>{
    const a=document.createElement('canvas');a.width=160;a.height=90;
    const g=a.getContext('2d');g.fillStyle='#12a8c0';g.fillRect(0,0,a.width,a.height);return a.toDataURL().split(',')[1];
  });
  const still=await upload('outside-scope.png',Buffer.from(png,'base64'));
  const tracks=[{id:'adj',name:'Target video',type:'visual'},{id:'peer',name:'Other video',type:'visual'},
                {id:'still',name:'Artwork',type:'visual'},{id:'ctl',name:'RGB Control',type:'visual'}];
  const clips=[{id:'a',assetId:video.id,trackId:'adj',kind:'video',start:0,duration:.4,sourceIn:0,x:.3046875,y:.5,scale:.4},
    {id:'b',assetId:video.id,trackId:'peer',kind:'video',start:0,duration:.4,sourceIn:0,x:.6953125,y:.5,scale:.4},
    {id:'graphic',assetId:still.id,trackId:'still',kind:'image',start:0,duration:.4,x:.5,y:.805,scale:.18}];
  const project={version:1,id:'rgb-video',name:'RGB video fixture',width:w,height:h,fps:30,tracks,assets:[video,unknown,still],clips};
  const create=await fetch(c.info+'api/save',{method:'POST',headers,body:JSON.stringify(project)});assert.ok(create.ok,await create.clone().text());
  await p.click('#project-open');await p.waitForSelector('#project-list button');
  await p.$$eval('#project-list button',rows=>rows.find(x=>x.textContent.includes('RGB video fixture')).click());
  const selected='.tl-clip[data-clip-id=a]';await p.waitForSelector(selected);
  const preview=()=>p.$eval('#viewer-canvas',(a,xy)=>{
    const g=a.getContext('2d');return xy.map(([x,y])=>[...g.getImageData(x,y,1,1).data].slice(0,3));
  },points);
  async function seek(frame,tone,adjusted){
    await p.$eval(selected,e=>e.focus());await p.keyboard.press('Enter');
    for(let i=0;i<frame;i++)await p.keyboard.press('ArrowRight');
    await p.waitForFunction((p,t,a)=>{
      const g=document.querySelector('#viewer-canvas').getContext('2d'),k=[...g.getImageData(...p[0],1,1).data];
      return Math.abs(k[0]-(t+(a?30:0)))<5&&Math.abs(k[1]-(t-(a?20:0)))<5&&Math.abs(k[2]-(t+(a?10:0)))<5;
    },{timeout:5000},points,tone,adjusted);
    const r=await preview();assert.deepEqual(r[3],[18,168,192]);return r;
  }
  const before=[];
  for(let i=0;i<ages.length;i++)before.push(await seek(ages[i],tones[i],false));
  await p.click('#adjustment-color-open');await p.select('#adjustment-owner','ctl');await p.select('#adjustment-target','adj');
  for(const [key,v] of Object.entries({red:30,green:-20,blue:10,x:25,y:25,width:50,height:50}))
    await p.$eval('#adjustment-'+key,(e,v)=>e.value=String(v),v);
  await p.click('#adjustment-video');await p.click('#adjustment-apply');
  const after=[];
  for(let i=0;i<ages.length;i++){
    const current=await seek(ages[i],tones[i],true);after.push(current);
    for(const j of [1,2,3])assert.deepEqual(current[j],before[i][j]);
    assert.deepEqual(current[0],before[i][0].map((v,j)=>v+[30,-20,10][j]));
  }
  await seek(0,tones[0],true);
  await p.evaluate(()=>{
    window.rgbPlaybackTrace=[];const start=performance.now(),g=document.querySelector('#viewer-canvas').getContext('2d');
    const sample=()=>{window.rgbPlaybackTrace.push(g.getImageData(390,360,1,1).data[0]);
      if(performance.now()-start<760)requestAnimationFrame(sample);};requestAnimationFrame(sample);
  });
  await p.click('#playback-toggle');
  await p.waitForFunction(()=>window.rgbPlaybackTrace.some(x=>x>=206),{timeout:4000});
  await p.waitForFunction(()=>document.querySelector('#playback-rate').dataset.direction==='stopped');
  assert.ok(await p.evaluate(()=>window.rgbPlaybackTrace.some(x=>x>=99&&x<=105)&&window.rgbPlaybackTrace.some(x=>x>=168&&x<=181)));
  const response=p.waitForResponse(r=>r.url().endsWith('/api/save')&&r.request().method()==='POST');
  await p.click('#project-save');assert.ok((await response).ok());
  await p.waitForFunction(()=>!document.querySelector('#project-save').disabled);
  const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects','rgb-video.cutstudio.json')));
  assert.equal(saved.trackColorAdjustment.includeVideo,true);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector(selected);assert.deepEqual(await seek(8,145,true),after[2]);
  const sample=(raw,frame)=>points.map(([x,y])=>[...raw.subarray((frame*w*h+y*w+x)*3,(frame*w*h+y*w+x)*3+3)]);
  async function run(where,data){
    const first=await fetch(c.info+where,{method:'POST',headers,body:JSON.stringify(data)});
    assert.equal(first.status,202,await first.clone().text());const id=(await first.json()).id;
    for(let i=0;i<160;i++){
      const job=await (await fetch(c.info+'api/render/'+id)).json();
      assert.notEqual(job.state,'failed',job.error);
      if(job.state==='complete')return path.join(c.store,'exports',job.filename);
      await wait();
    }
    throw Error('render timeout');
  }
  const movie=await run('api/render',saved);
  const decoded=execFileSync(ff,['-v','error','-i',movie,'-frames:v',String(n),'-pix_fmt','rgb24','-f','rawvideo','-'],{maxBuffer:w*h*3*(n+1)});
  assert.equal(decoded.length,w*h*3*n);
  const off={...saved,trackColorAdjustment:{...saved.trackColorAdjustment,includeVideo:false}};
  const seq=await run('api/render-range',{...saved,exportRange:{in:0,out:.4},exportFormat:'pngSequence'});
  const zero=await run('api/render-range',{...off,exportRange:{in:0,out:.4},exportFormat:'pngSequence'});
  const maxima=[];
  for(const [i,f] of ages.entries()){
    const decodedFrame=sample(decoded,f);near(decodedFrame,after[i],8,'MP4 comparison '+f);
    const get=(z,key)=>{
      const dst=path.join(c.store,'frame-'+key+'-'+f+'.png');
      execFileSync(py,['-c','import sys,pathlib,zipfile; z=zipfile.ZipFile(sys.argv[1]); assert len(z.namelist())==12; pathlib.Path(sys.argv[2]).write_bytes(z.read(sys.argv[3]))',z,dst,'frame_'+String(f).padStart(8,'0')+'.png']);
      return sample(execFileSync(ff,['-v','error','-i',dst,'-pix_fmt','rgb24','-frames:v','1','-f','rawvideo','-'],{maxBuffer:w*h*3+65536}),0);
    };
    const on=get(seq,'on'),off=get(zero,'off');
    near(on,after[i],6,'sequence comparison '+f);
    for(const j of [1,2,3])assert.deepEqual(on[j],off[j]);
    assert.notDeepEqual(on[0],off[0]);
    maxima.push(Math.max(...decodedFrame.flatMap((p,j)=>p.map((v,k)=>Math.abs(v-after[i][j][k])))));
  }
  for(const patch of [{assetId:unknown.id},{sourceIn:1/30}]) {
    const blocked=await fetch(c.info+'api/render',{method:'POST',headers,body:JSON.stringify({...saved,clips:[{...saved.clips[0],...patch},...saved.clips.slice(1)]})});
    assert.equal(blocked.status,400);assert.match((await blocked.json()).error,/같은 FPS/);
  }
  const zip=await fetch(c.info+'api/package/export',{method:'POST',headers,body:JSON.stringify(saved)});
  assert.ok(zip.ok,await zip.clone().text());
  const imported=await fetch(c.info+'api/package/import',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/zip'},body:await zip.arrayBuffer()});
  assert.ok(imported.ok,await imported.clone().text());const reread=(await imported.json()).project;
  assert.ok(reread.trackColorAdjustment.includeVideo);
  const match=reread.assets.find(a=>a.id===reread.clips[0].assetId);
  assert.notEqual(match.id,video.id);assert.deepEqual(match.rgbVideoSource,video.rgbVideoSource);
  assert.deepEqual(fs.readFileSync(path.join(c.store,'media',video.id+'.mp4')),raw);assert.deepEqual(c.errors,[]);
  console.log('COL-10 Mac Chrome CFR RGB: start/middle/last frames remained moving; outside pixels exact and source original unchanged.',{tones,mp4Max:maxima});
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
