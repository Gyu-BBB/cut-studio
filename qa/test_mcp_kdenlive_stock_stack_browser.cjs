'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const ff='/opt/homebrew/bin/ffmpeg',py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3',W=1280,H=720;
const run=(args,input)=>execFileSync(ff,['-nostdin','-v','error','-threads','1',...args],{input,maxBuffer:W*H*5,timeout:20000});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const fixture=path.join(__dirname,'fixtures','kdenlive-effect-stack-fixed.xml'),xml=fs.readFileSync(fixture);
  const invalid=Buffer.from(xml.toString().replace('avfilter.vflip','avfilter.unsupported'));
  const colors=[[141,57,74,255],[52,140,100,255],[58,73,154,255],[157,106,62,255]];
  const src=path.join(c.store,'private-patches.png'),raw=Buffer.alloc(W*H*4);
  for(let y=0;y<H;y++)for(let x=0;x<W;x++)raw.set(colors[Number(x>=W/2)+2*Number(y>=H/2)],(y*W+x)*4);
  run(['-f','rawvideo','-pixel_format','rgba','-video_size',W+'x'+H,'-i','-','-frames:v','1','-threads','1','-c:v','png',src],raw);
  const post=(route,body,name)=>fetch(c.info+'api/'+route,{method:'POST',headers:{
   'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
   body:name?body:JSON.stringify(body)});
  const response=await post('assets',fs.readFileSync(src),path.basename(src));assert.equal(response.status,201);
  const {asset}=await response.json(),id='stock-xml-plain',manual='stock-xml-manual';
  const doc={id,version:1,name:id,width:W,height:H,fps:30,assets:[asset],tracks:[{id:'v',name:'Visual',type:'visual'}],
   clips:[{id:'clip',kind:'image',assetId:asset.id,trackId:'v',start:0,sourceIn:0,duration:2/30}]};
  assert.ok((await post('save',doc)).ok);assert.ok((await post('save',{...doc,id:manual,name:manual})).ok);
  const folder=path.join(c.store,'projects'),sourceFile=path.join(folder,id+'.cutstudio.json');
  const before=fs.readFileSync(sourceFile),original=JSON.parse(before);
  const root=path.join(c.store,'metadata-only'),projectDir=path.join(root,'projects'),staging=path.join(root,'mcp-media-import');
  fs.mkdirSync(root,{mode:0o700});for(const d of [projectDir,staging])fs.mkdirSync(d,{mode:0o700});
  fs.writeFileSync(path.join(projectDir,path.basename(sourceFile)),before);
  const token='1'.repeat(32),bad='2'.repeat(32);
  fs.writeFileSync(path.join(staging,token+'.xml'),xml,{mode:0o600});fs.writeFileSync(path.join(staging,bad+'.xml'),invalid,{mode:0o600});
  const sdk=(key,...fail)=>JSON.parse(execFileSync(py,['-B','qa/test_mcp_kdenlive_stock_stack_bridge.py',root,id,key,...fail],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:45000}));
  assert.equal(sdk(bad,'KDENLIVE_STACK_FIXED_ORDER_REQUIRED'),null);
  assert.deepEqual(fs.readdirSync(projectDir),[path.basename(sourceFile)]);
  const approved=sdk(token),copyPath=path.join(projectDir,approved.copy.projectId+'.cutstudio.json');
  assert.equal(approved.preview.effectCount,3);
  const copy=JSON.parse(fs.readFileSync(copyPath));
  assert.equal(fs.statSync(copyPath).mode&0o777,0o600);
  const effects=[{type:'mirrorHorizontal',enabled:true},{type:'rgbChannelRoute',enabled:true,fromRed:2,fromGreen:1,fromBlue:0},
   {type:'mirrorVertical',enabled:true}];
  assert.deepEqual(copy,{...original,id:copy.id,clips:[{...original.clips[0],effects}]});
  assert.equal(fs.existsSync(path.join(root,'media')),false);
  fs.copyFileSync(copyPath,path.join(folder,path.basename(copyPath)));
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(projectId){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),projectId);await p.reload({waitUntil:'networkidle0'});
   await p.focus('.tl-clip[data-clip-id="clip"]');await p.keyboard.press('Enter');await p.waitForSelector('#kdenlive-stack-file');
  }
  const cdp=await p.createCDPSession();
  async function png(){
   const dir=fs.mkdtempSync(path.join(c.store,'qa-stock-dl-'));
   await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
   await p.click('#export-frame-png');
   for(let i=0;i<160;i++){
    const f=fs.readdirSync(dir).find(n=>n.endsWith('.png'));
    if(f)return run(['-i',path.join(dir,f),'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-']);
    await new Promise(resolve=>setTimeout(resolve,45));
   }
   assert.fail('No native PNG');
  }
  await open(id);const baseline=await png();
  await open(manual);
  p.removeAllListeners('dialog');p.on('dialog',d=>d.accept());
  const loaded=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/kdenlive/effect-stack');
  await (await p.$('#kdenlive-stack-file')).uploadFile(fixture);assert.equal((await loaded).status(),200);
  await p.waitForSelector('[data-fx-type="mirrorVertical"]');
  assert.deepEqual(await p.$$eval('.fx-row',xs=>xs.map(x=>x.dataset.fxType)),effects.map(f=>f.type));
  const saving=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.request().method()==='POST');
  await p.click('#project-save');assert.ok((await saving).ok());
  await open(manual);const native=await png();await open(copy.id);const sdkPng=await png();
  assert.deepEqual(sdkPng,native);
  assert.notDeepEqual(native,baseline);
  for(const [x,y] of [[240,180],[1040,180],[240,540],[1040,540]]){
   const i=(y*W+x)*4,j=((H-1-y)*W+(W-1-x))*4,originalPixel=baseline.subarray(j,j+4);
   assert.deepEqual([...native.subarray(i,i+4)],[originalPixel[2],originalPixel[1],originalPixel[0],originalPixel[3]]);
  }
  assert.deepEqual(fs.readFileSync(sourceFile),before);
  assert.deepEqual(fs.readFileSync(path.join(staging,token+'.xml')),xml);
  assert.deepEqual(fs.readFileSync(path.join(c.store,'media',asset.id+'.png')),fs.readFileSync(src));
  assert.deepEqual(c.errors,[]);
  console.log('QA-02: approved data-only stock XML on a private still; Mac native picker vs SDK exact full decoded RGBA and independent transformed quadrant checks; no external plugin/engine.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
