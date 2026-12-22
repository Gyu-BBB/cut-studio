'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON;
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',W=1280,H=720;
const run=(argv,input)=>cp.execFileSync(ff,['-v','error',...argv],{input,maxBuffer:W*H*5,timeout:15000});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 assert.ok(python);
 const c=await launch(),p=c.page;
 try{
  const sourceId='polygon-mask-add-source',manualId='polygon-mask-add-native';
  const picture=path.join(c.store,'generated-matte.png'),raw=Buffer.alloc(W*H*4);
  for(let y=0;y<H;y++)for(let x=0;x<W;x++){
    const v=(Math.floor(x/8)+Math.floor(y/8))%2?218:32,i=(y*W+x)*4;
    raw[i]=raw[i+1]=raw[i+2]=v;raw[i+3]=255;
  }
  run(['-f','rawvideo','-pixel_format','rgba','-video_size',W+'x'+H,'-i','-',
    '-frames:v','1','-threads','1','-c:v','png',picture],raw);
  const sourceBytes=fs.readFileSync(picture);
  const upload=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':path.basename(picture)},body:sourceBytes});
  assert.equal(upload.status,201,await upload.clone().text());const {asset}=await upload.json();
  const doc={id:sourceId,name:'Synthetic native static polygon mask addition',version:1,width:W,height:H,fps:30,
    tracks:[{id:'v1',name:'Video',type:'visual'}],assets:[asset],clips:[{id:'target',kind:'image',assetId:asset.id,
     trackId:'v1',start:0,duration:3/30,sourceIn:0,brightness:0,contrast:1,saturation:1,
     effects:[]}]};
  const file=id=>path.join(c.store,'projects',id+'.cutstudio.json');
  const read=id=>JSON.parse(fs.readFileSync(file(id)));
  const registered=path.join(c.store,'media',asset.id+'.png');
  assert.deepEqual(fs.readFileSync(registered),sourceBytes);
  const write=async project=>{
   const r=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(project)});
   assert.ok(r.ok,await r.clone().text());
  };
  await write(doc);
  fs.chmodSync(path.join(c.store,'projects'),0o700); // harness-owned only
  const untouched=fs.readFileSync(file(sourceId)),before=read(sourceId);
  const reply=JSON.parse(cp.execFileSync(python,['-B','-m','qa.test_mcp_polygon_mask_add','--browser-copy',c.store],
    {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:23000}));
  const points=[[20,20],[78,20],[78,75],[50,48],[20,75]];
  assert.equal(reply.operation,'add_static_polygon_mask');assert.deepEqual(reply.pointsPercent,points);
  const mcpExpected=structuredClone(before);mcpExpected.id=reply.projectId;
  Object.assign(mcpExpected.clips[0],{maskShape:'polygon',maskPath:points.map(([x,y])=>[x/100,y/100])});
  assert.deepEqual(read(reply.projectId),mcpExpected);
  assert.deepEqual(fs.readFileSync(file(sourceId)),untouched);

  await p.goto(c.info,{waitUntil:'networkidle0'});
  const field='[data-clip-field=maskShape]';
  async function open(id){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=target]');
   await p.focus('.tl-clip[data-clip-id=target]');await p.keyboard.press('Enter');
   await p.waitForSelector(field,{visible:true});
   await p.waitForFunction(()=>!document.querySelector('#export-frame-png').disabled);
  }
  const session=await p.browser().target().createCDPSession();
  async function png(){
   const dir=fs.mkdtempSync(path.join(c.store,'sharpen-png-'));
   await session.send('Browser.setDownloadBehavior',{behavior:'allowAndName',downloadPath:dir,eventsEnabled:true});
   let name,state;
   const start=e=>{if(e.suggestedFilename.endsWith('.png'))name=e.guid;};
   const progress=e=>{if(e.guid===name)state=e.state;};
   session.on('Browser.downloadWillBegin',start);session.on('Browser.downloadProgress',progress);
   try{
    await p.focus('#export-frame-png');await p.keyboard.press('Enter');
    for(let i=0;i<140&&state!=='completed';i++)await new Promise(r=>setTimeout(r,45));
    assert.equal(state,'completed');
    return run(['-i',path.join(dir,name),'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-']);
   }finally{session.off('Browser.downloadWillBegin',start);session.off('Browser.downloadProgress',progress);}
  }
  async function mov(){
   await p.click('#export-format-open');await p.click('#export-format-form input[value=prores4444Alpha]');
   await p.click('#export-format-form button[type=submit]');
   const old=await p.$eval('#export-link',n=>n.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old;},{timeout:21000},old);
   const f=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
   return run(['-i',f,'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-']);
  }
  await open(sourceId);const orig=await png(),origMOV=await mov();
  await open(reply.projectId);
  assert.equal(await p.$eval(field,e=>e.value),'polygon');
  const copied=await png(),copiedMOV=await mov();
  await write({...before,id:manualId});await open(manualId);
  await p.select(field,'polygon');
  await p.waitForSelector('#poly-dialog[open]');
  // Give the native point editor an integral CSS box for exact integer percentages in this fixture.
  await p.$eval('#poly-canvas',canvas=>Object.assign(canvas.style,
     {position:'fixed',left:'20px',top:'100px',width:'600px',height:'300px',maxWidth:'none'}));
  const rect=await p.$eval('#poly-canvas',e=>{const r=e.getBoundingClientRect();return [r.left,r.top,r.width,r.height];});
  assert.deepEqual(rect.slice(2),[600,300]);assert.ok(rect.slice(0,2).every(Number.isInteger));
  for(const [x,y] of points)await p.mouse.click(rect[0]+6*x,rect[1]+3*y);
  await p.click('#poly-apply');
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
  await p.click('#project-save');await save;
  assert.deepEqual(read(manualId),{...mcpExpected,id:manualId});
  await open(manualId);
  assert.deepEqual(await png(),copied);
  assert.deepEqual(await mov(),copiedMOV);
  const pixel=(rgba,x,y)=>[...rgba.subarray((y*W+x)*4,(y*W+x)*4+4)];
  // Independent even-odd point oracle evaluated away from antialiased edges.
  function inside(x,y){
    let on=false;
    for(let i=0,j=points.length-1;i<points.length;j=i++){
      const [ax,ay]=points[i],[bx,by]=points[j];
      if((ay>y)!==(by>y)&&x<(bx-ax)*(y-ay)/(by-ay)+ax)on=!on;
    }
    return on;
  }
  const probes=[[.31,.43],[.65,.42],[.5,.35],[.12,.36],[.5,.66],[.89,.4],[.50,.88]];
  for(const [base,masked] of [[orig,copied],[origMOV,copiedMOV]]){
    for(const [x,y] of probes){
      const ix=Math.round(x*W),iy=Math.round(y*H);
      assert.equal(pixel(base,ix,iy)[3],255);
      assert.equal(pixel(masked,ix,iy)[3],inside(x*100,y*100)?255:0);
      if(inside(x*100,y*100))assert.deepEqual(pixel(masked,ix,iy),pixel(base,ix,iy));
    }
  }
  const coverage=[copied,copiedMOV].map(frame=>{
    let opaque=0;
    for(let i=3;i<frame.length;i+=4)if(frame[i]>=128)opaque++;
    return opaque;
  });
  const area=Math.abs(points.reduce((sum,[x,y],i)=>{
    const [u,v]=points[(i+1)%points.length];return sum+x*v-y*u;
  },0))*W*H/20000;
  for(const actual of coverage)assert.ok(Math.abs(actual-area)<W,{actual,area});
  console.log('Static polygon measured opaque coverage and analytic area:',coverage,area);
  assert.deepEqual(fs.readFileSync(file(sourceId)),untouched);
  assert.deepEqual(fs.readFileSync(registered),sourceBytes);
  assert.deepEqual(c.errors,[]);
  console.log('MSK-03 native edit versus approved MCP static polygon mask addition: byte-exact decoded RGBA of both still PNG and ProRes 4444, other settings and effects preserved, source unchanged.');
 }finally{await c.cleanup();}
})().then(()=>process.exit(0)).catch(e=>{console.error(e);process.exit(1);});
