// Optional independent-engine proof: existing authorized local Kdenlive bundle only.
const {launch}=require('./test_audio_meter_browser.cjs');
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', W=1280,H=720,frameBytes=W*H;
const app=process.env.CUT_STUDIO_KDENLIVE_BUNDLE;
assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
assert.ok(app,'Point to an existing local Kdenlive application');
const melt=path.join(app,'Contents','MacOS','melt');
const run=(exe,args,opts={})=>execFileSync(exe,args,{timeout:40000,maxBuffer:18*1024*1024,...opts});
const points=[[240,180],[1040,180],[240,540],[1040,540]];
const samples=(file,pix='gray')=>run(ff,['-v','error','-i',file,'-an','-frames:v',pix==='rgba'?'1':'6','-threads','1','-pix_fmt',pix,'-f','rawvideo','-']);
const pixel=(raw,ix,x,y,channels=1)=>raw.slice((ix*frameBytes+y*W+x)*channels,(ix*frameBytes+y*W+x)*channels+channels);
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const root=fs.mkdtempSync(path.join(c.store,'mirror-fixtures-')),src=path.join(root,'input.mp4'),png=path.join(root,'alpha.png');
  const same=fs.realpathSync(root);
  const map={horizontal:'hflip',vertical:'vflip',both:'hv'};
  for(const kind of ['hflip','vflip']){
    const file=path.join(app,'Contents/Resources/effects/avfilter_'+kind+'.xml');
    assert.match(fs.readFileSync(file,'utf8'),new RegExp('tag="avfilter\\.'+kind+'" id="avfilter\\.'+kind+'"'));
  }
  const sandbox=['-p','(version 1) (allow default) (deny file-write*) (allow file-write* (subpath '+JSON.stringify(same)+') (literal "/dev/null")) (deny network*)'];
  const env={...process.env,HOME:root,CFFIXED_USER_HOME:root,XDG_CONFIG_HOME:root,XDG_CACHE_HOME:root,XDG_DATA_HOME:root,TMPDIR:root,QT_QPA_PLATFORM:'offscreen'};
  const native=(name)=>{
   const out=path.join(root,name+'.mkv');
   const filters=name==='none'?[]:(name==='both'?['hflip','vflip']:[map[name]]).flatMap(x=>['-filter','avfilter.'+x]);
   run('/usr/bin/sandbox-exec',[...sandbox,melt,'-profile','atsc_720p_30',src,'in=0','out=5',...filters,
    '-consumer','avformat:'+out,'vcodec=ffv1','an=1','threads=1','real_time=-1','-silent'],{cwd:root,env});
   return samples(out);
  };
  run(ff,['-v','error','-f','lavfi','-i','nullsrc=s=1280x720:r=30,geq=lum=\'40+40*floor(X/640)+85*floor(Y/360)+4*N\':cb=128:cr=128',
      '-frames:v','6','-c:v','libx264','-crf','10','-threads','1','-pix_fmt','yuv420p',src]);
  const rgba=Buffer.alloc(frameBytes*4);
  for(const [x,y] of points)for(let j=y-14;j<=y+14;j++)for(let i=x-14;i<=x+14;i++){
   const q=points.findIndex(([xx,yy])=>xx===x&&yy===y);
   rgba.set([202,40,q*47+16,50+q*60],(j*W+i)*4);
  }
  run(ff,['-v','error','-f','rawvideo','-pix_fmt','rgba','-s','1280x720','-i','-','-frames:v','1','-threads','1',png],{input:rgba});
  const post=async(route,body,name)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  await p.goto(c.info,{waitUntil:'domcontentloaded'});
  const open=async(kind,file)=>{
   const {asset}=await post('api/assets',fs.readFileSync(file),path.basename(file));
   const id='mirror-'+kind;
   await post('api/save',{id,version:1,name:id,width:W,height:H,fps:30,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],
     clips:[{id:'clip',kind,trackId:'v',assetId:asset.id,start:0,duration:6/30}]});
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'domcontentloaded'});
   await p.waitForFunction(id=>document.querySelector('#project-name')?.value===id&&document.querySelector('.tl-clip'),{},id);
   await p.focus('.tl-clip');await p.keyboard.press('Enter');
   await p.waitForSelector('#fx-add');
   return [asset,id];
  };
  const add=async name=>{
   const type='mirror'+name[0].toUpperCase()+name.slice(1);
   await p.select('#fx-type',type);await p.click('#fx-add');await p.waitForSelector('[data-fx-type="'+type+'"]');
  };
  const render=async()=>{
   const before=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old;},{timeout:30000},before);
   return path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  };
  const [a,id]=await open('video',src);
  const stats={};
  for(const variant of ['none','horizontal','both','vertical']){
   if(variant==='horizontal')await add('horizontal');
   if(variant==='both')await add('vertical');
   if(variant==='vertical')await p.click('[data-fx-type=mirrorHorizontal] .fx-enabled');
   const c1=samples(await render()),k=native(variant);
   assert.equal(c1.length,frameBytes*6);assert.equal(k.length,c1.length);
   const delta=[];
   for(const n of [0,2,5])for(const [x,y] of points){
    delta.push(Math.abs(pixel(c1,n,x,y)[0]-pixel(k,n,x,y)[0]));
   }
   stats[variant]=Math.max(...delta);
   assert.ok(stats[variant]<=3,JSON.stringify(stats));
   assert.ok(pixel(c1,5,...points[0])[0]>pixel(c1,0,...points[0])[0]+10);
  }
  const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await saved;
  const project=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  assert.deepEqual(project.clips[0].effects,[{type:'mirrorHorizontal',enabled:false},{type:'mirrorVertical',enabled:true}]);
  const preset=await post('api/preset/export',{clip:project.clips[0],name:'Mirror'});
  const reapplied=await post('api/preset/apply',preset.preset);
  assert.deepEqual(reapplied.patch.effects,project.clips[0].effects);
  assert.ok(fs.readFileSync(path.join(c.store,'media',a.id+'.mp4')).equals(fs.readFileSync(src)));
  await p.reload({waitUntil:'domcontentloaded'});
  await p.waitForFunction(id=>document.querySelector('#project-name')?.value===id&&document.querySelector('.tl-clip'),{},id);
  await p.focus('.tl-clip');await p.keyboard.press('Enter');await p.waitForSelector('[data-fx-type=mirrorVertical]');
  assert.equal(await p.$eval('[data-fx-type=mirrorHorizontal] .fx-enabled',e=>e.checked),false);
  assert.equal(await p.$eval('[data-fx-type=mirrorVertical] .fx-enabled',e=>e.checked),true);
  await open('image',png);await add('horizontal');await add('vertical');
  await p.waitForFunction(()=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(240,180,1,1).data[2]>95);
  await p.click('#export-format-open');await p.click('input[value="prores4444Alpha"]');await p.click('#export-format-form button[type=submit]');
  const alpha=samples(await render(),'rgba');
  const alphaDeltas=[];
  for(const [i,[x,y]] of points.entries()){
   const delta=Math.abs(pixel(alpha,0,x,y,4)[3]-(50+(3-i)*60));
   alphaDeltas.push(delta);assert.ok(delta<=1);
  }
  assert.equal(pixel(alpha,0,600,380,4)[3],0);
  assert.deepEqual(c.errors,[]);
  console.log('Cut Studio vs stock bundled Kdenlive MLT maximum luma code differences',stats,'; browser and decoded two-axis alpha verified.');
  if(process.env.CUT_STUDIO_STOCK_SERIAL==='1')console.log('CUT_STOCK_REPORT '+JSON.stringify({case:'mirror',metrics:{horizontalLuma:stats.horizontal,verticalLuma:stats.vertical,bothLuma:stats.both,nativeAlpha:Math.max(...alphaDeltas)}}));
 }finally{await c.cleanup();}
})().then(()=>{if(process.env.CUT_STUDIO_STOCK_SERIAL==='1')process.exit(0);})
.catch(e=>{console.error(e);if(process.env.CUT_STUDIO_STOCK_SERIAL==='1')process.exit(1);process.exitCode=1;});
