'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch(),p=c.page,py=process.env.CUT_STUDIO_MCP_PYTHON;
 const run=(...args)=>cp.execFileSync(py,['-B',path.join(__dirname,'test_mcp_three_layer_psd.py'),...args],{encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:50000});
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const assets=[];
  for(const [i,[w,h,color,rect]] of [[1280,720,'#ff0000',[80,80,800,500]],[1280,720,'#00ff00',[440,270,600,350]],[160,90,'#0000ff',[0,0,160,90]]].entries()){
   const data=await p.evaluate(({w,h,color,rect})=>{const cv=document.createElement('canvas');cv.width=w;cv.height=h;const g=cv.getContext('2d');g.fillStyle=color;g.fillRect(...rect);return cv.toDataURL().split(',')[1];},{w,h,color,rect});
   const r=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':'fixture-'+i+'.png'},body:Buffer.from(data,'base64')});
   assert.equal(r.status,201);assets.push((await r.json()).asset);
  }
  const base={version:1,name:'Three synthetic PSD layers',width:1280,height:720,fps:30,assets,
   tracks:[{id:'base',name:'Lower',type:'visual'},{id:'middle',name:'가운데',type:'visual'},{id:'upper',name:'Top',type:'visual'}],
   clips:[{id:'red',trackId:'base',assetId:assets[0].id,kind:'image',start:0,duration:1},
          {id:'green',trackId:'middle',assetId:assets[1].id,kind:'image',start:0,duration:1,opacity:.5},
          {id:'blue',trackId:'upper',assetId:assets[2].id,kind:'image',start:0,duration:1,x:.5,y:.5,scale:.125,opacity:.75}]};
  const dir=path.join(c.store,'projects'),media=path.join(c.store,'media'),output=path.join(c.store,'mcp-render-output');
  fs.chmodSync(dir,0o700);fs.chmodSync(media,0o700);fs.mkdirSync(output,{mode:0o700});
  const mediaPaths=assets.flatMap(a=>['png','json'].map(ext=>path.join(media,a.id+'.'+ext))),originals=mediaPaths.map(f=>fs.readFileSync(f));
  const cdp=await p.createCDPSession();
  const decode=f=>cp.execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-threads','1','-i',f,'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
  for(const hidden of [false,true]){
   const doc=structuredClone(base);doc.id=hidden?'psd-hidden':'psd-visible';doc.tracks[2].muted=hidden;
   const save=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(doc)});assert.ok(save.ok,await save.clone().text());
   const projectPath=path.join(dir,doc.id+'.cutstudio.json'),before=fs.readFileSync(projectPath);
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),doc.id);await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind=image]').length===3);
   const r=JSON.parse(run('--browser',c.store,doc.id));
   const actual=path.join(output,r.exportId+'.psd'),downloads=fs.mkdtempSync(path.join(c.store,'frame-psd-'));
   await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});await p.click('#psd-layered-export');
   let file;for(let i=0;i<180&&!file;i++){file=fs.readdirSync(downloads).find(n=>n.endsWith('.psd'));if(!file)await new Promise(r=>setTimeout(r,50));}assert.ok(file);
   const native=path.join(downloads,file);
   const a=JSON.parse(run('--inspect',actual)),b=JSON.parse(run('--inspect',native));assert.deepEqual(a,b);
   assert.equal(a.length,hidden?2:3);assert.equal(r.hiddenOmitted,hidden?1:0);
   assert.deepEqual(a.map(l=>l.opacity),hidden?[255,128]:[255,128,255]);
   assert.deepEqual(a.map(l=>l.bounds),hidden?[[80,80,800,500],[440,270,600,350]]:[[80,80,800,500],[440,270,600,350],[560,315,160,90]]);
   const x=decode(actual),y=decode(native);assert.equal(x.length,y.length);
   let max=0;for(let i=0;i<x.length;i++)max=Math.max(max,Math.abs(x[i]-y[i]));assert.ok(max<=2,JSON.stringify({hidden,max}));
   assert.ok(fs.readFileSync(projectPath).equals(before));
   console.log('PSD native per-layer independently decoded equality, composite max code difference',max,'hidden',hidden);
  }
  mediaPaths.forEach((f,i)=>assert.ok(fs.readFileSync(f).equals(originals[i])));assert.deepEqual(c.errors,[]);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
