const {launch}=require('./test_audio_meter_browser.cjs');
const {execFileSync}=require('node:child_process'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',W=720,H=720, positions=[[53,11],[68,27],[84,39],[108,71],[124,85]];
const raw=Buffer.alloc(W*H*4);
for(let y=0;y<H;y++)for(let x=0;x<W;x++){
 const c=x===98?[245,245,245,255]:((Math.floor(x/81)+Math.floor(y/73))%2===0)?[210,55,115,255]:[33,166,83,255];raw.set(c,(y*W+x)*4);
}
const samples=(a)=>positions.map(([x,y])=>{const sx=Math.floor((x-40+.5)*W/100),sy=Math.floor((y+.5)*H/100);return [...a.subarray((sy*W+sx)*4,(sy*W+sx)*4+3)]});
function decoded(f){
 return execFileSync(ff,['-v','error','-i',f,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:W*H*5});
}
(async()=>{
 const c=await launch(),p=c.page,downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
 try{
 const img=path.join(c.store,'filter-fixture.png');
 execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgba','-video_size',W+'x'+H,'-i','-','-frames:v','1','-c:v','png','-threads','1',img],{input:raw});
 async function post(route,data,name){
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},body:name?data:JSON.stringify(data)});return {status:r.status,body:await r.json()};
 }
 const r=await post('api/assets',fs.readFileSync(img),'filter-fixture.png');assert.equal(r.status,201);
 const a=r.body.asset,d={version:1,id:'photo-filter',name:'Photo filters',width:W,height:H,fps:30,tracks:[{id:'visual',name:'Visual',type:'visual'}],assets:[a],clips:[{id:'clip',kind:'image',assetId:a.id,trackId:'visual',start:0,duration:1/30}],exportRange:{in:0,out:1/30}};
 assert.ok((await post('api/save',d)).status<300);
 const session=await p.createCDPSession();await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
 await p.goto(c.info,{waitUntil:'networkidle0'});
 await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),d.id);await p.reload({waitUntil:'networkidle0'});
 await p.waitForSelector('.tl-clip[data-clip-id=clip]');await p.focus('.tl-clip[data-clip-id=clip]');await p.keyboard.press('Enter');
 await p.click('#photo-filter-gallery summary');
 await p.waitForFunction(()=>!document.querySelector('#photo-filter-apply').disabled);
 const values=async id=>p.$eval(id,(n,xy)=>{const c=n.getContext('2d');return xy.map(([x,y])=>[...c.getImageData(x,y,1,1).data].slice(0,3));},positions);
 const closeEnough=(a,b,n=2)=>a.every((v,i)=>v.every((k,j)=>Math.abs(k-b[i][j])<=n));
 async function download(selector,ext){
  const pre=new Set(fs.readdirSync(downloads));await p.click(selector);
  for(let i=0;i<100;i++){const f=fs.readdirSync(downloads).find(f=>f.endsWith(ext)&&!pre.has(f));if(f)return path.join(downloads,f);await new Promise(r=>setTimeout(r,50));}
  throw Error('download timeout '+selector+': '+await p.$eval('#project-status',n=>n.textContent)+' '+JSON.stringify(fs.readdirSync(downloads)));
 }
 const results=[];
 for(let i=0;i<4;i++){
  await p.click('#photo-pick-'+i);assert.equal(await p.$eval('#photo-pick-'+i,n=>n.getAttribute('aria-pressed')),'true');
  assert.equal(await p.$('[data-fx-type]'),null); // thumbnail change does not edit the project
  const before=await values('#photo-before'),after=await values('#photo-after');
  assert.ok(!closeEnough(before,after),JSON.stringify({i,before,after}));
  if(i===0)assert.ok(after.every(([r,g,b])=>r===g&&g===b),JSON.stringify(after));
  if(i===2){assert.ok(after.every(([r,g,b])=>r===g&&g===b),JSON.stringify(after));assert.notEqual(after[0][0],128);}
  await p.click('#photo-filter-apply');const type=['photoGray','posterize','photoEmboss','privacyMosaic'][i];
  await p.waitForSelector('[data-fx-type='+type+']');
  const png=await download('#export-frame-png','.png'),psd=await download('#psd-export-button','.psd');
  const fromPNG=samples(decoded(png)),fromPSD=samples(decoded(psd));
  assert.ok(closeEnough(after,fromPNG),JSON.stringify({i,after,fromPNG}));
  assert.deepEqual(fromPNG,fromPSD);
  fs.renameSync(png,path.join(c.store,"checked-"+i+".png"));fs.renameSync(psd,path.join(c.store,"checked-"+i+".psd"));
  results.push([type,after,fromPNG]);
  await p.keyboard.down('Meta');await p.keyboard.press('z');await p.keyboard.up('Meta');
  await p.waitForFunction(()=>!document.querySelector('[data-fx-type]'));
  await p.waitForFunction(()=>!document.querySelector('#photo-filter-apply').disabled);
 }
 await p.click('#photo-pick-0');await p.click('#photo-filter-apply');await p.click('#project-save');
 await p.waitForFunction(()=>/저장했어요|saved/i.test(document.querySelector('#project-status').textContent));
 const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects',d.id+'.cutstudio.json')));
 assert.deepEqual(saved.clips[0].effects,[{type:'photoGray',enabled:true}]);
 assert.equal((await post('api/exchange/edl/export',saved)).status,400);
 await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id=clip]');await p.focus('.tl-clip[data-clip-id=clip]');await p.keyboard.press('Enter');
 await p.waitForSelector('[data-fx-type=photoGray]');await p.select('#ui-language','en');
 assert.equal(await p.$eval('#photo-filter-gallery summary',n=>n.textContent),'Photo filter gallery');
 assert.deepEqual(c.errors,[]);
 console.log('FX-21 four actual gallery previews agree with PNG, flattened PSD pixels exactly match PNG, selection is nonmutating; apply/undo/save/reopen',JSON.stringify(results));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
