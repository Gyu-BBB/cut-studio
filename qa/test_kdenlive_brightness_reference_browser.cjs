// Optional independent-engine QA using Kdenlive's existing, authorized macOS bundle.
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {createHash}=require('node:crypto'),{execFileSync}=require('node:child_process');
const app=process.env.CUT_STUDIO_KDENLIVE_BUNDLE;
assert.ok(app,'Set CUT_STUDIO_KDENLIVE_BUNDLE to the existing Kdenlive .app.');
assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const melt=path.join(app,'Contents/MacOS/melt');
const effect=fs.readFileSync(path.join(app,'Contents/Resources/effects/avfilter_eq.xml'));
assert.match(effect.toString(),/name="av.brightness" max="1" min="-1" default="0"/);
const effectHash=createHash('sha256').update(effect).digest('hex');
const version=execFileSync(melt,['-version'],{encoding:'utf8',timeout:15000}).split('\n')[0];
const width=1280,height=720,fps=30,frames=12;
function run(bin,args,extra={}){
 return execFileSync(bin,args,{timeout:40000,maxBuffer:width*height*frames+1,shell:false,stdin:'ignore',...extra});
}
function samples(file){
 const raw=run(ff,['-v','error','-i',file,'-map','0:v:0','-pix_fmt','gray','-f','rawvideo','-threads','1','-']);
 assert.equal(raw.length,width*height*frames);
 return [0,5,11].map(n=>Array.from({length:5},(_,i)=>raw[n*width*height+height/2*width+128+i*256]));
}
const delta=(a,b)=>a.map((row,n)=>row.map((v,i)=>v-b[n][i]));
(async()=>{
 const c=await launch();
 try{
  const src=path.join(c.store,'gray-steps.mp4');
  run(ff,['-v','error','-f','lavfi','-i',
    'nullsrc=s=1280x720:r=30,geq=lum=\'32+40*floor(X/256)+N\':cb=128:cr=128',
    '-frames:v',String(frames),'-c:v','libx264','-crf','11','-pix_fmt','yuv420p','-threads','1',src]);
  const srcBytes=fs.readFileSync(src);
  function nativeReplay(level){
   const out=path.join(c.store,'kdenlive-'+level+'.mkv');
   // Replays the parameters from the packaged effect through its stock MLT filter,
   // not through Cut Studio, and does not load edited projects, presets or plugins.
   run(melt,['-profile','atsc_720p_30',src,'in=0','out=11','-filter','avfilter.eq',
    'av.brightness='+level,'-consumer','avformat:'+out,'vcodec=ffv1','an=1','threads=1','real_time=-1','-silent']);
   return samples(out);
  }
  const k0=nativeReplay(0),k1=nativeReplay(.20);
  const post=async(route,body,file)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const {asset}=await post('api/assets',srcBytes,'qa-kdenlive-steps.mp4');
  const id='qa-kdenlive-gain';
  await post('api/save',{version:1,id,name:id,width,height,fps,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],
   clips:[{id:'clip',kind:'video',trackId:'v',assetId:asset.id,start:0,sourceIn:0,duration:frames/fps}]});
  const p=c.page;
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(id=>document.querySelector('#project-name').value===id&&document.querySelector('.tl-clip'),{},id);
  await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');
  await p.waitForSelector('#preset-export');
  async function exportSamples(){
   const before=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==old;},{timeout:40000},before);
   return samples(path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download)));
  }
  const c0=await exportSamples();
  const preset=path.join(c.store,'qa-brightness.cutpreset.json');
  fs.writeFileSync(preset,JSON.stringify({schema:'cut-studio.visual-preset',version:1,name:'QA brightness 0.20',settings:{brightness:.20}}));
  p.removeAllListeners('dialog');let confirmations=0;
  p.on('dialog',d=>{confirmations++;return d.accept();});
  await (await p.$('#preset-file')).uploadFile(preset);
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('프리셋을 적용'));
  assert.equal(confirmations,1);
  const done=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await done;
  const data=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  assert.equal(data.clips[0].brightness,.20);
  const c1=await exportSamples();
  const k=delta(k1,k0),cut=delta(c1,c0),control=delta(k0,c0);
  assert.ok(control.flat().every(d=>Math.abs(d)<=4),JSON.stringify({control}));
  for(const base of [k0,c0])assert.ok(base[2][0]-base[0][0]>=7,'time-distinct control frames');
  assert.ok(k.flat().every(v=>v>=22));
  assert.ok(cut.flat().every(v=>v>=2));
  assert.ok(cut[1][4]-cut[1][0]>=25,'multiplicative native brightness is not a flat shift');
  assert.ok(k[1][0]-cut[1][0]>=20,'same parameter label/value must not imply parity');
  assert.ok(fs.readFileSync(path.join(c.store,'media',asset.id+'.mp4')).equals(srcBytes));
  assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({version,effectHash,k0,c0,k1,c1,kdenliveDelta:k,cutStudioDelta:cut,control,frames},null,2));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
