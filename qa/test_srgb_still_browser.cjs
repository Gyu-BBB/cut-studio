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
    'scan=b"\\0"+b"".join(bytes(lines[min(len(lines)-1,i//160)]+([255] if channels==4 else [])) for i in range(1280))',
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
  assert.deepEqual(c.errors,[]);
  console.log('sRGB still Mac Chrome: exact Apple ICC, unchanged base and standard frame PNG, independent P3 matrix max error',worst);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
