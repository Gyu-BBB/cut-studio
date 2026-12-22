// Mac: CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_cross_profile_preset_fidelity_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const w=1280,h=720,frameBytes=w*h*4;
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const effects=[
 {type:'chromaKey',enabled:true,keyColor:'#00ff00',tolerance:26,softness:0,spill:0},
 {type:'posterize',enabled:true,levels:7}
];
const settings={brightness:.2,saturation:1.15,contrast:1.1,scale:.48,effects,
 motionKeys:[{t:0,x:.35,y:.5,ease:'smooth'},{t:1,x:.65,y:.5,ease:'linear'}],
 transformKeys:{opacity:[{t:0,v:1,ease:'linear'},{t:1,v:.5,ease:'linear'}]}};
const targetOwned={maskShape:'rectangle',maskX:.5,maskY:.5,maskWidth:.5,maskHeight:.8,volume:.75,
 audioFX:{eq:{enabled:true,bands:[{frequency:613,gain:2,q:1}]}}};
async function save(c){
 const p=c.page;
 const done=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
 await p.click('#project-save');await done;
 return snapshot(c);
}
const snapshot=c=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',c.id+'.cutstudio.json')));
async function ready(c,reload=false){
 const p=c.page;
 if(!reload){await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),c.id);}
 await p.reload({waitUntil:'networkidle0'});
 await p.waitForFunction(id=>document.querySelector('#project-name').value===id&&document.querySelector('.tl-clip'),{},c.id);
 await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');await p.waitForSelector('#preset-export');
}
async function prep(c,id,bytes,visual){
 c.id=id;
 const post=async(route,body,file)=>{
  const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?body:JSON.stringify(body)});
  assert.ok(r.ok,await r.clone().text());return r.json();
 };
 const {asset}=await post('api/assets',bytes,'qa02-tile-tone.mp4');c.asset=asset;
 const clip={id:'clip',kind:'video',trackId:'v',assetId:asset.id,start:0,sourceIn:2/30,duration:.4,...targetOwned,...visual};
 await post('api/save',{version:1,id,name:id,width:w,height:h,fps:30,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],clips:[clip]});
 await ready(c);
 const directory=path.join(c.store,'downloads');fs.mkdirSync(directory);c.downloads=directory;
 const cdp=await c.page.createCDPSession();await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:directory});
}
async function render(c){
 const p=c.page;
 await p.click('#export-format-open');
 await p.click('#export-format-form input[value=prores4444Alpha]');
 await p.click('#export-format-form button[type=submit]');
 const before=await p.$eval('#export-link',e=>e.getAttribute('href'));
 await p.click('#project-export');
 await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==old;},{timeout:40000},before);
 return path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
}
function decoded(file){
 const codec=JSON.parse(execFileSync(fp,['-v','error','-count_frames','-show_streams','-of','json',file])).streams;
 const video=codec.find(v=>v.codec_type==='video'),audio=codec.find(a=>a.codec_type==='audio');
 assert.deepEqual([video.codec_name,video.profile,video.width,video.height,video.nb_read_frames,audio.codec_name,audio.sample_rate,audio.channels],
                ['prores','4444',w,h,'12','pcm_s24le','48000',2]);
 const rgba=execFileSync(ff,['-v','error','-i',file,'-vf',"select='eq(n,0)+eq(n,5)+eq(n,10)',format=rgba",
                            '-fps_mode','passthrough','-threads','1','-f','rawvideo','-'],{maxBuffer:frameBytes*4});
 assert.equal(rgba.length,frameBytes*3);
 const pcm=execFileSync(ff,['-v','error','-i',file,'-vn','-f','s24le','-']);
 assert.ok(pcm.length>1000&&pcm.some(v=>v!==0),'must compare non-silent decoded PCM');
 return {rgba,pcm};
}
function summarize(rgba){
 return [0,1,2].map(i=>{
  let minX=w,maxX=-1,above=0,uncovered=0;const base=i*frameBytes;
  for(let y=0;y<h;y++)for(let x=0;x<w;x++){
   const a=rgba[base+(y*w+x)*4+3];
   if(a>30){minX=Math.min(x,minX);maxX=Math.max(x,maxX);above++;}
   else if(a===0)uncovered++;
  }
  assert.ok(above>10000&&uncovered>600000);
  const at=(x,y)=>rgba[base+(y*w+x)*4+3];
  const x=Math.round((minX+maxX)/2), foreground=at(x,360), keyed=at(x,230);
  assert.ok(Math.abs(foreground-[255,202,149][i])<=4,JSON.stringify({i,foreground}));
  assert.equal(keyed,0,'actual internal green patch must key away within the local mask');
  return {minX,maxX,above,uncovered,foreground,keyed};
 });
}
function compare(a,b){
 let rgb=0,alpha=0;
 for(let i=0;i<a.rgba.length;i+=4){
  const av=a.rgba[i+3],bv=b.rgba[i+3];
  alpha=Math.max(alpha,Math.abs(av-bv));
  if(av>0&&bv>0)for(let j=0;j<3;j++)rgb=Math.max(rgb,Math.abs(a.rgba[i+j]-b.rgba[i+j]));
 }
 assert.ok(rgb<=1&&alpha===0,JSON.stringify({rgb,alpha}));
 assert.ok(a.pcm.equals(b.pcm),'expected byte-identical decoded signed PCM24');
 return {rgb,alpha,pcmBytes:a.pcm.length,maxPcmSampleDelta:0};
}
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const a=await launch();let b;
 try{
  b=await launch();assert.notEqual(a.info,b.info);assert.notEqual(a.store,b.store);
  const fixture=path.join(a.store,'tile-tone.mp4');
  execFileSync(ff,['-v','error','-f','lavfi','-i',
    'color=c=0x00ff00:s=192x108:r=30:d=0.7,drawbox=x=28:y=20:w=136:h=68:color=0xd93f7d:t=fill',
    '-f','lavfi','-i','sine=f=613:r=48000:d=0.7','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-threads','1','-shortest',fixture]);
  const bytes=fs.readFileSync(fixture);await prep(a,'qa02-source',bytes,settings);await prep(b,'qa02-target',bytes,{});
  const sameLibrary=c=>c.page.evaluate(()=>localStorage.getItem('cut-studio-visual-preset-library-v1'));
  assert.equal(await sameLibrary(a),null);assert.equal(await sameLibrary(b),null);assert.notEqual(a.asset.id,b.asset.id);
  await a.page.type('#preset-title','QA 색·공간·알파');
  await a.page.click('#preset-export');
  let presetFile;
  for(let i=0;i<120&&!presetFile;i++){
   presetFile=fs.readdirSync(a.downloads).find(f=>f.endsWith('.cutpreset.json'));
   if(!presetFile)await sleep(50);
  }
  assert.ok(presetFile,'actual preset browser download');
  const real=path.join(a.downloads,presetFile),portable=JSON.parse(fs.readFileSync(real));
  assert.deepEqual([portable.schema,portable.version],['cut-studio.visual-preset',1]);
  assert.deepEqual(Object.fromEntries(Object.keys(settings).map(k=>[k,portable.settings[k]])),settings);
  for(const k of [...Object.keys(targetOwned),'assetId','duration','sourceIn','start'])assert.ok(!(k in portable.settings),k);
  const srcPath=path.join(a.store,'projects',a.id+'.cutstudio.json'),beforeSource=fs.readFileSync(srcPath);
  const source=decoded(await render(a)), beforeTarget=snapshot(b).clips[0];
  assert.equal(beforeTarget.audioFX.eq.enabled,true);
  assert.equal(beforeTarget.audioFX.eq.bands[0].gain,2);
  const baseline=decoded(await render(b));
  assert.ok(!baseline.rgba.equals(source.rgba),'non-vacuous expected before/after visual difference');
  const p=b.page;
  let dialogs=0, approve=false;
  p.removeAllListeners('dialog');p.on('dialog',d=>{dialogs++;return approve?d.accept():d.dismiss();});
  const pick=async file=>(await p.$('#preset-file')).uploadFile(file);
  await pick(real);await p.waitForFunction(()=>!document.querySelector('#preset-import').disabled);
  assert.equal(dialogs,1);assert.deepEqual((await save(b)).clips[0],beforeTarget);
  const bad=path.join(b.store,'unsupported.cutpreset.json');
  fs.writeFileSync(bad,JSON.stringify({...portable,settings:{...portable.settings,maskShape:'ellipse',audioFX:{}}}));
  await pick(bad);await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('지원하지 않는 항목'));
  assert.equal(dialogs,1);assert.deepEqual((await save(b)).clips[0],beforeTarget);
  approve=true;
  await pick(real);
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('프리셋을 적용'));
  assert.equal(dialogs,2);
  const after=(await save(b)).clips[0];
  assert.deepEqual(Object.fromEntries(Object.keys(settings).map(k=>[k,after[k]])),settings);
  for(const k of [...Object.keys(targetOwned),'assetId','sourceIn','start','duration'])assert.deepEqual(after[k],beforeTarget[k],k);
  await ready(b,true);
  assert.equal(await sameLibrary(b),null);
  const output=decoded(await render(b)), geometry=summarize(output.rgba);
  assert.ok(geometry[0].minX<geometry[1].minX&&geometry[1].minX<geometry[2].minX,'motion must change decoded coordinates');
  assert.ok(baseline.pcm.equals(output.pcm),'native visual preset must not alter target PCM');
  const tolerance=compare(source,output);
  assert.deepEqual(fs.readFileSync(srcPath),beforeSource);
  for(const c of [a,b]){
   assert.deepEqual(c.errors,[]);
   assert.ok(fs.readFileSync(path.join(c.store,'media',c.asset.id+'.mp4')).equals(bytes));
  }
  console.log('QA-02 native v1 independently reapplied; '+JSON.stringify({geometry,tolerance,cancelled:true,invalidFieldsRejected:true}));
 }finally{await Promise.all([a.cleanup(),b?.cleanup()].filter(Boolean));}
})().catch(e=>{console.error(e);process.exitCode=1;});
