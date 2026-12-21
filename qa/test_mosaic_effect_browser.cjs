// Mac: node qa/test_mosaic_effect_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3',w=1280,h=720;
const coords=[[400,210],[430,220],[610,210],[795,390],[700,205],[150,250],[180,260],[0,0]];
const shape=(x,y)=>[Math.floor(x/8)%2?232:28,Math.floor(y/8)%2?209:31,160,x>=1100||y<30?0:Math.floor(x/8)%2?128:192];
const rows=Buffer.alloc(w*h*4);
for(let y=0;y<h;y++)for(let x=0;x<w;x++)rows.set(shape(x,y),(y*w+x)*4);
// Avoid conflating different browser/FFmpeg YUV chroma resamplers with
// mosaic grid geometry: put stable flat colors around the six sample centers.
for(const [i,cx] of [426,639,853].entries())for(const [j,cy] of [270,450].entries())
  for(let y=cy-7;y<=cy+7;y++)for(let x=cx-7;x<=cx+7;x++)
    rows.set([72+i*50,66+j*82,190-i*40,i===1?128:192],(y*w+x)*4);
const decode=dest=>{
 const raw=execFileSync(ff,['-v','error','-i',dest,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:8*1024*1024});
 return coords.map(([x,y])=>[...raw.subarray((y*w+x)*4,(y*w+x)*4+4)]);
};
const different=(a,b)=>a.some((x,i)=>Math.abs(x-b[i])>8);
const same=(a,b,tol=3)=>a.every((x,i)=>Math.abs(x-b[i])<=tol);
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const img=path.join(c.store,'texture.png'),vid=path.join(c.store,'texture.mp4');
  execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgba','-video_size',w+'x'+h,'-i','-','-frames:v','1','-c:v','png','-threads','1',img],{input:rows});
  execFileSync(ff,['-v','error','-loop','1','-i',img,'-t','0.8','-r','30','-pix_fmt','yuv420p','-c:v','libx264','-crf','12',vid]);
  const post=async(route,d,filename)=>{
    const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',
      ...(filename?{'X-Filename':filename}:{})},body:filename?d:JSON.stringify(d)});
    return {ok:r.ok,body:await r.json(),status:r.status};
  };
  const files=await Promise.all([post('api/assets',fs.readFileSync(img),'texture.png'),post('api/assets',fs.readFileSync(vid),'texture.mp4')]);
  const [a,b]=files.map(f=>f.body.asset);
  const docs=['image','video'].map((kind,i)=>({version:1,id:'mosaic-'+kind,name:'Mosaic '+kind,width:w,height:h,fps:30,
    tracks:[{id:'visual',name:'Visual',type:'visual'}],assets:[i?b:a],clips:[{id:'clip',kind,assetId:i?b.id:a.id,trackId:'visual',start:0,duration:.2}],
    exportRange:{in:0,out:1/30}}));
  for(const d of docs)assert.ok((await post('api/save',d)).ok);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(d){
    await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),d.id);
    await p.reload({waitUntil:'networkidle0'});
    await p.waitForFunction(name=>document.querySelector('#project-name').value===name&&document.querySelector('.tl-clip'),{},d.name);
    await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');
  }
  const values=()=>p.evaluate(coords=>{const ctx=document.querySelector('#viewer-canvas').getContext('2d');return coords.map(([x,y])=>[...ctx.getImageData(x,y,1,1).data]);},coords);
  async function ready(pattern=true){
    await p.waitForFunction((coords,pattern)=>{
      const ctx=document.querySelector('#viewer-canvas').getContext('2d');
      const [x,y]=coords[0],[u,v]=coords[1];
      const a=ctx.getImageData(x,y,1,1).data,b=ctx.getImageData(u,v,1,1).data,o=ctx.getImageData(...coords[5],1,1).data;
      return (o[2]>80)&&([0,1,2].some(i=>Math.abs(a[i]-b[i])>8)===pattern);
    },{timeout:10000},coords,pattern);
  }
  async function add(){
    await p.select('#fx-type','privacyMosaic');await p.click('#fx-add');
    await p.$eval('[data-fx-type=privacyMosaic] [data-fx-field=mosaicSize]',n=>{n.value='25';n.dispatchEvent(new Event('change',{bubbles:true}));});
    await ready(false);
  }
  async function save(d){
    await p.click('#project-save');
    await p.waitForFunction(()=>/저장했어요|saved/i.test(document.querySelector('#project-status').textContent));
    return JSON.parse(fs.readFileSync(path.join(c.store,'projects',d.id+'.cutstudio.json')));
  }
  async function render(button){
    const old=await p.$eval('#export-link',n=>n.getAttribute('href'));
    await p.click(button);
    await p.waitForFunction(old=>{
      const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old||document.querySelector('#project-status').dataset.state==='error';
    },{timeout:35000},old);
    if(await p.$eval('#export-link',n=>n.hidden))throw Error(await p.$eval('#project-status',n=>n.textContent));
    return path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
  }
  await open(docs[0]);await ready();
  const imBase=await values();
  await add();const imFx=await values();
  assert.ok(same(imFx[0],imFx[1])&&different(imFx[0],imBase[0])&&imFx.slice(5).every((px,i)=>same(px,imBase[i+5])),JSON.stringify({imFx,imBase}));
  assert.match(await p.$eval('[data-fx-type=privacyMosaic] legend',n=>n.textContent),/모자이크/);
  const original=await save(docs[0]);assert.deepEqual(original.clips[0].effects[0],{type:'privacyMosaic',enabled:true,mosaicSize:25,mosaicLeft:25,mosaicTop:25,mosaicWidth:50,mosaicHeight:50});
  assert.equal((await post('api/exchange/edl/export',original)).status,400);
  const overflow=structuredClone(original);overflow.clips[0].effects.unshift(...Array(8).fill({type:'posterize',levels:5}));
  assert.equal((await post('api/save',overflow)).status,400);
  await open(docs[0]);await ready(false);
  assert.equal(await p.$eval('[data-fx-field=mosaicSize]',n=>n.value),'25');
  await p.click('#sequence-marks');
  const zip=await render('#range-png-sequence');
  const png=path.join(c.store,'rendered.png');
  execFileSync(py,['-c','import sys,pathlib,zipfile; pathlib.Path(sys.argv[2]).write_bytes(zipfile.ZipFile(sys.argv[1]).read("frame_00000000.png"))',zip,png]);
  const decoded=decode(png), input=decode(img);
  assert.ok(same(decoded[0],decoded[1])&&different(decoded[0],input[0])&&[128,192].some(a=>Math.abs(decoded[0][3]-a)<=1),JSON.stringify({decoded,input}));
  assert.ok(decoded.slice(5).every((px,i)=>input[i+5][3]===0?px[3]===0:same(px,input[i+5],1)),JSON.stringify({decoded,input}));
  await p.click('[data-fx-type=privacyMosaic] .fx-enabled');await ready();
  assert.ok((await values()).every((px,i)=>same(px,imBase[i])));
  await open(docs[1]);await ready();
  const vidBase=await values();await add();
  const vidFx=await values();
  await p.select('#ui-language','en');assert.equal(await p.$eval('[data-fx-type=privacyMosaic] legend',n=>n.textContent),'Mosaic (privacy)');
  const file=await render('#project-export'),v=decode(file);
  assert.ok(same(v[0],v[1],5)&&different(v[0],vidBase[0]),JSON.stringify({v,vidBase,vidFx}));
  // Compare export against the identical FFmpeg pipeline with mosaic bypassed, not a different Chrome YUV decoder.
  await p.click('[data-fx-type=privacyMosaic] .fx-enabled');await ready();
  const noFx=decode(await render('#project-export'));
  assert.ok(v.slice(5,7).every((px,i)=>same(px,noFx[i+5],9)),JSON.stringify({v,noFx,vidBase,vidFx}));
  await p.click('[data-fx-type=privacyMosaic] .fx-enabled');await ready(false);
  assert.ok(v.slice(0,5).every((px,i)=>same(px,vidFx[i],12)),JSON.stringify({v,vidBase,vidFx}));
  await save(docs[1]);
  // Force WebGL unavailable. The program monitor must not display original footage.
  await p.evaluateOnNewDocument(()=>{
    const raw=HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext=function(k,...args){return k==='webgl2'?null:raw.call(this,k,...args);};
  });
  await open(docs[1]);
  await p.waitForFunction(()=>/Mosaic preview failed/.test(document.querySelector('#project-status').textContent),{timeout:7000});
  assert.ok((await values()).every(px=>same(px,[0,0,0,255],0)));
  assert.deepEqual(c.errors,[]);
  console.log('PASS real Mac Chrome: masked mosaic ROI, source remains untouched, bypass and reopen, RGBA PNG and 30fps MP4, and fail-closed monitor',JSON.stringify({imFx,decoded,vidFx,mp4:v}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
