// Optional independent-engine proof: existing authorized local Kdenlive bundle only.
const {launch}=require('./test_audio_meter_browser.cjs');
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const roundtrip=process.argv.includes('--roundtrip-export');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', W=1280,H=720,frameBytes=W*H;
const app=process.env.CUT_STUDIO_KDENLIVE_BUNDLE;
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
  const root=fs.mkdtempSync(path.join(c.store,'rgb-route-fixtures-')),src=path.join(root,'input.mp4');
  const same=fs.realpathSync(root);
  const matrix={identity:[0,1,2],swap:[2,1,0]};
  const file=path.join(app,'Contents/Resources/effects/avfilter_colorchannelmixer.xml');
  const spec=fs.readFileSync(file,'utf8');
  assert.match(spec,/tag="avfilter.colorchannelmixer" id="avfilter.colorchannelmixer"/);
  for(const key of ['rr','rg','rb','gr','gg','gb','br','bg','bb'])assert.ok(spec.includes('name="av.'+key+'"'));
  const sandbox=['-p','(version 1) (allow default) (deny file-write*) (allow file-write* (subpath '+JSON.stringify(same)+') (literal "/dev/null")) (deny network*)'];
  const env={...process.env,HOME:root,CFFIXED_USER_HOME:root,XDG_CONFIG_HOME:root,XDG_CACHE_HOME:root,XDG_DATA_HOME:root,TMPDIR:root,QT_QPA_PLATFORM:'offscreen'};
  const native=(name,externalProps=null)=>{
   const out=path.join(root,name+'.mkv');
   const coeff=externalProps??Array.from('rgb',(o,i)=>Array.from('rgb',(v,j)=>'av.'+o+v+'='+Number(matrix[name][i]===j))).flat();
   const flips=name==='swap';
   run('/usr/bin/sandbox-exec',[...sandbox,melt,'-profile','atsc_720p_30',src,'in=0','out=5',
    ...(flips?['-filter','avfilter.hflip']:[]),'-filter','avfilter.colorchannelmixer',...coeff,...(flips?['-filter','avfilter.vflip']:[]),
    '-consumer','avformat:'+out,'vcodec=ffv1','an=1','threads=1','real_time=-1','-silent'],{cwd:root,env});
   return samples(out);
  };
  const color=Buffer.alloc(frameBytes*3*6);
  for(let n=0;n<6;n++)for(let y=0;y<H;y++)for(let x=0;x<W;x++){
   const i=(x>=640?1:0)+(y>=360?2:0),o=((n*H+y)*W+x)*3;
   const v=[[141,57,74],[52,140,100],[58,73,154],[157,106,62]][i];
   color[o]=v[0]+n*5;color[o+1]=v[1]+n*6;color[o+2]=v[2]+n*7;
  }
  run(ff,['-v','error','-f','rawvideo','-pix_fmt','rgb24','-s','1280x720','-r','30','-i','-',
      '-frames:v','6','-c:v','libx264','-crf','10','-threads','1','-pix_fmt','yuv420p',src],{input:color});
  const post=async(route,body,name)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  await p.goto(c.info,{waitUntil:'domcontentloaded'});
  const open=async(kind,file)=>{
   const {asset}=await post('api/assets',fs.readFileSync(file),path.basename(file));
   const id='stock-kdenlive-'+kind;
   await post('api/save',{id,version:1,name:id,width:W,height:H,fps:30,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],
     clips:[{id:'clip',kind,trackId:'v',assetId:asset.id,start:0,duration:.2,brightness:0,rotation:0,volume:0.7}]});
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'domcontentloaded'});
   await p.waitForFunction(id=>document.querySelector('#project-name')?.value===id&&document.querySelector('.tl-clip'),{},id);
   await p.focus('.tl-clip');await p.keyboard.press('Enter');
   await p.waitForSelector('#kdenlive-stack-file');
   return [asset,id];
  };
  const add=async()=>{await p.select('#fx-type','rgbChannelRoute');await p.click('#fx-add');await p.waitForSelector('[data-fx-type=rgbChannelRoute]');};
  const set=async sources=>{
    for(const [i,key] of ['fromRed','fromGreen','fromBlue'].entries())await p.select('[data-fx-field="'+key+'"]',String(sources[i]));
  };
  const render=async()=>{
   const before=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old;},{timeout:30000},before);
   return path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  };
  const [a,id]=await open('video',src);
  const originalPath=path.join(c.store,'projects',id+'.cutstudio.json');
  const original=JSON.parse(fs.readFileSync(originalPath)).clips[0];
  const originalEffects=original.effects||[];
  const unchanged=fs.readFileSync(originalPath);
  const xml=path.join(__dirname,'fixtures','kdenlive-effect-stack-fixed.xml');
  const invalid=path.join(root,'unknown.xml');
  fs.writeFileSync(invalid,fs.readFileSync(xml,'utf8').replace('avfilter.vflip','avfilter.somethingElse'));
  p.removeAllListeners('dialog');let accept=false,count=0;
  p.on('dialog',d=>{
    count++;assert.match(d.message(),/QA fixed flip and channel swap|Reverse and route/);return accept?d.accept():d.dismiss();
  });
  const load=async fixture=>{
    const response=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/kdenlive/effect-stack');
    await (await p.$('#kdenlive-stack-file')).uploadFile(fixture);
    return await response;
  };
  assert.equal((await load(invalid)).status(),400);
  await p.waitForFunction(()=>document.querySelector('#project-status').dataset.state==='error');
  assert.equal(count,0);assert.deepEqual(fs.readFileSync(originalPath),unchanged);
  assert.equal((await load(xml)).status(),200);
  await p.waitForFunction(()=>!document.querySelector('#kdenlive-stack-import').disabled);
  assert.equal(count,1);assert.deepEqual(fs.readFileSync(originalPath),unchanged);
  assert.equal(await p.$$eval('.fx-row',rows=>rows.length),originalEffects.length);
  const baselineCut=samples(await render()),baselineMlt=native('identity');
  accept=true;
  assert.equal((await load(xml)).status(),200);
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('프리셋을 적용'));
  assert.equal(count,2);
  assert.deepEqual(await p.$$eval('.fx-row',x=>x.map(n=>n.dataset.fxType)),['mirrorHorizontal','rgbChannelRoute','mirrorVertical']);
  let externalProps=null;
  if(roundtrip){
   const cdp=await p.createCDPSession();
   await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:root,eventsEnabled:true});
   await p.type('#preset-title','Reverse and route');
   await p.click('#kdenlive-stack-export');
   const downloaded=path.join(root,'Reverse and route.xml');
   for(let i=0;!fs.existsSync(downloaded)&&i<120;i++)await new Promise(r=>setTimeout(r,40));
   const data=fs.readFileSync(downloaded,'utf8');
   assert.match(data,/<effectgroup[^>]+parentIn="0"/);
   const result=JSON.parse(run(process.env.PYTHON||'python3',['-B','-c',`import sys,json,xml.etree.ElementTree as E
root=E.parse(sys.argv[1]).getroot()
print(json.dumps([[e.get('id'),{p.get('name'):p.text for p in e}] for e in root.findall('effect')]))
`,downloaded]));
   assert.deepEqual(result.map(e=>e[0]),['avfilter.hflip','avfilter.colorchannelmixer','avfilter.vflip']);
   const rgb={};for(const [i,o] of [...'rgb'].entries())for(const [j,v] of [...'rgb'].entries())rgb['av.'+o+v]=String(Number(matrix.swap[i]===j));
   assert.deepEqual(result[1][1],rgb);externalProps=Object.entries(result[1][1]).map(([k,v])=>k+'='+v);
   assert.equal((await load(downloaded)).status(),200);
   await p.waitForFunction(()=>!document.querySelector('#kdenlive-stack-import').disabled);
   assert.equal(count,3);
   await p.click('[data-fx-type=mirrorHorizontal] .fx-enabled');
   const refused=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/kdenlive/effect-stack/export');
   await p.click('#kdenlive-stack-export');assert.equal((await refused).status(),400);
   await p.waitForFunction(()=>!document.querySelector('#kdenlive-stack-export').disabled);
   await p.click('[data-fx-type=mirrorHorizontal] .fx-enabled');
  }
  const reference=matrix.swap,cut=samples(await render()),mlt=native('swap',externalProps);
  assert.equal(cut.length,frameBytes*6*3);assert.equal(mlt.length,cut.length);
  const errors=[0,0],absolute=[];
  for(const n of [0,2,5])for(const [x,y] of points){
   const ix=W-1-x,iy=H-1-y;
   const a0=pixel(baselineCut,n,ix,iy,3),b0=pixel(baselineMlt,n,ix,iy,3), aa=pixel(cut,n,x,y,3),bb=pixel(mlt,n,x,y,3);
   for(const [j,from] of reference.entries()){
    errors[0]=Math.max(errors[0],Math.abs(aa[j]-a0[from]));errors[1]=Math.max(errors[1],Math.abs(bb[j]-b0[from]));
    absolute.push(Math.abs(aa[j]-bb[j]));
   }
  }
  assert.ok(errors.every(x=>x<=4),JSON.stringify(errors));
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await save;
  const after=JSON.parse(fs.readFileSync(originalPath)).clips[0];
  const {effects,...settings}=after,{effects:old,...prior}=original;
  assert.deepEqual(settings,prior);
  assert.deepEqual(effects,[{type:'mirrorHorizontal',enabled:true},
    {type:'rgbChannelRoute',enabled:true,fromRed:2,fromGreen:1,fromBlue:0},{type:'mirrorVertical',enabled:true}]);
  await p.reload({waitUntil:'domcontentloaded'});
  await p.waitForFunction(id=>document.querySelector('#project-name')?.value===id&&document.querySelector('.tl-clip'),{},id);
  await p.focus('.tl-clip');await p.keyboard.press('Enter');
  await p.waitForSelector('[data-fx-type=rgbChannelRoute]');
  assert.equal(await p.$eval('[data-fx-field=fromRed]',e=>e.value),'2');
  assert.ok(fs.readFileSync(path.join(c.store,'media',a.id+'.mp4')).equals(fs.readFileSync(src)));
  assert.deepEqual(c.errors,[]);
  assert.ok(Math.max(...absolute)<=16,JSON.stringify(absolute));
  console.log(JSON.stringify({source:'serializer-derived Kdenlive effectgroup',ownReferenceErrorCutThenMlt:errors,absoluteEnginesDelta:Math.max(...absolute),cancelAndUnsupportedUnchanged:true,roundtrip}));
  if(process.env.CUT_STUDIO_STOCK_SERIAL==='1')console.log('CUT_STOCK_REPORT '+JSON.stringify({case:'orderedStack',roundtrip,metrics:{ownNativeRGB:errors[0],ownMltRGB:errors[1],crossRGB:Math.max(...absolute)},atomicUnsupported:true,cancelConfirmed:true}));
 }finally{await c.cleanup();}
})().then(()=>{if(process.env.CUT_STUDIO_STOCK_SERIAL==='1')process.exit(0);})
.catch(e=>{console.error(e);if(process.env.CUT_STUDIO_STOCK_SERIAL==='1')process.exit(1);process.exitCode=1;});
