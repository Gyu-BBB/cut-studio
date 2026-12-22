const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',py='/opt/homebrew/bin/python3', w=1280,h=720;
const pts=[[360,300],[740,300],[510,330],[485,267],[485,330],[786,267],[120,150],[85,385]];
const wait=()=>new Promise(r=>setTimeout(r,100));
const max=(actual,wanted)=>Math.max(...actual.flatMap((px,i)=>px.map((v,k)=>Math.abs(v-wanted[i][k]))));
const close=(label,actual,wanted,tolerance)=>assert.ok(max(actual,wanted)<=tolerance,JSON.stringify({label,actual,wanted}));
function rgba(file,time){
 const raw=execFileSync(ff,['-v','error',...(time===undefined?[]:['-ss',String(time)]),'-i',file,'-frames:v','1',
   '-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:w*h*4+65536});
 return pts.map(([x,y])=>[...raw.subarray((y*w+x)*4,(y*w+x)*4+4)]);
}
function formula(mode,b,s){
 const ab=b[3]/255,as=s[3]/255,ao=as+ab*(1-as);
 if(!ao)return [0,0,0,0];
 return [...b.slice(0,3).map((B,i)=>{
  const S=s[i],v=mode==='multiply'?B*S/255:mode==='screen'?B+S-B*S/255:
    mode==='overlay'?(B<127.5?2*B*S/255:255-2*(255-B)*(255-S)/255):S;
  return Math.round((ab*(1-as)*B+as*(1-ab)*S+ab*as*v)/ao);
 }),Math.round(255*ao)];
}
(async()=>{
 const c=await launch(),p=c.page,headers={'X-Cut-Studio':'local','Content-Type':'application/json'};
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function asset(front){
   const raw=await p.evaluate(top=>{
     const a=document.createElement('canvas');a.width=320;a.height=180;const g=a.getContext('2d');
     if(top){
      g.fillStyle='#e22040';g.fillRect(80,65,40,40);g.fillRect(15,70,20,30);
      g.fillStyle='rgba(24,224,44,.5)';g.fillRect(175,65,20,40);
     }else{
      g.fillStyle='rgba(64,128,192,.5)';g.fillRect(70,58,47,53);
      g.fillStyle='#4276ac';g.fillRect(118,58,45,53);
     }
     return a.toDataURL().split(',')[1];
   },front);
   const r=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream',
      'X-Filename':front?'Styled.png':'Background.png'},body:Buffer.from(raw,'base64')});assert.ok(r.ok);
   return (await r.json()).asset;
  }
  const [bottom,upper]=[await asset(false),await asset(true)];
  const lower={id:'lower',trackId:'back',assetId:bottom.id,kind:'image',start:0,duration:5/30};
  const front={id:'styled',trackId:'front',assetId:upper.id,kind:'image',start:2/30,duration:3/30,
    layerShadow:{version:1,enabled:true,color:'#4060c0',opacity:50,x:48,y:24},
    layerOutline:{version:1,enabled:true,color:'#00ff66',opacity:75,width:12},
    layerGloss:{version:1,enabled:true,opacity:50,position:46,width:56,angle:-20}};
  const project={version:1,id:'styled-blend',name:'Styled Blend',width:w,height:h,fps:30,exportRange:{in:2/30,out:3/30},
    tracks:[{id:'back',name:'Background',type:'visual'},{id:'front',name:'Styled',type:'visual'}],assets:[bottom,upper],clips:[lower,front]};
  const reply=await fetch(c.info+'api/save',{method:'POST',headers,body:JSON.stringify(project)});assert.ok(reply.ok,await reply.clone().text());
  await p.click('#project-open');await p.waitForSelector('#project-list button');
  await p.$$eval('#project-list button',b=>b.find(n=>n.textContent.includes('Styled Blend')).click());
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='Styled Blend');
  const select=async()=>{
   await p.$eval('.tl-clip[data-clip-id=styled]',e=>e.focus());await p.keyboard.press('Enter');
  };
  await select();
  await p.waitForFunction(()=>document.querySelector('#viewer-canvas').getContext('2d').getImageData(360,300,1,1).data[0]>200);
  const dir=path.join(c.store,'still');fs.mkdirSync(dir);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
  async function still(){
   await p.click('#export-frame-png');let filename;
   for(let i=0;i<100&&!filename;i++){filename=fs.readdirSync(dir).find(n=>n.endsWith('.png'));if(!filename)await wait();}
   assert.ok(filename);
   const file=path.join(dir,filename),out=rgba(file);fs.unlinkSync(file);return out;
  }
  const preview=()=>p.$eval('#viewer-canvas',(canvas,points)=>points.map(([x,y])=>[...canvas.getContext('2d').getImageData(x,y,1,1).data]),pts);
  async function job(route,body){
   const post=await fetch(c.info+route,{method:'POST',headers,body:JSON.stringify(body)});
   assert.equal(post.status,202,await post.clone().text());const id=(await post.json()).id;
   for(let i=0;i<200;i++){
    const r=await (await fetch(c.info+'api/render/'+id)).json();
    if(r.state==='complete')return path.join(c.store,'exports',r.filename);
    assert.notEqual(r.state,'failed',r.error);await wait();
   }
   throw Error('render timed out');
  }
  const normal=await still();
  const backdrop=[[64,128,192,128],[0,0,0,0],[66,118,172,255],[66,118,172,255],[66,118,172,255],[0,0,0,0],[0,0,0,0],[0,0,0,0]];
  const foreground=[[236,112,132,255],[94,233,108,128],[64,96,191,128],[0,255,101,191],
    [9,232,114,223],[0,255,101,96],[0,0,0,0],[226,32,64,255]];
  close('normal still',normal,backdrop.map((b,i)=>formula('normal',b,foreground[i])),3);
  const maxima={};let lastPreview;
  for(const mode of ['multiply','screen','overlay']){
   await p.select('[data-clip-field=blendMode]',mode);
   const actual=await preview(),frame=await still();lastPreview=actual;
   close(mode+' Canvas + PNG alpha',frame,backdrop.map((b,i)=>formula(mode,b,foreground[i])),4);
   const input={...project,clips:[lower,{...front,blendMode:mode}]};
   const zip=await job('api/render-range',{...input,exportFormat:'pngSequence'}),png=path.join(c.store,mode+'.png');
   execFileSync(py,['-c','import sys,pathlib,zipfile; z=zipfile.ZipFile(sys.argv[1]); assert len(z.namelist())==1; pathlib.Path(sys.argv[2]).write_bytes(z.read(z.namelist()[0]))',zip,png]);
   const sequence=rgba(png);close(mode+' sequence RGBA',sequence,frame,5);
   const mp4=await job('api/render',{...input,exportFormat:'mp4'});
   const encoded=rgba(mp4,2/30);
   close(mode+' MP4 view',encoded,actual,9);
   const black=[0,0,0,255];
   close(mode+' no pre-start styles',rgba(mp4,0),backdrop.map(b=>formula('normal',black,b)),7);
   maxima[mode]={png:max(sequence,frame),mp4:max(encoded,actual)};
  }
  const r=p.waitForResponse(r=>r.url().endsWith('/api/save')&&r.request().method()==='POST');
  await p.click('#project-save');assert.ok((await r).ok());await p.waitForFunction(()=>!document.querySelector('#project-save').disabled);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id=styled]');await select();
  assert.equal(await p.$eval('[data-clip-field=blendMode]',e=>e.value),'overlay');
  for(const style of ['shadow','outline','gloss'])assert.ok(await p.$eval('#layer-'+style+'-enabled',e=>e.checked));
  close('native reopen',await preview(),lastPreview,1);
  const persisted=JSON.parse(fs.readFileSync(path.join(c.store,'projects','styled-blend.cutstudio.json')));
  const pack=await fetch(c.info+'api/package/export',{method:'POST',headers,body:JSON.stringify(persisted)});
  assert.ok(pack.ok,await pack.clone().text());
  const copied=await fetch(c.info+'api/package/import',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/zip'},body:await pack.arrayBuffer()});
  assert.ok(copied.ok,await copied.clone().text());
  const imported=(await copied.json()).project, importedFront=imported.clips.find(x=>x.id==='styled');
  assert.equal(importedFront.blendMode,'overlay');assert.notEqual(importedFront.assetId,front.assetId);
  for(const key of ['layerShadow','layerOutline','layerGloss'])assert.deepEqual(importedFront[key],front[key]);
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),imported.id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id=styled]');await select();
  assert.equal(await p.$eval('[data-clip-field=blendMode]',e=>e.value),'overlay');
  close('portable reopen',await still(),backdrop.map((b,i)=>formula('overlay',b,foreground[i])),4);
  assert.deepEqual(c.errors,[]);console.log('GFX-17 styled blend Mac Chrome / frame PNG / PNG sequence / MP4 at frame 2 and before start:',maxima);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
