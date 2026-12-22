'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON;assert.ok(python);
 const c=await launch(),p=c.page,ff='/opt/homebrew/bin/ffmpeg';
 const run=(...args)=>cp.execFileSync(python,['-B','-m','qa.test_mcp_still_psd_export',...args],{encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:35000});
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const assets=[];
  for(const [i,[w,color]] of [[160,'#ff0000'],[80,'#0000ff']].entries()){
   const data=await p.evaluate(({w,color})=>{const cv=document.createElement('canvas');cv.width=w;cv.height=90;const g=cv.getContext('2d');g.fillStyle=color;g.fillRect(0,0,w,90);return cv.toDataURL().split(',')[1];},{w,color});
   const r=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':'still-'+i+'.png'},body:Buffer.from(data,'base64')});
   assert.equal(r.status,201);assets.push((await r.json()).asset);
  }
  const project={version:1,id:'psd-fixture',name:'Native layered PSD exact still',width:1280,height:720,fps:24,
   tracks:[{id:'base',name:'Lower',type:'visual'},{id:'upper',name:'상단',type:'visual'}],assets,
   clips:[{id:'red',trackId:'base',assetId:assets[0].id,kind:'image',start:0,duration:.5,x:.375,y:.5,scale:.125},
          {id:'blue',trackId:'upper',assetId:assets[1].id,kind:'image',start:0,duration:.5,x:.4375,y:.5,scale:.125}]};
  const save=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(project)});
  assert.ok(save.ok,await save.clone().text());
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),project.id);await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(name=>document.querySelector('#project-name').value===name&&document.querySelectorAll('.tl-clip[data-kind=image]').length===2,{},project.name);
  const dir=path.join(c.store,'projects'),output=path.join(c.store,'mcp-render-output');
  fs.chmodSync(dir,0o700);fs.mkdirSync(output,{mode:0o700});
  const paths=[path.join(dir,project.id+'.cutstudio.json'),...assets.flatMap(a=>['png','json'].map(ext=>path.join(c.store,'media',a.id+'.'+ext)))];
  const originals=paths.map(f=>fs.readFileSync(f));
  const receipt=JSON.parse(run('--browser-export',c.store));
  const actual=path.join(output,receipt.exportId+'.psd');
  const downloads=fs.mkdtempSync(path.join(c.store,'frame-psd-'));
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  await p.click('#psd-layered-export');
  let file;
  for(let i=0;i<150&&!file;i++){
   file=fs.readdirSync(downloads).find(n=>n.endsWith('.psd'));
   if(!file)await new Promise(r=>setTimeout(r,50));
  }
  assert.ok(file);const native=path.join(downloads,file);
  assert.deepEqual(fs.readFileSync(actual),fs.readFileSync(native));
  assert.deepEqual(JSON.parse(run('--inspect',actual)),[['Lower',[400,315,160,90],255,true],['상단',[520,315,80,90],255,true]]);
  const qa=cp.execFileSync('/usr/bin/sips',['-g','format','-g','pixelWidth','-g','pixelHeight',actual],{encoding:'utf8'});
  assert.match(qa,/format: psd/);assert.match(qa,/pixelWidth: 1280/);
  const rgba=cp.execFileSync(ff,['-v','error','-threads','1','-i',actual,'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
  const px=(x,y)=>{const i=4*(y*1280+x);return [...rgba.subarray(i,i+4)]};
  assert.deepEqual(px(399,330),[0,0,0,255]);assert.deepEqual(px(450,330),[255,0,0,255]);
  assert.deepEqual(px(540,330),[0,0,255,255]);assert.deepEqual(px(600,330),[0,0,0,255]);
  paths.forEach((f,i)=>assert.deepEqual(fs.readFileSync(f),originals[i]));assert.deepEqual(c.errors,[]);
  console.log('XCH-07 exact private MCP layered PSD matches actual Mac Chrome bytes; independent decoder pixels and editable layer names/geometry/opacity verified.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
