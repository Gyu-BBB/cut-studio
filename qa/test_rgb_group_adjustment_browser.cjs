const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const pause=()=>new Promise(r=>setTimeout(r,100));
(async()=>{
 const c=await launch(),p=c.page,headers={'X-Cut-Studio':'local','Content-Type':'application/json'};
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const colors=['#787878','#2fc840','#506478'],assets=[],bytes=[];
  async function upload(filename,data){
   const r=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':filename},body:data});
   assert.equal(r.status,201);return (await r.json()).asset;
  }
  for(const [i,color] of colors.entries()){
   const b64=await p.evaluate(color=>{
     const img=document.createElement('canvas');img.width=320;img.height=180;const g=img.getContext('2d');
     g.fillStyle=color;g.fillRect(0,0,320,180);return img.toDataURL().split(',')[1];
   },color);
   bytes.push(Buffer.from(b64,'base64'));assets.push(await upload('rgb-group-'+i+'.png',bytes[i]));
  }
  const video=path.join(c.store,'scope-test.mp4');
  const ff='/opt/homebrew/bin/ffmpeg';
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=c=blue:s=96x64:r=30','-t','0.6','-c:v','libx264','-pix_fmt','yuv420p',video]);
  assets.push(await upload('scope-test.mp4',fs.readFileSync(video)));
  const tracks=[{id:'main',name:'Main',type:'visual'},{id:'secondary',name:'Secondary',type:'visual'},
    {id:'peer',name:'Unselected',type:'visual'},{id:'ctl',name:'Control',type:'visual'}];
  const project={version:1,id:'color-scope',name:'Color scope fixture',width:1280,height:720,fps:30,assets,tracks,
    clips:[{id:'a',trackId:'main',assetId:assets[0].id,kind:'image',start:0,duration:.6},
      {id:'b',trackId:'secondary',assetId:assets[2].id,kind:'image',start:0,duration:.6,x:.6,scale:.2},
      {id:'p',trackId:'peer',assetId:assets[1].id,kind:'image',start:0,duration:.6,x:.82,scale:.28},
      {id:'v',trackId:'secondary',assetId:assets[3].id,kind:'video',start:0,duration:.5,x:.10,y:.13,scale:.14}]};
  const created=await fetch(c.info+'api/save',{method:'POST',headers,body:JSON.stringify(project)});assert.ok(created.ok,await created.clone().text());
  await p.click('#project-open');await p.waitForSelector('#project-list button');
  await p.$$eval('#project-list button',rows=>rows.find(x=>x.textContent.includes('Color scope fixture')).click());
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='Color scope fixture');
  const pts=[[430,360],[430,240],[100,300],[768,360],[1050,360],[128,94]];
  const preview=()=>p.$eval('#viewer-canvas',(canvas,xy)=>xy.map(([x,y])=>[...canvas.getContext('2d').getImageData(x,y,1,1).data].slice(0,3)),pts);
  const expect=async wanted=>p.waitForFunction((coords,v)=>{
    const ctx=document.querySelector('#viewer-canvas').getContext('2d');
    return coords.every(([x,y],i)=>[...ctx.getImageData(x,y,1,1).data].slice(0,3).every((c,k)=>Math.abs(c-v[i][k])<=2));
  },{timeout:7000},pts,wanted);
  const baseline=[[120,120,120],[120,120,120],[120,120,120],[80,100,120],[47,200,64],[0,0,255]];
  await expect(baseline);
  const exact=await preview();
  const set=(id,value)=>p.$eval('#adjustment-'+id,(e,v)=>e.value=String(v),value);
  await p.click('#adjustment-open');await p.select('#adjustment-owner','ctl');await p.select('#adjustment-target','main');
  await set('amount',40);await p.click('#adjustment-apply');
  const justBright=[[168,168,168],[168,168,168],...baseline.slice(2)];await expect(justBright);
  await p.click('#adjustment-color-open');await p.select('#adjustment-owner','ctl');await p.select('#adjustment-target','main','secondary');
  for(const [id,v] of Object.entries({red:30,green:-20,blue:10,x:30,y:40,width:35,height:20}))await set(id,v);
  await p.click('#adjustment-apply');const both=[[198,148,178],[168,168,168],baseline[2],[110,80,130],...baseline.slice(4)];await expect(both);
  const control=()=>p.$eval('#adjustment-enabled',e=>e.checked);
  for(const [button,expected] of [['#adjustment-color-open',justBright],['#adjustment-open',baseline],['#adjustment-color-open',[[150,100,130],baseline[1],baseline[2],[110,80,130],...baseline.slice(4)]],['#adjustment-open',both]]){
   await p.click(button);assert.equal(typeof await control(),'boolean');await p.click('#adjustment-enabled');await p.click('#adjustment-apply');await expect(expected);
  }
  const observed=await preview();
  for(const i of [2,4,5])assert.deepEqual(observed[i],exact[i]);
  const response=p.waitForResponse(r=>r.url().endsWith('/api/save')&&r.request().method()==='POST');
  await p.click('#project-save');assert.ok((await response).ok());
  await p.waitForFunction(()=>!document.querySelector('#project-save').disabled);
  const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects','color-scope.cutstudio.json')));
  assert.deepEqual(saved.trackAdjustment,{version:1,targetId:'main',ownerId:'ctl',enabled:true,amount:.4,bounds:[.25,.25,.5,.5]});
  assert.deepEqual(saved.trackColorAdjustment,{version:3,targetIds:['secondary','main'],ownerId:'ctl',enabled:true,rgb:[30,-20,10],bounds:[.3,.4,.35,.2]});
  assert.deepEqual(saved.tracks.map(t=>[t.id,t.name,t.muted]),tracks.map(t=>[t.id,t.name,false]));
  await p.reload({waitUntil:'networkidle0'});await expect(both);
  const exports=path.join(c.store,'color-stills');fs.mkdirSync(exports);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:exports});
  await p.click('#export-frame-png');let file;
  for(let i=0;i<100&&!file;i++){file=fs.readdirSync(exports).find(n=>n.endsWith('.png'));if(!file)await pause();}
  assert.ok(file);
  function decode(file){
   const rgba=execFileSync(ff,['-v','error','-i',file,'-pix_fmt','rgba','-frames:v','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
   return pts.map(([x,y])=>[...rgba.subarray((y*1280+x)*4,(y*1280+x)*4+3)]);
  }
  const sample=decode(path.join(exports,file));for(const i of [2,4,5])assert.deepEqual(sample[i],exact[i]);
  await p.click('#project-export');await p.waitForSelector('#export-link:not([hidden])',{timeout:30000});
  const movie=decode(path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download)));
  assert.ok(movie.every((a,i)=>a.every((v,k)=>Math.abs(v-both[i][k])<=7)),JSON.stringify(movie));
  async function sequence(document, name){
   const request=await fetch(c.info+'api/render-range',{method:'POST',headers,body:JSON.stringify({...document,exportFormat:'pngSequence',exportRange:{in:0,out:1/30}})});
   assert.equal(request.status,202,await request.clone().text());const id=(await request.json()).id;
   for(let i=0;i<100;i++){
    const status=await (await fetch(c.info+'api/render/'+id)).json();
    assert.notEqual(status.state,'failed',status.error);
    if(status.state==='complete'){
      const png=path.join(c.store,name+'.png'),zip=path.join(c.store,'exports',status.filename);
      execFileSync('/opt/homebrew/bin/python3',['-c','import sys,pathlib,zipfile; pathlib.Path(sys.argv[2]).write_bytes(zipfile.ZipFile(sys.argv[1]).read("frame_00000000.png"))',zip,png]);
      return decode(png);
    }
    await pause();
   }
   throw Error('sequence timeout');
  }
  const pngOn=await sequence(saved,'rgb-on');
  const pngOff=await sequence({...saved,trackAdjustment:{...saved.trackAdjustment,enabled:false},
    trackColorAdjustment:{...saved.trackColorAdjustment,enabled:false}},'rgb-off');
  for(const i of [2,4,5])assert.deepEqual(pngOn[i],pngOff[i]);
  for(const i of [0,1,3])assert.notDeepEqual(pngOn[i],pngOff[i]);
  const pack=await fetch(c.info+'api/package/export',{method:'POST',headers,body:JSON.stringify(saved)});assert.ok(pack.ok,await pack.clone().text());
  const imp=await fetch(c.info+'api/package/import',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/zip'},body:await pack.arrayBuffer()});
  assert.ok(imp.ok,await imp.clone().text());const round=(await imp.json()).project;
  assert.deepEqual(round.trackColorAdjustment,saved.trackColorAdjustment);assert.deepEqual(round.trackAdjustment,saved.trackAdjustment);
  for(let i=0;i<3;i++)assert.deepEqual(fs.readFileSync(path.join(c.store,'media',assets[i].id+'.png')),bytes[i]);
  assert.deepEqual(c.errors,[]);console.log('COL-10 native RGB and brightness layers: independent masks/toggles, untouched peer and video-clip pixels, actual PNG/MP4 and portable ZIP.',{sample,movie});
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
