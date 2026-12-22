'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',py='/opt/homebrew/bin/python3',mac='/System/Library/ColorSync/Profiles';
const colors=[[205,49,113],[40,195,115],[96,130,147],[221,24,24],[100,100,100]],base=[37,91,143];
const w=1280,h=720;
const wait=()=>new Promise(r=>setTimeout(r,75));
function expected(p){
 const lin=p.map(v=>{const x=v/255;return x<=.04045?x/12.92:((x+.055)/1.055)**2.4;});
 return [[1.22494,-.22494,0],[-.042057,1.042057,0],[-.019638,-.078636,1.098274]].map(row=>{
  const x=Math.max(0,Math.min(1,row.reduce((sum,v,i)=>sum+v*lin[i],0)));
  return Math.round(255*(x<=.0031308?12.92*x:1.055*x**(1/2.4)-.055));
 });
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const dir=path.join(c.store,'download');fs.mkdirSync(dir);
  const session=await p.createCDPSession();
  await session.send('Page.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
  const headers={'X-Cut-Studio':'local','Content-Type':'application/json'};
  async function post(route,payload){return fetch(c.info+route,{method:'POST',headers,body:JSON.stringify(payload)});}
  async function newPNG(name,profile,rgb,alpha=false){
   const f=path.join(c.store,name),icc=profile?path.join(mac,profile):'';
   execFileSync(py,['-B','-c',[
    'from pathlib import Path',
    'import json,struct,sys,zlib',
    'from srgb_still import _chunk',
    'f,icc,arr,alpha=sys.argv[1:]',
    'lines=json.loads(arr); channels=4 if alpha=="1" else 3',
    'scan=b"\\0" + b"".join(bytes((a if len(a)==4 else [*a,255]) if channels==4 else a[:3]) for i in range(1280) for a in [lines[min(len(lines)-1,i//160)]])',
    'header=struct.pack(">IIBBBBB",1280,720,8,6 if channels==4 else 2,0,0,0)',
    'tag=_chunk(b"iCCP",b"Fixture\\0\\0"+zlib.compress(Path(icc).read_bytes())) if icc else b""',
    'Path(f).write_bytes(b"\\x89PNG\\r\\n\\x1a\\n"+_chunk(b"IHDR",header)+tag+_chunk(b"IDAT",zlib.compress(scan*720))+_chunk(b"IEND",b""))'
   ].join(';'),f,icc,JSON.stringify(rgb),alpha?'1':'0']);
   const file=fs.readFileSync(f);
   const r=await fetch(c.info+'api/assets',{method:'POST',headers:{...headers,'Content-Type':'application/octet-stream','X-Filename':name},body:file});
   assert.ok(r.ok,await r.clone().text());
   return {...(await r.json()).asset,fixture:file};
  }
  const lower=await newPNG('base.png','sRGB Profile.icc',[base]);
  const upper=await newPNG('overlay.png','Display P3.icc',colors);
  const bad=await newPNG('untagged.png','',[base]);
  const alpha=await newPNG('alpha.png','sRGB Profile.icc',[base],true);
  const unknown=await newPNG('unknown.png','AdobeRGB1998.icc',[base]);
  const id='color-output-fixture';
  const shot={version:1,id,name:'Colour output fixture',width:w,height:h,fps:30,
   assets:[lower,upper,bad,alpha,unknown].map(a=>({id:a.id})),
   tracks:[{id:'low',type:'visual',name:'sRGB base'},{id:'top',type:'visual',name:'P3 overlay'}],
   clips:[{id:'base',trackId:'low',kind:'image',assetId:lower.id,start:0,duration:1},
          {id:'overlay',trackId:'top',kind:'image',assetId:upper.id,start:0,duration:1,x:.75}]};
  const save=await post('api/save',shot);assert.ok(save.ok,await save.clone().text());
  const file=path.join(c.store,'projects',id+'.cutstudio.json'),saved=fs.readFileSync(file);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='Colour output fixture');
  async function files(n){
   for(let i=0;i<120;i++){
    const list=fs.readdirSync(dir).filter(f=>f.endsWith('.png'));
    if(list.length===n)return list;
    await wait();
   }
   throw Error('Download not received');
  }
  await p.click('#export-frame-png');const plain=(await files(1))[0],old=fs.readFileSync(path.join(dir,plain));
  await p.click('#open-still-formats');await p.select('#still-format-select','srgb');
  const done=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/srgb-frame'&&r.status()===200);
  await p.click('#save-still-format');const reply=await done;
  const protectedName=(await files(2)).find(i=>i!==plain),output=path.join(dir,protectedName);
  assert.match(protectedName,/-srgb\.png$/);assert.deepEqual(fs.readFileSync(output),await reply.buffer());
  const profile=path.join(c.store,'output.icc');
  execFileSync('/usr/bin/sips',['-x',profile,output]);assert.deepEqual(fs.readFileSync(profile),fs.readFileSync(path.join(mac,'sRGB Profile.icc')));
  const rgb=execFileSync(ff,['-v','error','-i',output,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-'],{maxBuffer:w*h*4});
  assert.equal(rgb.length,w*h*3);
  const pixel=(x,y)=>[...rgb.subarray((y*w+x)*3,(y*w+x)*3+3)];
  assert.deepEqual(pixel(319,360),base);
  let worst=0;
  for(const [i,input] of colors.entries()){
   const got=pixel(320+i*160,360),want=expected(input);
   for(const [j,byte] of got.entries())worst=Math.max(worst,Math.abs(byte-want[j]));
   if(i<4)assert.notDeepEqual(got,input);
  }
  assert.ok(worst<=2,'P3 measured error '+worst);
  const actual=await p.evaluate(async encoded=>{
    const img=new Image();img.src='data:image/png;base64,'+encoded;await img.decode();
    const c=document.createElement('canvas');c.width=img.width;c.height=img.height;
    const ctx=c.getContext('2d',{colorSpace:'srgb'});ctx.drawImage(img,0,0);
    return [319,320,480,640,800,960].map(x=>[...ctx.getImageData(x,360,1,1).data].slice(0,3));
  },fs.readFileSync(output).toString('base64'));
  assert.deepEqual(actual,[319,320,480,640,800,960].map(x=>pixel(x,360)));
  assert.deepEqual(pixel(0,0),base);
  assert.deepEqual(pixel(319,719),base);
  const failures=[
   {assetId:bad.id},{assetId:alpha.id},{assetId:unknown.id},{x:.751},{opacity:.9},
   {effects:[{type:'gaussianBlur',amount:10,enabled:true}]}
  ];
  for(const patch of failures){
    const unsupported=structuredClone(shot);Object.assign(unsupported.clips[1],patch);
    const r=await post('api/srgb-frame',{project:unsupported,frame:0});assert.equal(r.status,400,await r.clone().text());
    assert.match((await r.json()).error,/sRGB 프루프/);
  }
  await p.evaluate(()=>{
    const create=URL.createObjectURL.bind(URL);
    URL.createObjectURL=blob=>{if(blob.type==='image/png')window.__ordinaryColorSample=blob;return create(blob);};
  });
  await p.click('#export-frame-png');
  await p.waitForFunction(()=>window.__ordinaryColorSample instanceof Blob);
  const ordinaryAgain=await p.evaluate(async()=>{
    const b=new Uint8Array(await window.__ordinaryColorSample.arrayBuffer());
    return btoa(String.fromCharCode(...b));
  });
  assert.deepEqual(Buffer.from(ordinaryAgain,'base64'),old);
  assert.deepEqual(fs.readFileSync(file),saved);assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')),[]);
  for(const a of [lower,upper,bad,alpha,unknown])assert.deepEqual(fs.readFileSync(path.join(c.store,'media',a.id+'.png')),a.fixture);
  const alphas=[0,64,128,192,255];
  const p3alpha=await newPNG('p3-alpha.png','Display P3.icc',colors.map((c,i)=>[...c,alphas[i]]),true);
  const srgbAlpha=await newPNG('srgb-alpha.png','sRGB Profile.icc',colors.map((c,i)=>[...c,alphas[i]]),true);
  const untaggedAlpha=await newPNG('untagged-alpha.png','',colors.map((c,i)=>[...c,alphas[i]]),true);
  const shotAlpha={...shot,id:'alpha-color-proof',name:'Alpha color fixture',
    assets:[p3alpha,srgbAlpha,untaggedAlpha,lower].map(a=>({id:a.id})),
    clips:[{id:'alphaPNG',trackId:'top',kind:'image',assetId:p3alpha.id,start:0,duration:1,x:.625,y:.6}]};
  const saveAlpha=await post('api/save',shotAlpha);assert.ok(saveAlpha.ok,await saveAlpha.clone().text());
  const alphaFile=path.join(c.store,'projects',shotAlpha.id+'.cutstudio.json'),alphaSaved=fs.readFileSync(alphaFile);
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),shotAlpha.id);await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='Alpha color fixture');
  await p.click('#open-still-formats');await p.select('#still-format-select','srgbAlpha');
  const alphaDone=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/srgb-frame'&&r.status()===200);
  await p.click('#save-still-format');await alphaDone;
  let alphaName; for(let i=0;i<120&&!alphaName;i++){
    alphaName=fs.readdirSync(dir).find(n=>n.endsWith('-srgb-alpha.png'));if(!alphaName)await wait();
  }
  assert.ok(alphaName);const alphaOutput=path.join(dir,alphaName);
  execFileSync('/usr/bin/sips',['-x',profile,alphaOutput]);assert.deepEqual(fs.readFileSync(profile),fs.readFileSync(path.join(mac,'sRGB Profile.icc')));
  const rgbaOf=f=>execFileSync(ff,['-v','error','-i',f,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:w*h*5});
  const rgba=rgbaOf(alphaOutput);
  assert.equal(rgba.length,w*h*4);
  const alphaPixel=(x,y)=>[...rgba.subarray((y*w+x)*4,(y*w+x)*4+4)];
  assert.deepEqual(alphaPixel(159,400),[0,0,0,0]);assert.deepEqual(alphaPixel(600,71),[0,0,0,0]);
  let alphaWorst=0;
  for(let i=0;i<colors.length;i++){
    const actual=alphaPixel(160+i*160+80,400),expectedColor=expected(colors[i]);
    assert.equal(actual[3],alphas[i]);
    for(let j=0;j<3;j++)alphaWorst=Math.max(alphaWorst,Math.abs(expectedColor[j]-actual[j]));
  }
  assert.ok(alphaWorst<=2,JSON.stringify({alphaWorst,alpha:alphaPixel(240,400)}));
  const originalAlpha=rgbaOf(path.join(c.store,'media',p3alpha.id+'.png'));
  let alphaMismatch=0;
  for(let y=0;y<h;y++)for(let x=0;x<w;x++){
    const known=x>=160&&y>=72?originalAlpha[((y-72)*w+x-160)*4+3]:0;
    if(rgba[(y*w+x)*4+3]!==known)alphaMismatch++;
  }
  assert.equal(alphaMismatch,0);
  // Chromium's canvas premultiplies pixels: alpha stays exact, while fully
  // transparent hidden RGB is only asserted against the raw file above.
  const chrome=await p.evaluate(async encoded=>{
    const image=new Image();image.src='data:image/png;base64,'+encoded;await image.decode();
    const canvas=document.createElement('canvas');canvas.width=image.width;canvas.height=image.height;
    const ctx=canvas.getContext('2d',{colorSpace:'srgb'});ctx.drawImage(image,0,0);
    return [240,400,560,720,880].map(x=>[...ctx.getImageData(x,400,1,1).data]);
  },fs.readFileSync(alphaOutput).toString('base64'));
  for(const [i,pixel] of chrome.entries()){
    assert.equal(pixel[3],alphas[i]);
    if(i)for(let j=0;j<3;j++)assert.ok(Math.abs(pixel[j]-alphaPixel(240+i*160,400)[j])<=3);
  }
  const known=structuredClone(shotAlpha);
  Object.assign(known.clips[0],{assetId:srgbAlpha.id,x:.5,y:.5});
  const knownResult=await post('api/srgb-frame',{project:known,frame:0,transparent:true});
  assert.equal(knownResult.status,200,await knownResult.clone().text());
  const knownPNG=path.join(c.store,'known-alpha.png');
  fs.writeFileSync(knownPNG,Buffer.from(await knownResult.arrayBuffer()));
  assert.deepEqual(rgbaOf(knownPNG),rgbaOf(path.join(c.store,'media',srgbAlpha.id+'.png')));
  const invalids=[
    {...shotAlpha,clips:[...shotAlpha.clips,{...shotAlpha.clips[0],id:'nextAlpha'}]},
    ...[{x:.626},{opacity:.5},{assetId:untaggedAlpha.id},{assetId:lower.id}].map(change=>({...shotAlpha,clips:[{...shotAlpha.clips[0],...change}]})),
  ];
  for(const project of invalids){
    const r=await post('api/srgb-frame',{project,frame:0,transparent:true});
    assert.equal(r.status,400);assert.match((await r.json()).error,/투명 sRGB 프루프/);
  }
  assert.deepEqual(fs.readFileSync(alphaFile),alphaSaved);
  for(const a of [p3alpha,srgbAlpha,untaggedAlpha])assert.deepEqual(fs.readFileSync(path.join(c.store,'media',a.id+'.png')),a.fixture);
  assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')),[]);
  const two={...shotAlpha,id:'alpha-two-proof',name:'Two alpha sources',clips:[
    {id:'bottomRGBA',trackId:'low',kind:'image',assetId:srgbAlpha.id,start:0,duration:1,x:.375,y:.4},
    {...shotAlpha.clips[0]},
  ]};
  const twoR=await post('api/save',two);assert.ok(twoR.ok,await twoR.clone().text());
  // Retain the first downloaded reference and select the two-layer timeline
  // after a real reload so tests never rely on unsaved project objects.
  fs.renameSync(alphaOutput,path.join(dir,'saved-one-layer.png'));
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),two.id);await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='Two alpha sources'&&document.querySelectorAll('.tl-clip').length===2);
  await p.click('#open-still-formats');await p.select('#still-format-select','srgbAlpha');
  const merged=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/srgb-frame'&&r.status()===200);
  await p.click('#save-still-format');await merged;
  let mergedName;for(let i=0;i<120&&!mergedName;i++){
    mergedName=fs.readdirSync(dir).find(n=>n.endsWith('-srgb-alpha.png'));if(!mergedName)await wait();
  }
  assert.ok(mergedName);
  const mergedFile=path.join(dir,mergedName);
  execFileSync('/usr/bin/sips',['-x',profile,mergedFile]);assert.deepEqual(fs.readFileSync(profile),fs.readFileSync(path.join(mac,'sRGB Profile.icc')));
  const mergedRGBA=rgbaOf(mergedFile);
  const floorIndex=x=>Math.min(4,Math.floor(x/160));
  const roundValue=x=>Math.floor(x+.5+1e-9);
  const expectedAlpha=(below,above)=>roundValue(255*(above/255+below/255*(1-above/255)));
  const equations=(below,above)=>{
    const hi=above[3]/255,lo=below[3]/255,shared=hi+lo*(1-hi);
    if(!shared)return [0,0,0,0];
    return [...above.slice(0,3).map((v,j)=>roundValue((v*hi+below[j]*lo*(1-hi))/shared)),roundValue(255*shared)];
  };
  function lowerAt(x,y){return x<1120&&y<648 ? floorIndex(x+160):-1;}
  function upperAt(x,y){return x>=160&&y>=72 ? floorIndex(x-160):-1;}
  let alphaDiff=0;
  for(let y=0;y<h;y++)for(let x=0;x<w;x++){
    const low=lowerAt(x,y),high=upperAt(x,y);
    const target=expectedAlpha(low<0?0:alphas[low],high<0?0:alphas[high]);
    if(mergedRGBA[(y*w+x)*4+3]!==target)alphaDiff++;
  }
  assert.equal(alphaDiff,0);
  const samples=[[240,300],[400,300],[560,300],[720,300],[880,300],[80,300],[1250,300],[40,680],[520,700]];
  let twoRGBError=0;
  for(const [x,y] of samples){
    const low=lowerAt(x,y),high=upperAt(x,y),
      below=low<0?null:[...colors[low],alphas[low]],above=high<0?null:[...expected(colors[high]),alphas[high]];
    const want=below&&above?equations(below,above):above??below??[0,0,0,0];
    const actual=[...mergedRGBA.subarray((y*w+x)*4,(y*w+x)*4+4)];
    for(let j=0;j<3;j++)twoRGBError=Math.max(twoRGBError,Math.abs(actual[j]-want[j]));
    assert.equal(actual[3],want[3]);
  }
  assert.ok(twoRGBError<=2,twoRGBError);
  // Independent sRGB Canvas 2D source-over of the managed originals. Compare
  // appearance with a common opaque matte to avoid re-unpremultiplication
  // exaggerating unavoidable Canvas byte rounding at low alpha.
  const chromeCompare=await p.evaluate(async({out,low,high,samples})=>{
    const load=async url=>{const im=new Image();im.src=url;await im.decode();return im;};
    const [one,two,combined]=await Promise.all([low,high,out].map(load));
    const draw=(kind)=>{
      const cv=document.createElement('canvas');cv.width=1280;cv.height=720;
      const ctx=cv.getContext('2d',{colorSpace:'srgb'});ctx.fillStyle='rgb(18,43,91)';ctx.fillRect(0,0,1280,720);
      if(kind==='source'){ctx.drawImage(one,-160,-72);ctx.drawImage(two,0,0);}
      else ctx.drawImage(combined,0,0);
      return samples.map(([x,y])=>[...ctx.getImageData(x,y,1,1).data]);
    };
    return [draw('source'),draw('proof')];
  },{out:'data:image/png;base64,'+fs.readFileSync(mergedFile).toString('base64'),
     low:srgbAlpha.url,high:'data:image/png;base64,'+fs.readFileSync(path.join(dir,'saved-one-layer.png')).toString('base64'),samples});
  const chromeDelta=Math.max(...chromeCompare[0].flatMap((v,i)=>v.map((c,j)=>Math.abs(c-chromeCompare[1][i][j]))));
  assert.ok(chromeDelta<=3,JSON.stringify({chromeDelta,chromeCompare}));
  await p.waitForFunction(()=>{
    const cv=document.querySelector('#viewer-canvas'),ctx=cv.getContext('2d');
    return ctx.getImageData(Math.round(cv.width*400/1280),Math.round(cv.height*300/720),1,1).data[1]>15;
  });
  const actualViewer=await p.$eval('#viewer-canvas',(cv,samples)=>{
    const ctx=cv.getContext('2d');
    return samples.map(([x,y])=>[...ctx.getImageData(Math.round(x*cv.width/1280),Math.round(y*cv.height/720),1,1).data]);
  },samples);
  const predictedViewer=samples.map(([x,y])=>{
    const pixel=[...mergedRGBA.subarray((y*w+x)*4,(y*w+x)*4+4)];
    return [...pixel.slice(0,3).map(v=>Math.round(v*pixel[3]/255)),255];
  });
  const viewerDelta=Math.max(...actualViewer.flatMap((v,i)=>v.map((n,j)=>Math.abs(n-predictedViewer[i][j]))));
  assert.ok(viewerDelta<=4,JSON.stringify({viewerDelta,actualViewer,predictedViewer}));

  const tooMany={...two,tracks:[...two.tracks,{id:'third',type:'visual'}],clips:[...two.clips,{...two.clips[1],id:'thirdPNG',trackId:'third'}]};
  const blend={...two,clips:[two.clips[0],{...two.clips[1],blendMode:'multiply'}]};
  for(const project of [tooMany,blend]){
    const r=await post('api/srgb-frame',{project,frame:0,transparent:true});
    assert.equal(r.status,400,await r.clone().text());
  }
  console.log('Two-layer sRGB compositing: exact 921600 alpha values, independent RGB Δ',twoRGBError,'Chrome matte Δ',chromeDelta,'app preview Δ',viewerDelta);
  console.log('Transparent P3→sRGB Mac Chrome proof: exact 921600 alpha pixels, preserved hidden RGB, independent patch Δ',alphaWorst);
  assert.deepEqual(c.errors,[]);
  console.log('sRGB still Mac Chrome: exact Apple ICC, unchanged base and standard frame PNG, independent P3 matrix max error',worst);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
