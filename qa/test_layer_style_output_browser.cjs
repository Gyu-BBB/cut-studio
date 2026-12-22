const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',py='/opt/homebrew/bin/python3';
(async()=>{
 const c=await launch(),p=c.page,headers={'X-Cut-Studio':'local','Content-Type':'application/json'};
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const fixture=await p.evaluate(()=>{
    const a=document.createElement('canvas');a.width=320;a.height=180;const g=a.getContext('2d');
    g.fillStyle='#e22040';g.fillRect(80,65,40,40);g.fillRect(15,70,20,30);g.fillStyle='rgba(24,224,44,.5)';g.fillRect(175,65,20,40);
    return a.toDataURL().split(',')[1];
  });
  const input=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':'styles.png'},body:Buffer.from(fixture,'base64')});
  assert.ok(input.ok);const asset=(await input.json()).asset;
  const clip={id:'style',trackId:'visual',assetId:asset.id,kind:'image',start:0,duration:.3,x:.5125,y:.525,
             layerShadow:{version:1,enabled:true,color:'#4060c0',opacity:50,x:48,y:24},
             layerOutline:{version:1,enabled:true,color:'#00ff66',opacity:75,width:12},
             layerGloss:{version:1,enabled:true,opacity:50,position:46,width:56,angle:-20}};
  const project={version:1,id:'layer-style-output',name:'Layer style output',width:1280,height:720,fps:30,
                 exportRange:{in:0,out:.1},tracks:[{id:'visual',name:'Image',type:'visual'}],assets:[asset],clips:[clip]};
  const saved=await fetch(c.info+'api/save',{method:'POST',headers,body:JSON.stringify(project)});assert.ok(saved.ok,await saved.clone().text());
  await p.click('#project-open');await p.waitForSelector('#project-list button');
  await p.$$eval('#project-list button',rows=>rows.find(x=>x.textContent.includes('Layer style output')).click());
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='Layer style output');
  const coords=[[360,300],[740,300],[510,330],[485,267],[485,330],[786,267],[120,150],[85,385]].map(([x,y])=>[x+16,y+18]);
  await p.waitForFunction(()=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(376,318,1,1).data[1]>90);
  const preview=await p.$eval('#viewer-canvas',(c,pts)=>pts.map(([x,y])=>[...c.getContext('2d').getImageData(x,y,1,1).data]),coords);
  const dir=path.join(c.store,'layer-still');fs.mkdirSync(dir);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
  await p.click('#export-frame-png');
  const pause=()=>new Promise(r=>setTimeout(r,100));let name;
  for(let i=0;i<100&&!name;i++){name=fs.readdirSync(dir).find(n=>n.endsWith('.png'));if(!name)await pause();}
  assert.ok(name);
  function rgb(file,t){
    const raw=execFileSync(ff,['-v','error',...(t===undefined?[]:['-ss',String(t)]),'-i',file,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
    return coords.map(([x,y])=>[...raw.subarray((y*1280+x)*4,(y*1280+x)*4+4)]);
  }
  const still=rgb(path.join(dir,name));
  async function job(route,body){
    const post=await fetch(c.info+route,{method:'POST',headers,body:JSON.stringify(body)});
    assert.equal(post.status,202,await post.clone().text());const id=(await post.json()).id;
    for(let i=0;i<200;i++){
      const t=await (await fetch(c.info+'api/render/'+id)).json();
      if(t.state==='complete')return path.join(c.store,'exports',t.filename);
      assert.notEqual(t.state,'failed',t.error);
      await pause();
    }
    throw Error('render timed out');
  }
  const zip=await job('api/render-range',{...project,exportFormat:'pngSequence'});
  const seq=path.join(c.store,'styles-output.png');
  execFileSync(py,['-c','import sys,pathlib,zipfile; z=zipfile.ZipFile(sys.argv[1]); assert len(z.namelist())==3; pathlib.Path(sys.argv[2]).write_bytes(z.read("frame_00000000.png"))',zip,seq]);
  const frames=rgb(seq);
  const close=(actual,wanted,tol)=>assert.ok(actual.every((pixel,i)=>pixel.every((v,k)=>Math.abs(v-wanted[i][k])<=tol)),
                                             JSON.stringify({actual,wanted}));
  close(frames,still,3);
  const mp4=await job('api/render',{...project,exportFormat:'mp4'});
  const first=rgb(mp4),later=rgb(mp4,.2);close(first,preview,9);close(later,preview,9);
  const late=await job('api/render',{...project,clips:[{...clip,start:.1}],exportFormat:'mp4'});
  close(rgb(late,1/30),coords.map(()=>[0,0,0,255]),2);close(rgb(late,.2),preview,9);
  const max=(a,b)=>Math.max(...a.flatMap((row,i)=>row.map((v,k)=>Math.abs(v-b[i][k]))));
  for(const [change,expected] of [[{clips:[{...clip,cropLeft:.1}]},/일반 정지 PNG/],
                                  [{clips:[{...clip,rotation:1}]},/일반 정지 PNG/],[{outputSize:'1920x1080'},/일반 정지 PNG/],[{exportFormat:'hevc'},/H.264 MP4/]]){
    const not=await fetch(c.info+'api/render',{method:'POST',headers,body:JSON.stringify({...project,...change})});
    assert.equal(not.status,400);assert.match((await not.json()).error,expected);
  }
  assert.deepEqual(c.errors,[]);console.log('GFX-17 styles into MP4 and transparent PNG sequence at matching coordinates:',{pngMax:max(frames,still),mp4Max:[max(first,preview),max(later,preview)],frames,still,preview});
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
