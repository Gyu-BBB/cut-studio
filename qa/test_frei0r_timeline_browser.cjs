// Run in a disposable Cut Studio checkout with the pinned local Frei0r bundle.
const {launch}=require('./test_audio_meter_browser.cjs');
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const crashQA=process.env.CUT_STUDIO_QA_DISPOSABLE_FREI0R==='1';
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3',repo=path.resolve(__dirname,'..');
const reg=path.join(repo,'.frei0r-invert0r-v1'),receipt=path.join(reg,'receipt.json');
const w=32,h=16,W=1280,H=720,at=2,fps=30;
const coords=[[614,352],[630,352],[646,352],[662,352]], rawColors=[[210,25,75,255],[20,150,60,128],[30,80,190,0],[50,110,130,255]];
const expected=rawColors.map(([r,g,b,a])=>[a?255-r:0,a?255-g:0,a?255-b:0,a]);
const raw=Buffer.alloc(w*h*4);for(let y=0;y<h;y++)for(let x=0;x<w;x++)raw.set(rawColors[x>>3],(y*w+x)*4);
const source=execFileSync(py,['-B','-c','import sys,native_tone as m; sys.stdout.buffer.write(m.encode(32,16,None,sys.stdin.buffer.read()))'],{cwd:repo,input:raw});
const NEAR=(actual,ref,t)=>assert.ok(Math.abs(actual-ref)<=t,JSON.stringify({actual,ref,t}));
(async()=>{
 assert.ok(!fs.existsSync(reg),'Use disposable checkout without an active registration');
 let built=false;
 const c=await launch(),p=c.page;
 try{
  const send=async(route,value,name)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
    body:name?value:JSON.stringify(value)});
   return {status:r.status,data:await r.json()};
  };
  const upload=await send('api/assets',source,'selection.png');assert.equal(upload.status,201);
  const beforeMedia=fs.readdirSync(path.join(c.store,'media')).sort();
  const asset=upload.data.asset,id='frei0r-still-timeline';
  const clip={id:'v',trackId:'v',assetId:asset.id,kind:'image',start:at/fps,duration:3/fps,scale:.05};
  const project={version:1,id,name:id,width:W,height:H,fps,tracks:[{id:'v',name:'Video',type:'visual'}],
    clips:[clip],assets:[asset],exportRange:{in:at/fps,out:(at+3)/fps}};
  assert.ok((await send('api/save',project)).status<300);
  const disk=path.join(c.store,'projects',id+'.cutstudio.json'),get=()=>JSON.parse(fs.readFileSync(disk)).clips[0];
  const select=async()=>{
   await p.waitForSelector('.tl-clip[data-clip-id=v]');
   await p.focus('.tl-clip[data-clip-id=v]');await p.keyboard.press('Enter');
  };
  const seek=async frame=>{
   const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{
     const r=e.getBoundingClientRect(),zoom=Number(document.querySelector('#timeline-zoom').value);
     return [r.left+t*zoom,r.top+r.height/2];
   },frame/fps);
   await p.mouse.click(...xy);
  };
  const open=async()=>{
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
   await select();await seek(at);
  };
  const viewExpected=rgb=>p.waitForFunction((xy,color)=>{
   const d=document.querySelector('#viewer-canvas').getContext('2d').getImageData(...xy,1,1).data;
   return color.every((x,i)=>Math.abs(d[i]-x)<=2);
  },{timeout:5000},coords[0],rgb);
  await p.goto(c.info,{waitUntil:'networkidle0'});await open();await viewExpected(rawColors[0].slice(0,3));
  const toggle=()=>p.click('#frei0r-still-toggle');
  await toggle();
  await p.waitForFunction(()=>/적용하지 않았어요|No change was made/.test(document.querySelector('#frei0r-still-status').textContent));
  assert.equal(await p.$eval('#frei0r-still-toggle',e=>e.checked),false);
  assert.ok(!get().frei0rStillInvert);
  execFileSync(py,['-B','frei0r_local.py','--register'],{cwd:repo});built=true;
  await toggle();await viewExpected(expected[0].slice(0,3));
  await p.waitForFunction(()=>document.querySelector('#frei0r-still-toggle').checked,{timeout:5000});
  await toggle();await viewExpected(rawColors[0].slice(0,3));
  await p.click('#undo');await viewExpected(expected[0].slice(0,3));
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await save;
  assert.equal(get().frei0rStillInvert,true);assert.equal(get().assetId,asset.id);assert.equal(get().scale,.05);
  const bad=await send('api/save',{...project,clips:[{...clip,frei0rStillInvert:true,lutId:'unsupported'}]});
  assert.equal(bad.status,400);assert.equal(get().frei0rStillInvert,true);
  await open();await viewExpected(expected[0].slice(0,3));
  const exportFile=async button=>{
   const old=await p.$eval('#export-link',e=>e.getAttribute('href'));await p.click(button);
   await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old||document.querySelector('#project-status').dataset.state==='error';},{timeout:20000},old);
   const filename=await p.$eval('#export-link',n=>n.getAttribute('href'));
   assert.notEqual(filename,old,await p.$eval('#project-status',n=>n.textContent));
   return path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  };
  const mp4=await exportFile('#project-export');
  const video=execFileSync(ff,['-v','error','-i',mp4,'-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],{maxBuffer:30*1024**2});
  assert.equal(video.length,(at+3)*W*H*4);
  for(let ix=0;ix<3;ix++)for(let ch=0;ch<3;ch++)NEAR(video[(((at+ix)*H+352)*W+614)*4+ch],expected[0][ch],4);
  await p.click('#sequence-marks');const zip=await exportFile('#range-png-sequence');
  const png=execFileSync(py,['-c','import sys,zipfile; z=zipfile.ZipFile(sys.argv[1]); sys.stdout.buffer.write(z.read(sorted(n for n in z.namelist() if n.endswith(".png"))[0]))',zip]);
  const rgba=execFileSync(ff,['-v','error','-i','-','-pix_fmt','rgba','-f','rawvideo','-'],{input:png,maxBuffer:6*1024**2});
  for(let i=0;i<coords.length;i++)for(let ch=0;ch<4;ch++){
   const [x,y]=coords[i];NEAR(rgba[(y*W+x)*4+ch],expected[i][ch],1);
  }
  assert.deepEqual(Buffer.from(await (await fetch(c.info.slice(0,-1)+asset.url)).arrayBuffer()),source);
  assert.deepEqual(fs.readdirSync(path.join(c.store,'media')).sort(),beforeMedia);
  const savedReceipt=fs.readFileSync(receipt);fs.writeFileSync(receipt,'{}');
  try{
   await open();
   await p.waitForFunction(()=>document.querySelector('#project-status').dataset.state==='error');
   const pixel=await p.evaluate(xy=>Array.from(document.querySelector('#viewer-canvas').getContext('2d').getImageData(...xy,1,1).data),coords[0]);
   assert.deepEqual(pixel,[0,0,0,255]);
   const exports=fs.readdirSync(path.join(c.store,'exports'));
   const [queued]=await Promise.all([
    p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/render'),
    p.click('#project-export'),
   ]);
   assert.equal(queued.status(),202);const {id:token}=await queued.json();
   let status;
   for(let attempt=0;attempt<100;attempt++){
    status=await (await fetch(c.info+'api/render/'+token)).json();
    if(['failed','complete'].includes(status.state))break;
    await new Promise(r=>setTimeout(r,100));
   }
   assert.equal(status.state,'failed',JSON.stringify(status));
   assert.match(status.error,/Frei0r.*원본으로 바꾸지 않았어요/u);
   assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')),exports);
  }finally{fs.writeFileSync(receipt,savedReceipt);}
  if(crashQA){
   const real=fs.realpathSync(repo), root=fs.realpathSync(require('node:os').tmpdir());
   assert.ok(real.startsWith('/private/tmp/')||real.startsWith(root+'/'));
   const worker=path.join(repo,'native','frei0r_invert_worker.py');
   assert.equal(fs.lstatSync(worker).isSymbolicLink(),false);
   const workerSource=fs.readFileSync(worker,'utf8'), healthyReceipt=fs.readFileSync(receipt);
   const contract='        apply(w,h,rgba,frames,fps)\n        return 0';
   assert.equal(workerSource.split(contract).length,2);
   const states=()=>['media','projects','exports'].flatMap(dir=>fs.readdirSync(path.join(c.store,dir))
     .sort().map(name=>[dir+'/'+name,fs.readFileSync(path.join(c.store,dir,name))]));
   const before=states();
   function registerVariant(str){
    // No production switch. Only disposable QA source changes and the normal
    // registration command; the audited Homebrew module remains untouched.
    fs.writeFileSync(worker,workerSource.replace(contract,str));
    fs.unlinkSync(receipt);fs.rmdirSync(reg);
    execFileSync(py,['-B','frei0r_local.py','--register'],{cwd:repo});
   }
   const expectedRaw=Buffer.from(raw.map((v,i)=>i%4===3?v:255-v));
   const independent=execFileSync(py,['-B','-c',[
     'import json,sys,base64,frei0r_local as m',
     'p=m.try_worker(32,16,sys.stdin.buffer.read(),sys.argv[1])',
     'print(json.dumps({"code":p.returncode,"stderr":len(p.stderr),"result":base64.b64encode(p.stdout).decode()}))'
   ].join(';'),c.store],{cwd:repo,input:raw});
   assert.deepEqual(JSON.parse(independent),{code:0,stderr:0,result:expectedRaw.toString('base64')});
   try{
    for(const [mode,fault] of [['signal','os.kill(os.getpid(), 9)'],['watchdog','__import__("time").sleep(6)']]){
     registerVariant('        apply(w,h,rgba,frames,fps)\n        '+fault+'\n        return 0');
     if(mode==='signal'){
      const realFault=execFileSync(py,['-B','-c',[
       'import json,sys,base64,frei0r_local as m',
       'p=m.try_worker(32,16,sys.stdin.buffer.read(),sys.argv[1])',
       'print(json.dumps({"code":p.returncode,"stderr":len(p.stderr),"result":base64.b64encode(p.stdout).decode()}))'
      ].join(';'),c.store],{cwd:repo,input:raw});
      assert.deepEqual(JSON.parse(realFault),{code:-9,stderr:0,result:expectedRaw.toString('base64')});
     }
     await open();
     await p.waitForFunction(()=>document.querySelector('#project-status').dataset.state==='error');
     assert.equal(get().frei0rStillInvert,true);
     assert.equal(await p.$eval('#frei0r-still-toggle',node=>node.checked),true);
     const pixel=await p.evaluate(xy=>Array.from(document.querySelector('#viewer-canvas').getContext('2d').getImageData(...xy,1,1).data),coords[0]);
     assert.deepEqual(pixel,[0,0,0,255]);
     const start=performance.now();
     const [queued]=await Promise.all([
      p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/render'),
      p.click('#project-export'),
     ]);
     assert.equal(queued.status(),202);const {id:token}=await queued.json();
     let status;
     for(let attempt=0;attempt<100;attempt++){
      status=await (await fetch(c.info+'api/render/'+token)).json();
      if(['failed','complete'].includes(status.state))break;
      await new Promise(r=>setTimeout(r,100));
     }
     assert.equal(status.state,'failed',JSON.stringify(status));
     assert.match(status.error,/Frei0r.*원본으로 바꾸지 않았어요/u);
     if(mode==='watchdog')assert.ok(performance.now()-start>=1800&&performance.now()-start<6500);
     assert.deepEqual(states(),before);
     assert.equal(fs.readdirSync(c.store).some(n=>n.startsWith('.frei0r-')),false);
    }
   }finally{
    fs.writeFileSync(worker,workerSource);
    fs.writeFileSync(receipt,healthyReceipt);
   }
   await open();await viewExpected(expected[0].slice(0,3));
   const recovered=await exportFile('#project-export');
   const after=execFileSync(ff,['-v','error','-i',recovered,'-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],{maxBuffer:30*1024**2});
   assert.deepEqual(after,video);
   assert.equal(get().frei0rStillInvert,true);
   console.log('Frei0r real native output followed by SIGKILL or timeout: no mutation or fallback, same app recovers actual identical output.');
  }
  assert.deepEqual(c.errors,[]);
  console.log('Frei0r still timeline: actual native preview/bypass/undo/reopen, PNG exact alpha & MP4 frame-2 boundary; missing worker never falls through, no derived Media writes.');
 }finally{
  try{await c.cleanup();}
  finally{if(built){fs.unlinkSync(receipt);fs.rmdirSync(reg);}}
 }
})().catch(e=>{console.error(e);process.exitCode=1;});
