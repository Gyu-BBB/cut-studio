// CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_three_editable_psd_layers_browser.cjs
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',w=1280,h=720;
const names=['Red lower','초록 가운데','Blue upper'];
const bounds=[[160,90,900,620],[300,180,980,630],[400,270,1100,640]];
const originalAlpha=[255,128,192], originalOpacity=[1,.75,.5], edits=[.50,.25,.75];
const points=[[500,350],[250,200],[920,220],[1050,550],[30,30]];
const within=([x,y],[l,t,r,b])=>x>=l&&x<r&&y>=t&&y<b;
const rgba=(i,alpha)=>[i===0?255:0,i===1?255:0,i===2?255:0,alpha];
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
function psdRecords(file,effectControl=false){
 const d=fs.readFileSync(file);let p=26;
 assert.equal(d.toString('ascii',0,4),'8BPS');
 p+=4+d.readUInt32BE(p);p+=4+d.readUInt32BE(p);
 const expectedEnd=p+4+d.readUInt32BE(p);p+=8;assert.equal(d.readInt16BE(p),3);p+=2;
 const layers=[];
 for(let index=2;index>=0;index--){
  const [t,l,b,r]=Array.from({length:4},(_,i)=>d.readInt32BE(p+i*4));
  assert.deepEqual([l,t,r,b],bounds[index]);
  assert.equal(d.readUInt16BE(p+16),4);
  const channels=Array.from({length:4},(_,i)=>[d.readInt16BE(p+18+6*i),d.readUInt32BE(p+20+6*i)]);
  assert.deepEqual(channels.map(c=>c[0]),[0,1,2,-1]);
  const tag=p+42;assert.equal(d.toString('ascii',tag,tag+8),'8BIMnorm');assert.equal(d[tag+8],effectControl&&index===0?255:Math.round(originalOpacity[index]*255));
  p=tag+16+d.readUInt32BE(tag+12);
  layers.push({index,channels,l,t,w:r-l,h:b-t});
 }
 for(const layer of layers){
  const {index,channels,w,h}=layer,expected=rgba(index,originalAlpha[index]);
  for(const [i,[,n]] of channels.entries()){
   assert.equal(n,w*h+2);assert.equal(d.readUInt16BE(p),0);
   if(!effectControl||index!==0||i===3){
    assert.ok(d.subarray(p+2,p+n).every(v=>v===(effectControl&&index===0?128:expected[i])),`Layer ${index} channel ${i}`);
   }
   p+=n;
  }
 }
 assert.ok(p<=expectedEnd&&expectedEnd-p<=5); // Global mask length and optional padding.
}
function pixels(file){
 const data=execFileSync(ff,['-v','error','-i',file,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:w*h*4+65536});
 return points.map(([x,y])=>[...data.subarray(4*(y*w+x),4*(y*w+x)+4)]);
}
function reference(activeEdits){
 return points.map(pt=>{
  let rgb=[0,0,0];
  for(let i=0;i<3;i++)if(within(pt,bounds[i])){
   const a=originalAlpha[i]/255*(activeEdits[i]??originalOpacity[i]);
   rgb=rgb.map((v,c)=>v*(1-a)+(c===i?255*a:0));
  }
  return rgb.map(Math.round).concat(255);
 });
}
function check(actual,expected){
 assert.ok(actual.every((px,j)=>px.every((v,k)=>Math.abs(v-expected[j][k])<=2)),JSON.stringify({actual,expected}));
}
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const post=(route,d,name)=>fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',
   ...(name?{'X-Filename':name}:{})},body:name?d:JSON.stringify(d)});
  const assets=[];
  for(let i=0;i<3;i++){
   const image=Buffer.alloc(w*h*4),[l,t,r,b]=bounds[i],name='layer-'+i+'.png',file=path.join(c.store,name);
   for(let y=t;y<b;y++)image.fill(Buffer.from(rgba(i,originalAlpha[i])),4*(y*w+l),4*(y*w+r));
   execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgba','-video_size',w+'x'+h,'-i','-','-frames:v','1','-threads','1',file],{input:image});
   const uploaded=await post('api/assets',fs.readFileSync(file),name);assert.ok(uploaded.ok);assets.push((await uploaded.json()).asset);
  }
  const tracks=names.map((name,i)=>({id:'src'+i,name,type:'visual'}));
  const base={version:1,width:w,height:h,fps:30};
  const doc={...base,id:'source-3-psd',name:'Three source layers',assets,tracks,
   clips:tracks.map((t,i)=>({id:'clip'+i,trackId:t.id,assetId:assets[i].id,kind:'image',start:0,duration:4,opacity:originalOpacity[i]}))};
  assert.ok((await post('api/save',doc)).ok);
  const importDoc={...base,id:'editable-3-psd',name:'Three editable layers',assets:[],clips:[],tracks:[{id:'empty',name:'Empty',type:'visual'}]};
  assert.ok((await post('api/save',importDoc)).ok);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(target,expectedClips){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),target.id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction((name,n)=>document.querySelector('#project-name').value===name&&document.querySelectorAll('.tl-clip').length===n,{},target.name,expectedClips);
  }
  await open(doc,3);
  const cdp=await p.createCDPSession();
  async function download(){
   const dir=fs.mkdtempSync(path.join(c.store,'psd-'));
   await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
   await p.click('#psd-layered-export');
   for(let i=0;i<160;i++){
    const file=fs.readdirSync(dir).find(x=>x.endsWith('.psd'));
    if(file)return path.join(dir,file);
    await sleep(50);
   }
   throw Error('Missing PSD download');
  }
  const original=await download();psdRecords(original);check(pixels(original),reference([]));
  const sips=execFileSync('/usr/bin/sips',['-g','format','-g','pixelWidth','-g','pixelHeight',original],{encoding:'utf8'});
  assert.match(sips,/format: psd/);assert.match(sips,/pixelWidth: 1280/);assert.match(sips,/pixelHeight: 720/);
  const originalBytes=fs.readFileSync(original);
  await open(importDoc,0);
  await (await p.$('#psd-layers-input')).uploadFile(original);
  await p.waitForSelector('.psd-import-report[open]');
  await p.$eval('.psd-report-actions button:last-child',n=>n.focus());await p.keyboard.press('Enter');
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===3);
  const save=async()=>{
   const r=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');await r;
   return JSON.parse(fs.readFileSync(path.join(c.store,'projects',importDoc.id+'.cutstudio.json'),'utf8'));
  };
  let saved=await save();const layers=saved.tracks.filter(t=>names.includes(t.name));
  assert.deepEqual(layers.map(t=>t.name),names);
  const clips=layers.map(t=>saved.clips.find(q=>q.trackId===t.id));
  assert.equal(new Set(clips.map(q=>q.assetId)).size,3);
  const importedOpacity=originalOpacity.map(x=>Math.round(x*255)/255);
  assert.deepEqual(clips.map(q=>q.opacity),importedOpacity);
  for(const [i,clip] of clips.entries()){
   const actual=JSON.parse(fs.readFileSync(path.join(c.store,'media',clip.assetId+'.json')));
   for(const [j,pixel] of pixels(path.join(c.store,'media',actual.filename)).entries()){
    assert.deepEqual(pixel,within(points[j],bounds[i])?rgba(i,originalAlpha[i]):[0,0,0,0]);
   }
  }
  check(pixels(await download()),reference([]));
  for(const [i,clip] of clips.entries()){
   await p.$eval('.tl-clip[data-clip-id="'+clip.id+'"]',n=>n.focus());await p.keyboard.press('Enter');
   const sel='#inspector [data-clip-field=opacity]';
   await p.waitForSelector(sel);
   await p.$eval(sel,(n,x)=>{n.value=String(x);n.dispatchEvent(new Event('input',{bubbles:true}));n.dispatchEvent(new Event('change',{bubbles:true}));},edits[i]*100);
   saved=await save();
   assert.deepEqual(clips.map(q=>saved.clips.find(r=>r.id===q.id).opacity),edits.map((x,j)=>j<=i?x:importedOpacity[j]));
   const actual=pixels(await download());check(actual,reference(edits.slice(0,i+1)));
  }
  await open(importDoc,3);check(pixels(await download()),reference(edits));
  assert.deepEqual(fs.readFileSync(original),originalBytes);
  const effectDoc={...doc,id:'three-psd-effect-control',name:'Effect fallback control',
   clips:doc.clips.map((clip,i)=>i?clip:{...clip,opacity:.5,brightness:.15})};
  assert.ok((await post('api/save',effectDoc)).ok);await open(effectDoc,3);
  psdRecords(await download(),true);
  assert.deepEqual(c.errors,[]);
  console.log('XCH-09 native editable round-trip: 3 visible distinct layer records, independent RGBA and stack, opacity edits individually exercised and preserved on reopen. macOS and FFmpeg verified PSD composite.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
