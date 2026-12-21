// Mac: node qa/test_graphic_blend_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3',w=1280,h=720;
const lower=[64,128,192,128],upper=[192,128,64,128];
const pts=[[500,300],[330,300],[955,300],[100,100]];
const shots={};
function blend(mode,b,s){
  const ba=b[3]/255,sa=s[3]/255,a=sa+ba*(1-sa);
  if(a===0)return [0,0,0,0];
  return b.slice(0,3).map((B,i)=>{
    const S=s[i],mixed=mode==='multiply'?B*S/255:mode==='screen'?B+S-B*S/255:
      mode==='overlay'?(B<127.5?2*B*S/255:255-2*(255-B)*(255-S)/255):S;
    return Math.round(((1-sa)*ba*B+(1-ba)*sa*S+ba*sa*mixed)/a);
  }).concat(Math.round(a*255));
}
const zero=[0,0,0,0],black=[0,0,0,255];
function samples(mode,transparent){
 return [[lower,upper],[lower,zero],[zero,upper],[zero,zero]].map(([b,s])=>blend(mode,transparent?b:blend('normal',black,b),s));
}
function fixture(dir,name,rgba,x0,x1){
 const out=path.join(dir,name),p=Buffer.alloc(w*h*4);
 for(let y=200;y<500;y++)for(let x=x0;x<x1;x++)p.set(rgba,(y*w+x)*4);
 execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgba','-video_size',w+'x'+h,'-i','-',
    '-frames:v','1','-threads','1','-c:v','png',out],{input:p});
 return out;
}
function check(key,actual,expected,cap){
 const errors=actual.flatMap((px,j)=>px.map((v,i)=>Math.abs(v-expected[j][i])));
 const max=Math.max(...errors);shots[key]={max,actual};
 assert.ok(max<=cap,JSON.stringify({key,max,actual,expected}));
}
function pixels(src){
  const raw=execFileSync(ff,['-v','error','-i',src,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:8*1024*1024});
  return pts.map(([x,y])=>[...raw.subarray((y*w+x)*4,(y*w+x)*4+4)]);
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const post=async(route,d,filename)=>{
    const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',
      ...(filename?{'X-Filename':filename}:{})},body:filename?d:JSON.stringify(d)});
    const data=await r.json();return {ok:r.ok,status:r.status,data};
  };
  const a='base.png',b='top.png';
  const [ab,bb]=await Promise.all([post('api/assets',fs.readFileSync(fixture(c.store,a,lower,240,850)),a),
    post('api/assets',fs.readFileSync(fixture(c.store,b,upper,450,1060)),b)]);
  assert.ok(ab.ok&&bb.ok);
  const base=ab.data.asset,top=bb.data.asset;
  const image=(id,assetId)=>({id,assetId,trackId:'visual',kind:'image',start:0,duration:4/30});
  const doc={version:1,id:'blend-qa',name:'Blend QA',width:w,height:h,fps:30,assets:[base,top],
   tracks:[{id:'visual',name:'Blend track',type:'visual'}],clips:[image('lower',base.id),image('upper',top.id)],exportRange:{in:0,out:1/30}};
  assert.ok((await post('api/save',doc)).ok);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(()=>localStorage.setItem('cutStudioLast','blend-qa'));
  const reopen=async()=>{
    await p.reload({waitUntil:'networkidle0'});
    await p.waitForFunction(()=>document.querySelector('#project-name').value==='Blend QA'&&document.querySelectorAll('.tl-clip').length===2);
  };
  await reopen();
  const selectTop=()=>p.$eval('.tl-clip[data-clip-id=upper]',e=>e.focus()).then(()=>p.keyboard.press('Enter'));
  const modeSel='[data-clip-field=blendMode]';
  await selectTop();
  assert.match(await p.$eval(modeSel,e=>e.parentElement.textContent),/혼합 모드/);
  async function preview(mode){
    const exact=samples(mode,false);
    await p.waitForFunction((coords,wanted)=>{
      const d=document.querySelector('#viewer-canvas').getContext('2d');
      return coords.every(([x,y],i)=>[...d.getImageData(x,y,1,1).data].every((v,k)=>Math.abs(v-wanted[i][k])<=4));
    },{timeout:7000},pts,exact);
    const actual=await p.evaluate(coords=>{const d=document.querySelector('#viewer-canvas').getContext('2d');return coords.map(([x,y])=>[...d.getImageData(x,y,1,1).data]);},pts);
    check('browser-'+mode,actual,exact,4);
  }
  async function render(button){
    const old=await p.$eval('#export-link',n=>n.getAttribute('href'));
    await p.click(button);
    await p.waitForFunction(old=>{
      const n=document.querySelector('#export-link');return (!n.hidden&&n.getAttribute('href')!==old)||document.querySelector('#project-status').dataset.state==='error';
    },{timeout:35000},old);
    if(await p.$eval('#export-link',n=>n.hidden))throw Error(await p.$eval('#project-status',n=>n.textContent));
    return path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
  }
  await preview('normal');
  for(const mode of ['multiply','screen','overlay']){
    await p.select(modeSel,mode);await preview(mode);
    await p.click('#sequence-marks');
    const zip=await render('#range-png-sequence');
    const png=path.join(c.store,mode+'.png');
    execFileSync(py,['-c','import sys,pathlib,zipfile; z=zipfile.ZipFile(sys.argv[1]); assert z.namelist()==["frame_00000000.png"]; pathlib.Path(sys.argv[2]).write_bytes(z.read(z.namelist()[0]))',zip,png]);
    check('ffmpeg-png-'+mode,pixels(png),samples(mode,true),3);
    check('ffmpeg-mp4-'+mode,pixels(await render('#project-export')),samples(mode,false),5);
  }
  await p.click('#project-save');
  await p.waitForFunction(()=>/저장했어요/.test(document.querySelector('#project-status').textContent));
  const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects/blend-qa.cutstudio.json'),'utf8'));
  assert.equal(saved.clips.find(c=>c.id==='upper').blendMode,'overlay');assert.ok(!saved.clips[0].blendMode);
  await reopen();await selectTop();
  await p.select('#ui-language','en');assert.match(await p.$eval(modeSel,e=>e.parentElement.textContent),/Blend mode.*Multiply.*Screen.*Overlay/);
  assert.equal(await p.$eval(modeSel,e=>e.value),'overlay');
  await preview('overlay');
  await p.click('#export-format-open');
  await p.click('#export-format-form input[value=prores4444Alpha]');
  await p.click('#export-format-form button[type=submit]');
  check('ffmpeg-alpha-mov-overlay',pixels(await render('#project-export')),samples('overlay',true),5);
  const noblend={...saved,clips:saved.clips.map(c=>({...c,blendMode:'unknown'}))};
  assert.equal((await post('api/save',noblend)).status,400);
  const exchange=await post('api/exchange/edl/export',saved);assert.equal(exchange.status,400);
  const contradictory=structuredClone(saved);
  contradictory.clips[1].transition={fromId:'lower',kind:'wipeLeft',duration:.05};
  assert.equal((await post('api/save',contradictory)).status,400);
  const masked=structuredClone(saved);
  masked.id='blend-masked';masked.name='Blend Masked QA';
  Object.assign(masked.clips[1],{maskShape:'rectangle',maskWidth:.24,maskHeight:.9,maskX:.5,maskY:.5,opacity:.5});
  assert.ok((await post('api/save',masked)).ok);
  await p.evaluate(()=>localStorage.setItem('cutStudioLast','blend-masked'));
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='Blend Masked QA');
  const maskedSamples=t=>[[lower,upper.slice(0,3).concat(64)],[lower,zero],[zero,zero],[zero,zero]]
    .map(([b,s])=>blend('overlay',t?b:blend('normal',black,b),s));
  const maskExpected=maskedSamples(false);
  await p.waitForFunction((coords,wanted)=>{
    const d=document.querySelector('#viewer-canvas').getContext('2d');
    return coords.every(([x,y],i)=>[...d.getImageData(x,y,1,1).data].every((v,k)=>Math.abs(v-wanted[i][k])<=4));
  },{timeout:7000},pts,maskExpected);
  await p.click('#sequence-marks');
  const maskZip=await render('#range-png-sequence'),maskFile=path.join(c.store,'masked.png');
  execFileSync(py,['-c','import sys,pathlib,zipfile; pathlib.Path(sys.argv[2]).write_bytes(zipfile.ZipFile(sys.argv[1]).read("frame_00000000.png"))',maskZip,maskFile]);
  check('ffmpeg-png-mask-opacity',pixels(maskFile),maskedSamples(true),3);
  await p.evaluate(()=>localStorage.setItem('cutStudioLast','blend-qa'));await reopen();await selectTop();
  await p.select(modeSel,'normal');await preview('normal');
  assert.deepEqual(c.errors,[]);
  console.log('PASS real Mac Chrome: blend modes, opaque preview vs decoded PNG sequence RGBA and MP4, save/reopen and guardrails',JSON.stringify(shots));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
