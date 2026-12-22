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
const samples=(file,pix='rgb24')=>run(ff,['-v','error','-i',file,'-an','-frames:v',pix==='rgba'?'1':'6','-threads','1','-pix_fmt',pix,'-f','rawvideo','-']);
const pixel=(raw,ix,x,y,channels=1)=>raw.slice((ix*frameBytes+y*W+x)*channels,(ix*frameBytes+y*W+x)*channels+channels);
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const root=fs.mkdtempSync(path.join(c.store,'rgb-route-fixtures-')),src=path.join(root,'input.mp4'),png=path.join(root,'alpha.png');
  const same=fs.realpathSync(root);
  const matrix={identity:[0,1,2],swap:[2,1,0],duplicate:[1,1,1]};
  const file=path.join(app,'Contents/Resources/effects/avfilter_colorchannelmixer.xml');
  const spec=fs.readFileSync(file,'utf8');
  assert.match(spec,/tag="avfilter.colorchannelmixer" id="avfilter.colorchannelmixer"/);
  for(const key of ['rr','rg','rb','gr','gg','gb','br','bg','bb'])assert.ok(spec.includes('name="av.'+key+'"'));
  const sandbox=['-p','(version 1) (allow default) (deny file-write*) (allow file-write* (subpath '+JSON.stringify(same)+') (literal "/dev/null")) (deny network*)'];
  const env={...process.env,HOME:root,CFFIXED_USER_HOME:root,XDG_CONFIG_HOME:root,XDG_CACHE_HOME:root,XDG_DATA_HOME:root,TMPDIR:root,QT_QPA_PLATFORM:'offscreen'};
  const native=(name)=>{
   const out=path.join(root,name+'.mkv');
   const coeff=Array.from('rgb',(o,i)=>Array.from('rgb',(v,j)=>'av.'+o+v+'='+Number(matrix[name][i]===j))).flat();
   run('/usr/bin/sandbox-exec',[...sandbox,melt,'-profile','atsc_720p_30',src,'in=0','out=5','-filter','avfilter.colorchannelmixer',...coeff,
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
   const id='rgb-route-'+kind;
   await post('api/save',{id,version:1,name:id,width:W,height:H,fps:30,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],
     clips:[{id:'clip',kind,trackId:'v',assetId:asset.id,start:0,duration:.2}]});
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'domcontentloaded'});
   await p.waitForFunction(id=>document.querySelector('#project-name')?.value===id&&document.querySelector('.tl-clip'),{},id);
   await p.focus('.tl-clip');await p.keyboard.press('Enter');
   await p.waitForSelector('#fx-add');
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
  const stats={},mapped={};
  let baselineCut,baselineMlt;
  await add();
  for(const variant of ['identity','swap','duplicate']){
   await set(matrix[variant]);
   const c1=samples(await render()),k=native(variant);
   assert.equal(c1.length,frameBytes*6*3);assert.equal(k.length,c1.length);
   if(variant==='identity'){baselineCut=c1;baselineMlt=k;}
   const delta=[],cutMapping=[],mltMapping=[];
   for(const n of [0,2,5])for(const [x,y] of points){
    const aa=pixel(c1,n,x,y,3),bb=pixel(k,n,x,y,3);
    const a0=pixel(baselineCut,n,x,y,3),b0=pixel(baselineMlt,n,x,y,3);
    for(const [j,from] of matrix[variant].entries()){
     delta.push(Math.abs(aa[j]-bb[j]));
     cutMapping.push(Math.abs(aa[j]-a0[from]));mltMapping.push(Math.abs(bb[j]-b0[from]));
    }
   }
   stats[variant]=Math.max(...delta);
   mapped[variant]=[Math.max(...cutMapping),Math.max(...mltMapping)];
   assert.ok(mapped[variant].every(n=>n<=4),JSON.stringify(mapped));
   assert.ok(pixel(c1,5,...points[0],3)[0]>pixel(c1,0,...points[0],3)[0]+10);
  }
  const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await saved;
  const project=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  assert.deepEqual(project.clips[0].effects,[{type:'rgbChannelRoute',enabled:true,fromRed:1,fromGreen:1,fromBlue:1}]);
  const preset=await post('api/preset/export',{clip:project.clips[0],name:'Mirror'});
  const reapplied=await post('api/preset/apply',preset.preset);
  assert.deepEqual(reapplied.patch.effects,project.clips[0].effects);
  assert.ok(fs.readFileSync(path.join(c.store,'media',a.id+'.mp4')).equals(fs.readFileSync(src)));
  await p.reload({waitUntil:'domcontentloaded'});
  await p.waitForFunction(id=>document.querySelector('#project-name')?.value===id&&document.querySelector('.tl-clip'),{},id);
  await p.focus('.tl-clip');await p.keyboard.press('Enter');await p.waitForSelector('[data-fx-type=rgbChannelRoute]');
  assert.equal(await p.$eval('[data-fx-field=fromRed]',e=>e.value),'1');
  assert.equal(await p.$eval('[data-fx-field=fromBlue]',e=>e.value),'1');
  await open('image',png);await add();await set(matrix.swap);
  await p.waitForFunction(()=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(1040,540,1,1).data[2]>180);
  await p.click('#export-format-open');await p.click('input[value="prores4444Alpha"]');await p.click('#export-format-form button[type=submit]');
  const alpha=samples(await render(),'rgba');
  for(const [i,[x,y]] of points.entries()){
   const q=pixel(alpha,0,x,y,4); assert.ok(Math.abs(q[3]-(50+i*60))<=1);
   const expect=[i*47+16,40,202];for(let j=0;j<3;j++)assert.ok(Math.abs(q[j]-expect[j])<=4,JSON.stringify({q,expect}));
  }
  assert.equal(pixel(alpha,0,600,380,4)[3],0);
  assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({absoluteEngineCodeDelta:stats,permutationErrorCutThenMlt:mapped,alpha:'verified in Mac Chrome and ProRes4444'}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
