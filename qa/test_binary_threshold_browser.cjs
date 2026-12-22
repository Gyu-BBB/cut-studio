// Optional independent-engine proof: existing authorized local Kdenlive bundle only.
const {launch}=require('./test_audio_meter_browser.cjs');
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', W=1280,H=720,frameBytes=W*H;
const app=process.env.CUT_STUDIO_KDENLIVE_BUNDLE, importStock=process.argv.includes('--import-stock'), roundtrip=process.argv.includes('--roundtrip-export');
assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
assert.ok(app,'Point to an existing local Kdenlive application');
const melt=path.join(app,'Contents','MacOS','melt');
const run=(exe,args,opts={})=>execFileSync(exe,args,{timeout:40000,maxBuffer:18*1024*1024,...opts});
const points=[[240,180],[1040,180],[240,540],[1040,540]];
const samples=(file,pix='rgb24')=>run(ff,['-v','error','-i',file,'-an','-frames:v',pix==='rgba'?'1':'6','-threads','1','-pix_fmt',pix,'-f','rawvideo','-']);
const pixel=(raw,ix,x,y,channels=1)=>raw.slice((ix*frameBytes+y*W+x)*channels,(ix*frameBytes+y*W+x)*channels+channels);
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const root=fs.mkdtempSync(path.join(c.store,'binary-fixtures-')),src=path.join(root,'input.mp4'),png=path.join(root,'alpha.png');
  const same=fs.realpathSync(root);
  const file=path.join(app,'Contents/Resources/effects/threshold.xml');
  const spec=fs.readFileSync(file,'utf8');
  assert.match(spec,/tag="threshold" id="threshold"/);
  assert.match(spec,/name="midpoint" max="255" min="0" default="128"/);
  const sandbox=['-p','(version 1) (allow default) (deny file-write*) (allow file-write* (subpath '+JSON.stringify(same)+') (literal "/dev/null")) (deny network*)'];
  const env={...process.env,HOME:root,CFFIXED_USER_HOME:root,XDG_CONFIG_HOME:root,XDG_CACHE_HOME:root,XDG_DATA_HOME:root,TMPDIR:root,QT_QPA_PLATFORM:'offscreen'};
  const native=(name,source,cut,alpha=false,invert=false)=>{
   const out=path.join(root,name+'.mkv');
   run('/usr/bin/sandbox-exec',[...sandbox,melt,'-profile','atsc_720p_30',source,'in=0','out='+(alpha?'0':'5'),'-filter','threshold',
    'midpoint='+(importStock?'0=':'')+cut,'use_alpha='+(alpha?1:0),'invert='+(invert?1:0),
    '-consumer','avformat:'+out,'vcodec=ffv1','pix_fmt='+(alpha?'bgra':'yuv420p'),'an=1','threads=1','real_time=-1','-silent'],{cwd:root,env});
   return samples(out,alpha?'rgba':'rgb24');
  };
  run(ff,['-v','error','-f','lavfi','-i','nullsrc=s=1280x720:r=30,geq=lum=\'124+2*floor(X/640)+4*floor(Y/360)+N\':cb=128:cr=128',
    '-frames:v','6','-c:v','libx264','-crf','0','-threads','1','-pix_fmt','yuv420p',src]);
  const rgba=Buffer.alloc(frameBytes*4);
  for(const [i,[x,y]] of points.entries())for(let j=y-14;j<=y+14;j++)for(let k=x-14;k<=x+14;k++){
   rgba.set([174,78,105,[40,127,128,210][i]],(j*W+k)*4);
  }
  run(ff,['-v','error','-f','rawvideo','-pix_fmt','rgba','-s','1280x720','-i','-','-frames:v','1','-threads','1',png],{input:rgba});
  const post=async(route,body,name)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  await p.goto(c.info,{waitUntil:'domcontentloaded'});
  const open=async(kind,file)=>{
   const {asset}=await post('api/assets',fs.readFileSync(file),path.basename(file));
   const id='binary-'+kind;
   await post('api/save',{id,version:1,name:id,width:W,height:H,fps:30,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],
     clips:[{id:'clip',kind,trackId:'v',assetId:asset.id,start:0,duration:.2}]});
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'domcontentloaded'});
   await p.waitForFunction(id=>document.querySelector('#project-name')?.value===id&&document.querySelector('.tl-clip'),{},id);
   await p.focus('.tl-clip');await p.keyboard.press('Enter');
   await p.waitForSelector('#fx-add');
   return [asset,id];
  };
  const add=async()=>{await p.select('#fx-type','binaryThreshold');await p.click('#fx-add');await p.waitForSelector('[data-fx-type=binaryThreshold]');};
  const set=async cut=>{
    await p.$eval('[data-fx-field=binCut]',(e,v)=>{e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}));},String(cut));
  };
  const render=async()=>{
   const before=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old;},{timeout:30000},before);
   return path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  };
  const [a,id]=await open('video',src);
  const stats={};
  let confirms=0;
  if(roundtrip){
   assert.ok(importStock);
   const cdp=await p.createCDPSession();
   await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:root,eventsEnabled:true});
  }
  if(importStock){
   p.removeAllListeners('dialog');p.on('dialog',d=>{confirms++;return d.accept();});
  }
  const stock=async(name,cut,alpha=false,invert=null,invalid=false)=>{
   const xmlPath=path.join(root,name+'.xml');
   fs.writeFileSync(xmlPath,'<effectgroup id="Kdenlive '+name+'" parentIn="61">'+
      (invalid?'<effect id="avfilter.hflip"/>':'')+'<effect id="threshold">'+
      '<property name="midpoint">0='+cut+(invalid?';8=230':'')+'</property>'+
      '<property name="use_alpha">'+Number(alpha)+'</property>'+
      (invert===null?'':'<property name="invert">'+Number(invert)+'</property>')+'</effect></effectgroup>');
   const result=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/kdenlive/effect-stack');
   await (await p.$('#kdenlive-stack-file')).uploadFile(xmlPath);
   const reply=await result;assert.equal(reply.status(),invalid?400:200);
   await p.waitForFunction(invalid=>invalid?document.querySelector('#project-status')?.dataset.state==='error':
     document.querySelector('#project-status')?.textContent.includes('프리셋을 적용'),{},invalid);
   if(!invalid){
    await p.waitForSelector('[data-fx-type=binaryThreshold]');
    if(roundtrip){
     const title='Exported threshold '+name;
     await p.type('#preset-title',title);await p.click('#kdenlive-stack-export');
     const exported=path.join(root,title+'.xml');
     for(let i=0;!fs.existsSync(exported)&&i<120;i++)await new Promise(r=>setTimeout(r,40));
     const output=fs.readFileSync(exported,'utf8');
     assert.ok(output.includes('<effect id="threshold">'));
     assert.ok(output.includes('<property name="midpoint">0='+cut+'</property>'));
     assert.ok(output.includes('<property name="use_alpha">'+Number(alpha)+'</property>'));
     assert.equal(output.includes('<property name="invert">1</property>'),invert===true);
     const reimport=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/kdenlive/effect-stack');
     await (await p.$('#kdenlive-stack-file')).uploadFile(exported);assert.equal((await reimport).status(),200);
     await p.waitForFunction(()=>!document.querySelector('#kdenlive-stack-import').disabled);
    }
   }
  };
  if(!importStock)await add();
  for(const cut of [128,132]){
   if(importStock){
    await stock('luma-'+cut,cut);
    if(cut===128){
     const before=confirms;
     await stock('animated-refusal',cut,false,null,true);
     assert.equal(confirms,before);
     assert.deepEqual(await p.$$eval('.fx-row',rows=>rows.map(r=>r.dataset.fxType)),['binaryThreshold']);
     assert.equal(await p.$eval('[data-fx-field=binCut]',e=>e.value),'128');
    }
   }else await set(cut);
   const c1=samples(await render()),k=native('luma-'+cut,src,cut);
   assert.equal(c1.length,frameBytes*6*3);assert.equal(k.length,c1.length);
   const delta=[];
   for(const n of [0,2,5])for(const [i,[x,y]] of points.entries()){
    const expected=124+2*i+n>=cut?255:0,aa=pixel(c1,n,x,y,3),bb=pixel(k,n,x,y,3);
    for(let j=0;j<3;j++){
     delta.push(Math.abs(aa[j]-bb[j]));
     assert.ok(Math.abs(aa[j]-expected)<=2&&Math.abs(bb[j]-expected)<=2,JSON.stringify({cut,n,i,aa:[...aa],bb:[...bb],expected}));
    }
   }
   stats[cut]=Math.max(...delta);
  }
  const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await saved;
  const project=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  assert.deepEqual(project.clips[0].effects,[{type:'binaryThreshold',enabled:true,binCut:132,binAlpha:false,binInvert:false}]);
  const preset=await post('api/preset/export',{clip:project.clips[0],name:'Mirror'});
  const reapplied=await post('api/preset/apply',preset.preset);
  assert.deepEqual(reapplied.patch.effects,project.clips[0].effects);
  assert.ok(fs.readFileSync(path.join(c.store,'media',a.id+'.mp4')).equals(fs.readFileSync(src)));
  await p.reload({waitUntil:'domcontentloaded'});
  await p.waitForFunction(id=>document.querySelector('#project-name')?.value===id&&document.querySelector('.tl-clip'),{},id);
  await p.focus('.tl-clip');await p.keyboard.press('Enter');await p.waitForSelector('[data-fx-type=binaryThreshold]');
  assert.equal(await p.$eval('[data-fx-field=binCut]',e=>e.value),'132');
  await open('image',png);
  if(importStock)await stock('alpha-normal',128,true);else{await add();await p.click('[data-fx-field=binAlpha]');}
  await p.waitForFunction(()=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(1040,540,1,1).data[0]>190);
  await p.click('#export-format-open');await p.click('input[value="prores4444Alpha"]');await p.click('#export-format-form button[type=submit]');
  await p.click('[data-fx-type=binaryThreshold] .fx-enabled');
  const alphaBaseline=samples(await render(),'rgba');
  await p.click('[data-fx-type=binaryThreshold] .fx-enabled');
  const alphaDeltas={};
  for(const invert of [false,true]){
   const delta=[];
   if(invert){if(importStock)await stock('alpha-invert',128,true,true);else await p.click('[data-fx-field=binInvert]');}
   const alpha=samples(await render(),'rgba'),other=native('alpha-'+invert,png,128,true,invert);
   for(const [i,[x,y]] of points.entries()){
    const q=pixel(alpha,0,x,y,4),mq=pixel(other,0,x,y,4),expected=(i>=2)!==invert?255:0;
    assert.equal(q[3],pixel(alphaBaseline,0,x,y,4)[3],JSON.stringify({q:[...q],i}));
    for(let j=0;j<3;j++){
      delta.push(Math.abs(q[j]-mq[j]));
      assert.ok(Math.abs(q[j]-expected)<=4&&Math.abs(mq[j]-expected)<=4,JSON.stringify({q:[...q],mq:[...mq],i,expected,invert}));
    }
   }
   alphaDeltas[invert?'invert':'normal']=Math.max(...delta);
   assert.equal(pixel(alpha,0,600,380,4)[3],0);
  }
  if(importStock)assert.equal(confirms,roundtrip?8:4);
  assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({importedStockEffectGroups:importStock,roundtrip,neutralThresholdEngineCodeDelta:stats,alpha:'exact classification at 127/128, normal/inverse, browser and decoded ProRes alpha verified'}));
  if(process.env.CUT_STUDIO_STOCK_SERIAL==='1')console.log('CUT_STOCK_REPORT '+JSON.stringify({case:'threshold',roundtrip,metrics:{luma128RGB:stats[128],luma132RGB:stats[132],alpha128NormalRGB:alphaDeltas.normal,alpha128InvertRGB:alphaDeltas.invert,nativeAlphaPreserve:0},atomicUnsupported:true}));
 }finally{await c.cleanup();}
})().then(()=>{if(process.env.CUT_STUDIO_STOCK_SERIAL==='1')process.exit(0);})
.catch(e=>{console.error(e);if(process.env.CUT_STUDIO_STOCK_SERIAL==='1')process.exit(1);process.exitCode=1;});
