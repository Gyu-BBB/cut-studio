const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch(),p=c.page,headers={'X-Cut-Studio':'local','Content-Type':'application/json'};
 try {
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const png=await p.evaluate(()=>{
    const a=document.createElement('canvas');a.width=320;a.height=180;const g=a.getContext('2d');
    g.fillStyle='#e22040';g.fillRect(80,65,40,40);g.fillRect(15,70,20,30);g.fillStyle='rgba(24,224,44,.5)';g.fillRect(175,65,20,40);
    return a.toDataURL().split(',')[1];
  });
  const original=Buffer.from(png,'base64');
  const uploaded=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':'shadow-source.png'},body:original});
  assert.equal(uploaded.status,201);const asset=(await uploaded.json()).asset;
  const project={version:1,id:'gloss-fixture',name:'Gloss fixture',width:1280,height:720,fps:30,
    tracks:[{id:'v1',name:'Image',type:'visual'}],assets:[asset],clips:[{id:'still',trackId:'v1',assetId:asset.id,kind:'image',start:0,duration:.5}]};
  const first=await fetch(c.info+'api/save',{method:'POST',headers,body:JSON.stringify(project)});assert.ok(first.ok,await first.clone().text());
  await p.click('#project-open');await p.waitForSelector('#project-list button');
  await p.$$eval('#project-list button',rows=>rows.find(x=>x.textContent.includes('Gloss fixture')).click());
  const clip='.tl-clip[data-clip-id="still"]';await p.waitForSelector(clip);await p.click(clip);
  const set=(key,value)=>p.$eval('#layer-shadow-'+key,(e,v)=>{e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}));},value);
  await set('color','#4060c0');await set('opacity','50');await set('x','48');await set('y','24');
  await p.click('#layer-shadow-enabled');
  const outline=(key,value)=>p.$eval('#layer-outline-'+key,(e,v)=>{e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}));},value);
  await outline('color','#00ff66');await outline('opacity','75');await outline('width','12');await p.click('#layer-outline-enabled');
  const gloss=(key,value)=>p.$eval('#layer-gloss-'+key,(e,v)=>{e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}));},value);
  await gloss('opacity','50');await gloss('position','46');await gloss('width','56');await gloss('angle','-20');
  await p.click('#layer-gloss-enabled');
  const center=async active=>p.waitForFunction(on=>{
    const a=document.querySelector('#viewer-canvas').getContext('2d').getImageData(360,300,1,1).data;
    return on?a[1]>70:a[1]===32;
  },{timeout:5000},active);
  await center(true);
  const save=async()=>{
    const request=p.waitForResponse(r=>r.url().endsWith('/api/save')&&r.request().method()==='POST');
    await p.click('#project-save');assert.ok((await request).ok());
    await p.waitForFunction(()=>!document.querySelector('#project-save').disabled);
    return JSON.parse(fs.readFileSync(path.join(c.store,'projects','gloss-fixture.cutstudio.json')));
  };
  const on=await save(),d=on.clips[0].layerOutline, shadow=on.clips[0].layerShadow, sheen=on.clips[0].layerGloss;
  assert.deepEqual(sheen,{version:1,enabled:true,opacity:50,position:46,width:56,angle:-20});
  assert.deepEqual(d,{version:1,enabled:true,color:'#00ff66',opacity:75,width:12});
  assert.deepEqual(shadow,{version:1,enabled:true,color:'#4060c0',opacity:50,x:48,y:24});
  assert.deepEqual(fs.readFileSync(path.join(c.store,'media',asset.id+'.png')),original);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector(clip);await p.click(clip);await center(true);
  assert.equal(await p.$eval('#layer-outline-width',e=>e.value),'12');
  const output=path.join(c.store,'gloss-download');fs.mkdirSync(output);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:output});
  const exportFrame=async()=>{
    await p.click('#export-frame-png');let name;
    for(let i=0;i<100&&!name;i++){name=fs.readdirSync(output).find(n=>n.endsWith('.png'));if(!name)await new Promise(r=>setTimeout(r,100));}
    assert.ok(name);
    const f=path.join(output,name);
    const b=execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-i',f,'-pix_fmt','rgba','-frames:v','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
    fs.unlinkSync(f);return (x,y)=>[...b.subarray((y*1280+x)*4,(y*1280+x)*4+4)];
  };
  const marked=await exportFrame(), solid=marked(485,267), transparent=marked(786,267), overlap=marked(485,330);
  function near(actual,expected){assert.ok(actual.every((v,i)=>Math.abs(v-expected[i])<=2),JSON.stringify(actual));}
  near(solid,[0,255,102,191]);near(transparent,[0,255,102,96]);near(overlap,[9,232,115,223]);
  near(marked(510,330),[64,96,192,128]);
    const surface=marked(360,300),translucent=marked(740,300);
  assert.ok(surface[1]>70&&surface[3]===255,JSON.stringify(surface));
  assert.ok(translucent[0]>45&&translucent[3]===128,JSON.stringify(translucent));
  assert.deepEqual(marked(85,385),[226,32,64,255]);
  assert.deepEqual(marked(120,150),[0,0,0,0]);
  const glossOnly={...on,clips:[{...on.clips[0],layerShadow:{...shadow,enabled:false},layerOutline:{...d,enabled:false}}]};
  const unsupported=await fetch(c.info+'api/render',{method:'POST',headers,body:JSON.stringify({...glossOnly,clips:[{...glossOnly.clips[0],cropLeft:.1}]})});assert.equal(unsupported.status,400);
  assert.match((await unsupported.json()).error,/일반 정지 PNG/);
  await p.click('#layer-gloss-enabled');await center(false);
  const off=await save();
  assert.deepEqual(off.clips[0].layerGloss,{...sheen,enabled:false});assert.deepEqual(off.clips[0].layerShadow,shadow);assert.deepEqual(off.clips[0].layerOutline,d);
  const clear=await exportFrame();
  assert.deepEqual(clear(485,267),solid);assert.deepEqual(clear(485,330),overlap);
  assert.deepEqual(clear(360,300),[226,32,64,255]);assert.equal(clear(740,300)[3],128);
  const pack=await fetch(c.info+'api/package/export',{method:'POST',headers,body:JSON.stringify(on)});
  assert.ok(pack.ok,await pack.clone().text());
  const copy=await fetch(c.info+'api/package/import',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/zip'},body:await pack.arrayBuffer()});
  assert.ok(copy.ok,await copy.clone().text());
  const restored=(await copy.json()).project.clips[0];assert.deepEqual(restored.layerGloss,sheen);assert.deepEqual(restored.layerOutline,d);assert.deepEqual(restored.layerShadow,shadow);assert.notEqual(restored.assetId,asset.id);
  assert.deepEqual(c.errors,[]);console.log('GFX-17 Mac Chrome gloss: independent shadow and outline, native save/reopen, actual alpha/PNG, package and video guard.',{surface,translucent,overlap});
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
