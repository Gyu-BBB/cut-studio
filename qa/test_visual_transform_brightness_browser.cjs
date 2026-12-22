const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', W=1280,H=720;
const patches=[
  {box:[480,300,624,380],rgb:[220,30,30]},
  {box:[640,300,720,380],rgb:[25,60,220]},
  {box:[580,410,700,470],rgb:[120,120,120]}
];
function fixture(file){
 const src=Buffer.alloc(W*H*4);
 for(const {box:[x0,y0,x1,y1],rgb} of patches)
  for(let y=y0;y<y1;y++)for(let x=x0;x<x1;x++)src.set([...rgb,255],(y*W+x)*4);
 execFileSync(ff,['-v','error','-y','-f','rawvideo','-pixel_format','rgba','-s',W+'x'+H,
   '-i','-','-frames:v','1','-threads','1',file],{input:src});
}
function pixels(file){
 const b=execFileSync(ff,['-v','error','-i',file,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:W*H*5});
 assert.equal(b.length,W*H*4);return b;
}
const point=(b,x,y)=>[...b.subarray((y*W+x)*4,(y*W+x+1)*4)];
function bounds(b,match){
 let a=W,c=H,d=-1,e=-1,count=0;
 for(let y=0;y<H;y++)for(let x=0;x<W;x++){
  const i=(y*W+x)*4;
  if(b[i+3]>=128&&match(b[i],b[i+1],b[i+2])){a=Math.min(a,x);c=Math.min(c,y);d=Math.max(d,x);e=Math.max(e,y);count++;}
 }
 assert.ok(count>4000,'expected filled patch');return [a,c,d+1,e+1];
}
function near(actual,want,tol,label){
 assert.ok(actual.every((v,i)=>Math.abs(v-want[i])<=tol),JSON.stringify({label,actual,want,tol}));
}
const red=(r,g,b)=>r>150&&g<80&&b<80, blue=(r,g,b)=>r<80&&g<100&&b>150;
// Independent +90° clockwise, 1.5× oversized image and 55%/45% clip center:
// (x,y) maps to (704-1.5(y-360), 324+1.5(x-640)).
const wantRed=[674,84,794,300], wantBlue=[674,324,794,444],
      gray=[584,324], clean=[700,310];
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const image=path.join(c.store,'visual-parity.png');fixture(image);
  const downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
  const cdp=await p.createCDPSession();await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.click('#project-new');
  await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(image);
  await p.waitForFunction(()=>document.querySelector('.asset-name')?.textContent==='visual-parity.png');
  await p.click('.asset-add');
  const field=k=>'#inspector [data-clip-field="'+k+'"]';
  const set=async(k,value)=>{
    const selector=field(k);
    await p.$eval(selector,(n,v)=>{n.value=String(v);n.dispatchEvent(new Event('change',{bubbles:true}));},value);
    assert.equal(Number(await p.$eval(selector,n=>n.value)),value);
  };
  await set('duration',.5); await set('x',55); await set('y',45);
  await set('scale',150); await set('rotation',90); await set('opacity',75);
  const sleep=ms=>new Promise(r=>setTimeout(r,ms));
  const still=async()=>{
    const before=new Set(fs.readdirSync(downloads));
    await p.click('#export-frame-png');
    for(let i=0;i<120;i++){
     const name=fs.readdirSync(downloads).find(n=>!before.has(n)&&n.endsWith('.png')&&!n.startsWith('.'));
     if(name){const f=path.join(downloads,name);const b=pixels(f);fs.unlinkSync(f);return b;} await sleep(50);
    }
    throw Error('PNG preview download timed out');
  };
  const mov=async()=>{
    await p.click('#export-format-open');
    await p.click('#export-format-form input[value=prores4444Alpha]');
    await p.click('#export-format-form button[type=submit]');
    const old=await p.$eval('#export-link',e=>e.getAttribute('href'));
    await p.click('#project-export');
    await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==old;},{timeout:30000},old);
    return pixels(path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download)));
  };
  await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  const id=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
  const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  const clip=saved.clips[0];
  assert.deepEqual([clip.x,clip.y,clip.scale,clip.rotation,clip.opacity],[.55,.45,1.5,90,.75]);
  await p.reload({waitUntil:'networkidle0'});await p.click('.tl-clip[data-kind=image]');
  for(const [k,v] of Object.entries({x:55,y:45,scale:150,rotation:90,opacity:75}))
    assert.equal(Number(await p.$eval(field(k),n=>n.value)),v,k);
  await p.waitForFunction(()=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(730,190,1,1).data[3]>=180);
  const baseP=await still(),baseF=await mov();
  for(const [b,label] of [[baseP,'preview PNG'],[baseF,'ProRes 4444']]){
    near(bounds(b,red),wantRed,2,label+' red bounds');near(bounds(b,blue),wantBlue,2,label+' blue bounds');
    near(point(b,730,190),[220,30,30,191],6,label+' opacity');assert.equal(point(b,...clean)[3],0);
    near(point(b,...gray),[120,120,120,191],4,label+' midgray');
  }
  const report={red:[bounds(baseP,red),bounds(baseF,red)],blue:[bounds(baseP,blue),bounds(baseF,blue)],brightness:{}};
  for(const [v,want] of [[25,150],[-25,90]]){
   await set('brightness',v);
   const a=await still(),b=await mov(),pixA=point(a,...gray),pixB=point(b,...gray);
   near(pixA,[want,want,want,191],4,'preview signed brightness');
   near(pixB,[want,want,want,191],4,'output signed brightness');
   near(pixA,pixB,4,'preview/output parity');assert.equal(point(a,...clean)[3],0);assert.equal(point(b,...clean)[3],0);
   report.brightness[v]=[pixA,pixB];
  }
  assert.deepEqual(c.errors,[]);
  console.log('PASS GFX-03 transform save/reopen and COL-01 signed brightness; actual Chrome and decoded ProRes parity:',JSON.stringify(report));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
