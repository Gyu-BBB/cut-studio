const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',N=720;
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page,mode=process.env.CUT_STUDIO_MASK_BLEND||'multiply';
 try{
  const original=path.join(c.store,'independent.psd');
  cp.execFileSync('python3',['-B','-m','qa.test_psd_masked_blend','--fixture',original,mode]);
  const post=(route,body)=>fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(body)});
  let id='maskblend-first';
  const root=()=>path.join(c.store,'projects',id+'.cutstudio.json');
  const make=async()=>assert.ok((await post('api/save',{id,name:id,version:1,width:N,height:N,fps:24,assets:[],clips:[],
   tracks:[{id:'v',name:'Empty',type:'visual'}]})).ok);
  const reopen=async n=>{
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction((id,n)=>document.querySelector('#project-name').value===id&&document.querySelectorAll('.tl-clip').length===n,{},id,n);
  };
  const dialog='.psd-import-report[open]';
  const upload=async file=>{
   await p.waitForSelector('#psd-masked-blend-button:not([disabled])');
   await (await p.$('#psd-masked-blend-input')).uploadFile(file);
   await p.waitForSelector(dialog);
  };
  const commit=async()=>{await p.click(dialog+' .psd-report-actions button:last-child');
   await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===3);};
  const save=async()=>{
   const pending=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.ok());
   await p.click('#project-save');return (await (await pending).json()).project;
  };
  const cdp=await p.createCDPSession();
  async function download(btn,ext){
   const dir=fs.mkdtempSync(path.join(c.store,'downloads-'));
   await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});await p.click(btn);
   for(let i=0;i<150;i++){
    const name=fs.readdirSync(dir).find(x=>x.endsWith(ext));
    if(name)return path.join(dir,name);
    await new Promise(r=>setTimeout(r,50));
   }
   throw Error('No download from '+btn);
  }
  const decode=file=>cp.execFileSync(ff,['-v','error','-threads','1','-i',file,'-pix_fmt','rgba','-frames:v','1','-f','rawvideo','-'],
   {maxBuffer:N*N*4+65536});
  const source=id=>path.join(c.store,'media',JSON.parse(fs.readFileSync(path.join(c.store,'media',id+'.json'))).filename);
  const media=()=>fs.readdirSync(path.join(c.store,'media')).sort();
  const rgba=(b,x,y=360)=>[...b.subarray(4*(y*N+x),4*(y*N+x)+4)];
  await make();const unchanged=fs.readFileSync(root());await p.goto(c.info,{waitUntil:'networkidle0'});await reopen(0);
  const before=media();
  await upload(original);assert.match(await p.$eval(dialog,n=>n.textContent),/알파 매트를 별도로/);
  await p.click(dialog+' .psd-report-actions button:first-child');
  assert.deepEqual(media(),before);assert.deepEqual(fs.readFileSync(root()),unchanged);
  await upload(original);await commit();
  const first=await save();
  const upper=first.clips.find(c=>c.blendMode===mode),matte=first.clips.find(c=>c.trackId===upper.trackMatte.track);
  assert.equal(upper.opacity,204/255);assert.equal(upper.trackMatte.mode,'alpha');assert.equal(first.tracks.find(t=>t.id===matte.trackId).muted,true);
  assert.deepEqual(rgba(decode(source(upper.assetId)),100),[80,200,240,160]);
  assert.deepEqual([100,360,600].map(x=>rgba(decode(source(matte.assetId)),x)[3]),[0,128,255]);
  const invariant=await post('api/psd/export-masked-blend',{project:{...first,clips:first.clips.map(c=>c.id===upper.id?{...c,rotation:1}:c)},frame:0});
  assert.equal(invariant.status,400);
  await reopen(3);
  const display=decode(await download('#export-frame-png','.png'));
  const expected=path.join(c.store,'expected.png'),output=path.join(c.store,'actual.png');
  cp.execFileSync('/usr/bin/sips',['-s','format','png',original,'--out',expected]);
  const want=decode(expected);
  const delta=Math.max(...[100,360,600].flatMap(x=>rgba(want,x).map((a,k)=>Math.abs(a-rgba(display,x)[k]))));
  assert.ok(delta<=2,JSON.stringify({delta,actual:[100,360,600].map(x=>rgba(display,x)),expected:[100,360,600].map(x=>rgba(want,x))}));
  const exported=await download('#psd-masked-blend-export','.psd');
  cp.execFileSync('/usr/bin/sips',['-s','format','png',exported,'--out',output]);assert.ok(decode(output).equals(want));
  id='maskblend-roundtrip';await make();await reopen(0);await upload(exported);await commit();
  const next=await save();assert.deepEqual(next.tracks.map(t=>t.name),first.tracks.map(t=>t.name));
  const round=next.clips.find(c=>c.blendMode===mode);assert.equal(round.opacity,204/255);
  for(const [i,row] of next.clips.entries())assert.ok(decode(source(row.assetId)).equals(decode(source(first.clips[i].assetId))));
  await reopen(3);
  await p.$eval('.tl-clip[data-clip-id="'+round.id+'"]',n=>n.focus());await p.keyboard.press('Enter');
  await p.select('#track-matte-source','');
  assert.equal((await save()).clips.find(c=>c.id===round.id).trackMatte,undefined);
  await reopen(3);
  const edited=decode(await download('#export-frame-png','.png'));
  assert.deepEqual(rgba(edited,100),rgba(edited,600));
  assert.notDeepEqual(rgba(edited,100),rgba(display,100));
  assert.deepEqual(c.errors,[]);
  console.log('Actual masked '+mode+' PSD roundtrip, independent composite exact, source RGBA and alpha matte exact; editable mask detached after reopen. Preview delta:',delta);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
