const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const pause=()=>new Promise(r=>setTimeout(r,100));
(async()=>{
 const c=await launch(),p=c.page,headers={'X-Cut-Studio':'local','Content-Type':'application/json'};
 const full=[40,160,96,255], hole=[0,0,0,0];
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const encoded=await p.evaluate(()=>{
    const img=document.createElement('canvas');img.width=320;img.height=180;const g=img.getContext('2d');
    g.fillStyle='#28a060';g.fillRect(0,0,320,180);g.clearRect(54,62,52,54);
    g.clearRect(158,71,5,14);g.fillStyle='rgba(40,160,96,.5)';g.fillRect(158,71,5,14);
    return img.toDataURL().split(',')[1];
  });
  const original=Buffer.from(encoded,'base64');
  const media=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream',
    'X-Filename':'Original synthetic tile.png'},body:original});
  assert.ok(media.ok);const asset=(await media.json()).asset;
  const project={version:1,id:'retouch-child',name:'Retouch child fixture',width:1280,height:720,fps:30,assets:[asset],
    tracks:[{id:'source-track',name:'Source track',type:'visual'}],
    clips:[{id:'child-parent',assetId:asset.id,trackId:'source-track',kind:'image',start:0,duration:1,x:.58,y:.43,scale:.8}]};
  const saveResult=await fetch(c.info+'api/save',{method:'POST',headers,body:JSON.stringify(project)});assert.ok(saveResult.ok,await saveResult.clone().text());
  await p.click('#project-open');await p.waitForSelector('#project-list button');
  await p.$$eval('#project-list button',rows=>rows.find(x=>x.textContent.includes('Retouch child fixture')).click());
  const sel='.tl-clip[data-clip-id=child-parent]';await p.waitForSelector(sel);await p.click(sel);await p.click('#stamp-edit');
  await p.waitForFunction(()=>document.querySelector('#stamp-canvas').getContext('2d').getImageData(0,0,1,1).data[1]===160);
  const box=await (await p.$('#stamp-canvas')).boundingBox();
  for(const [x,y] of [[80,90],[240,90]])await p.mouse.click(box.x+x*box.width/320,box.y+y*box.height/180);
  await p.click('#stamp-save');await p.waitForFunction(()=>!document.querySelector('#stamp-dialog').open);
  await p.click('#stamp-layer-promote');
  const layer='[data-retouch-clip="child-parent"]',visible=layer+' .retouch-layer-visible',name=layer+' input.layer-name';
  const tree=async()=>{
    await p.click('#open-layers');
    const ds='.layer-group[data-layer-group=source-track] details';
    await p.waitForSelector(ds);if(!(await p.$eval(ds,e=>e.open)))await p.click(ds+' summary');
    await p.waitForSelector(layer);
  };
  const save=async()=>{
    const response=p.waitForResponse(r=>r.url().endsWith('/api/save')&&r.request().method()==='POST');
    await p.click('#project-save');assert.ok((await response).ok());await p.waitForFunction(()=>!document.querySelector('#project-save').disabled);
    return JSON.parse(fs.readFileSync(path.join(c.store,'projects','retouch-child.cutstudio.json')));
  };
  const pngDir=path.join(c.store,'retouch-layer-output');fs.mkdirSync(pngDir);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:pngDir});
  async function frame(){
    await p.click('#export-frame-png');let f;
    for(let i=0;i<100&&!f;i++){f=fs.readdirSync(pngDir).find(x=>x.endsWith('.png'));if(!f)await pause();}
    assert.ok(f);
    const file=path.join(pngDir,f),rgba=execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-i',file,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});fs.unlinkSync(file);
    return (x,y)=>[...rgba.subarray((y*1280+x)*4,(y*1280+x)*4+4)];
  }
  await tree();
  const layerId=await p.$eval(layer,e=>e.dataset.retouchLayer);assert.ok(layerId);
  assert.match(await p.$eval(layer,e=>e.parentElement.parentElement.textContent),/Original synthetic tile/);
  await p.$eval(name,e=>{e.value='Dust repair 01';e.dispatchEvent(new Event('change',{bubbles:true}));});
  assert.equal(await p.$eval(name,e=>e.value),'Dust repair 01');
  assert.equal(await p.$eval(visible,e=>e.checked),true);await p.click('#layers-close');
  const on=await frame();assert.deepEqual(on(998,310),hole);assert.deepEqual(on(1048,330),full);
  assert.equal(on(742,278)[3],128);
  await tree();await p.click(visible);assert.equal(await p.$eval(visible,e=>e.checked),false);await p.click('#layers-close');
  const off=await frame();assert.deepEqual(off(998,310),full);assert.deepEqual(off(1048,330),full);
  assert.deepEqual(off(486,310),hole);assert.equal(off(742,278)[3],128);
  const saved=await save(),clip=saved.clips[0];
  assert.equal(saved.tracks[0].muted,false);assert.equal(clip.assetId,asset.id);
  assert.deepEqual([clip.start,clip.duration,clip.x,clip.y,clip.scale],[0,1,.58,.43,.8]);
  assert.deepEqual(clip.stampDocument.layer,{id:layerId,name:'Dust repair 01',visible:false});
  assert.deepEqual(fs.readFileSync(path.join(c.store,'media',asset.id+'.png')),original);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector(sel);await tree();
  assert.equal(await p.$eval(layer,e=>e.dataset.retouchLayer),layerId);assert.equal(await p.$eval(name,e=>e.value),'Dust repair 01');
  assert.equal(await p.$eval(visible,e=>e.checked),false);
  await p.click(layer+' button');await p.waitForFunction(()=>!document.querySelector('#stamp-save').disabled);
  await p.click('#stamp-save');await p.waitForFunction(()=>!document.querySelector('#stamp-dialog').open);
  const stillHidden=await save(),edited=stillHidden.clips[0];
  assert.equal(edited.stampDocument.layer.visible,false);assert.equal(edited.assetId,asset.id);
  assert.notEqual(edited.stampDocument.rasterId,clip.stampDocument.rasterId);
  await tree();await p.click(visible);await p.click('#layers-close');
  assert.deepEqual((await frame())(998,310),hole);
  const reenabled=await save();
  async function output(route,body){
    const post=await fetch(c.info+route,{method:'POST',headers,body:JSON.stringify(body)});
    assert.equal(post.status,202,await post.clone().text());const id=(await post.json()).id;
    for(let i=0;i<150;i++){
      const state=await (await fetch(c.info+'api/render/'+id)).json();
      if(state.state==='complete')return path.join(c.store,'exports',state.filename);
      assert.notEqual(state.state,'failed',state.error);await pause();
    }
    throw Error('render timeout');
  }
  const seq=await output('api/render-range',{...reenabled,exportFormat:'pngSequence',exportRange:{in:0,out:2/30}});
  const seqFrame=path.join(c.store,'retouch-sequence.png');
  execFileSync('/opt/homebrew/bin/python3',['-c','import sys,pathlib,zipfile; z=zipfile.ZipFile(sys.argv[1]); assert len(z.namelist())==2; pathlib.Path(sys.argv[2]).write_bytes(z.read(z.namelist()[0]))',seq,seqFrame]);
  const movie=await output('api/render-range',{...reenabled,exportFormat:'mp4',exportRange:{in:0,out:.1}});
  const mediaPixel=(file,x,y)=>[...execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-i',file,'-frames:v','1','-vf','format=rgba,crop=1:1:'+x+':'+y,'-pix_fmt','rgba','-f','rawvideo','-']).subarray(0,4)];
  assert.deepEqual(mediaPixel(seqFrame,998,310),hole);assert.deepEqual(mediaPixel(seqFrame,1048,330),full);
  const movieHole=mediaPixel(movie,998,310),moviePeer=mediaPixel(movie,1048,330);
  assert.ok(movieHole.slice(0,3).every(v=>v<=4),JSON.stringify(movieHole));
  assert.ok(moviePeer.every((v,i)=>Math.abs(v-full[i])<=5),JSON.stringify(moviePeer));
  const pack=await fetch(c.info+'api/package/export',{method:'POST',headers,body:JSON.stringify(reenabled)});assert.ok(pack.ok,await pack.clone().text());
  const imported=await fetch(c.info+'api/package/import',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/zip'},body:await pack.arrayBuffer()});
  assert.ok(imported.ok,await imported.clone().text());
  const d=(await imported.json()).project.clips[0].stampDocument;
  assert.deepEqual(d.layer,{id:layerId,name:'Dust repair 01',visible:true});assert.notEqual(d.originalId,asset.id);
  assert.deepEqual(fs.readFileSync(path.join(c.store,'media',d.originalId+'.png')),original);
  assert.deepEqual(c.errors,[]);console.log('GFX-08 native child retouch layer: shifted alpha hole, named visibility, source-only mode, hidden editing, native and ZIP persistence.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
