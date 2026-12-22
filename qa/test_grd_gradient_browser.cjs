const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', W=720,H=720;
const bytes=Buffer.from, cat=Buffer.concat;
const u=(n,...xs)=>{const b=Buffer.alloc(n*xs.length);xs.forEach((x,i)=>b.writeUIntBE(x,i*n,n));return b;};
const dbl=n=>{const b=Buffer.alloc(8);b.writeDoubleBE(n);return b;};
const id=s=>cat([u(4,s.length===4?0:s.length),bytes(s)]);
const str=s=>cat([u(4,s.length+1),bytes(s+'\0','utf16le').swap16()]);
const field=(k,type,value)=>cat([id(k),bytes(type),value]);
const obj=(cls,...rows)=>cat([str(''),id(cls),u(4,rows.length),...rows]);
const list=(...rows)=>cat([u(4,rows.length),...rows.map(x=>cat([bytes('Objc'),x]))]);
const en=(cls,v)=>cat([id(cls),id(v)]);
const at=n=>field('Lctn','long',u(4,n)), mid=n=>field('Mdpn','long',u(4,n));
const color=(stop,r,g,b,m=50)=>obj('Clrt',field('Type','enum',en('Clry','UsrS')),at(stop),mid(m),
  field('Clr ','Objc',obj('RGBC',field('Rd  ','doub',dbl(r)),field('Grn ','doub',dbl(g)),field('Bl  ','doub',dbl(b)))));
const alpha=(stop,a)=>obj('TrnS',at(stop),mid(50),field('Opct','UntF',cat([bytes('#Prc'),dbl(a)])));
function member(smooth=0,name='RGB alpha chart',midpoint=50,alphaOne=75){
 const g=obj('Grdn',field('Nm  ','TEXT',str(name)),field('GrdF','enum',en('GrdF','CstS')),
   field('Intr','doub',dbl(smooth)),field('Clrs','VlLs',list(color(0,12,42,222,midpoint),color(2048,132,102,142),color(4096,212,182,42))),
   field('Trns','VlLs',list(alpha(0,100),alpha(1024,alphaOne),alpha(3072,50),alpha(4096,100))));
 return obj('Grdn',field('Grad','Objc',g));
}
function collection(...members){
 return cat([bytes('8BGR'),u(2,5),u(4,16),obj('null',field('GrdL','VlLs',list(...members)))]);
}
function fixture(smooth=0){return collection(member(smooth));}
// Read just the documented outer envelope of the pinned external fixture,
// keeping the complete original descriptor bytes; does not use editor parser.
function extractPinned(input){
 const bin=fs.readFileSync(input);
 const hash=require('node:crypto').createHash('sha256').update(bin).digest('hex');
 assert.equal(hash,'5a7535651b240c7dc5aa932f76dce158bbc9099cdccf1df6b266d59f7bb9e42c');
 let i=10; const takeN=()=>{const n=bin.readUInt32BE(i);i+=4;return n;};
 const takeId=()=>{const n=takeN()||4,v=bin.subarray(i,i+n).toString('ascii');i+=n;return v;};
 i+=4+2*bin.readUInt32BE(i);
 assert.equal(takeId(),'null');assert.equal(takeN(),1);assert.equal(takeId(),'GrdL');assert.equal(bin.subarray(i,i+4).toString('ascii'),'VlLs');i+=4;
 assert.equal(takeN(),1);assert.equal(bin.subarray(i,i+4).toString('ascii'),'Objc');i+=4;
 return bin.subarray(i);
}
const sampleX=[0,180,360,539,719], table=[[12,42,222,255],[72,72,182,191],[132,102,142,159],[172,142,92,128],[212,182,42,255]];
const check=p=>p.forEach((row,i)=>row.forEach((v,j)=>assert.ok(Math.abs(v-table[i][j])<=(j===3?1:2),JSON.stringify({i,j,v,expected:table[i][j],row}))));
(async()=>{
 const c=await launch(),p=c.page;
 try{
 const root=path.join(c.store,'fixtures');fs.mkdirSync(root);
 const valid=path.join(root,'RGBalpha.grd'),bad=path.join(root,'Unsupported.grd'),short=path.join(root,'Truncated.grd');
 fs.writeFileSync(valid,fixture());fs.writeFileSync(bad,fixture(4096));fs.writeFileSync(short,fixture().subarray(0,34));
 const multi=path.join(root,'MixedCollection.grd');
 const pinned=process.env.CUT_STUDIO_EXTERNAL_GRD;
 fs.writeFileSync(multi,collection(pinned?extractPinned(pinned):member(4096,'Readback'),
    member(0,'Custom midpoint',25),member()));
 const project={version:1,id:'grd-fixture',name:'Gradient test',width:W,height:H,fps:24,
   tracks:[{id:'t',name:'Visual',type:'visual'}],assets:[],clips:[]};
 const res=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(project)});
 assert.ok(res.ok,await res.text());await p.goto(c.info,{waitUntil:'networkidle0'});
 await p.evaluate(()=>localStorage.setItem('cutStudioLast','grd-fixture'));await p.reload({waitUntil:'networkidle0'});
 const grdDownloads=path.join(c.store,'grd-downloads');fs.mkdirSync(grdDownloads);
 const session=await p.createCDPSession();
 await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:grdDownloads});
 const downloadGrd=async()=>{
  clearGrd();
  await p.click('#fill-grd-export');
  for(let i=0;i<150;i++){
   const file=fs.readdirSync(grdDownloads).find(f=>f.endsWith('.grd'));
   if(file){const candidate=path.join(grdDownloads,file);if(fs.statSync(candidate).size===fs.statSync(valid).size)return candidate;}
   await new Promise(r=>setTimeout(r,50));
  }
  throw Error('GRD download not found.');
 };
 const clearGrd=()=>fs.readdirSync(grdDownloads).filter(f=>f.endsWith('.grd')).forEach(f=>fs.unlinkSync(path.join(grdDownloads,f)));
 await p.click('#fill-layer-open');
 const input=await p.$('#fill-grd-file'), upload=file=>input.uploadFile(file);
 for(const f of [short,bad]){
  await upload(f);
  await p.waitForFunction(()=>document.querySelector('#fill-layer-status').textContent.includes('지원'));
  assert.ok(await p.$eval('#fill-layer-save',e=>e.disabled));
  assert.ok(await p.$eval('#fill-grd-export',e=>e.disabled));
  assert.equal((await p.$$('.tl-clip')).length,0);
 }
 if(process.env.CUT_STUDIO_EXTERNAL_GRD){
  const data=[...fs.readFileSync(process.env.CUT_STUDIO_EXTERNAL_GRD)];
  const decoded=await p.evaluate(d=>window.CutStudioGRD.parse(Uint8Array.from(d)),data);
  assert.match(decoded.name,/Solid Pink/);assert.equal(decoded.smoothness,4096);
  assert.deepEqual(decoded.colors.map(s=>[s.at,s.value]),[[0,'#ff00ff'],[4096,'#ffff00']]);
  assert.deepEqual(decoded.alphas.map(s=>[s.at,s.value]),[[0,100],[4096,128/255*100]]);
  await upload(process.env.CUT_STUDIO_EXTERNAL_GRD);
  await p.waitForFunction(()=>document.querySelector('#fill-layer-status').textContent.includes('스무딩'));
  assert.ok(await p.$eval('#fill-layer-save',e=>e.disabled));
  console.log('Independent Photoshop GRD: RGB and opacity stops decoded; unrepresentable smoothness rejected without a layer.');
 }
 await upload(valid);
 await p.waitForFunction(()=>document.querySelector('#fill-layer-mode').value==='grd');
 assert.equal((await p.$$('[data-grd-stop-value]')).length,7);
 assert.equal((await p.$$('.tl-clip')).length,0);
 await upload(multi);
 await p.waitForFunction(()=>document.querySelector('#fill-grd-selection').options.length===3);
 assert.ok(await p.$eval('#fill-layer-save',e=>e.disabled));
 assert.ok(await p.$eval('#fill-grd-use',e=>e.disabled));
 if(pinned){
  const colors=await p.$$eval('[data-grd-track=colors] li',rows=>rows.map(e=>e.textContent));
  const alpha=await p.$$eval('[data-grd-track=alphas] li',rows=>rows.map(e=>e.textContent));
  assert.match(colors[0],/^0 \/ 4096 · #ff00ff/);assert.match(colors[1],/^4096 \/ 4096 · #ffff00/);
  assert.match(alpha[1],/^4096 \/ 4096 · 50\.196078%/);
 }
 await p.select('#fill-grd-selection','1');
 assert.match(await p.$eval('[data-grd-track=colors] li',e=>e.textContent),/중간점 25%/);
 assert.ok(await p.$eval('#fill-grd-use',e=>e.disabled));
 await p.select('#fill-grd-selection','2');
 assert.ok(await p.$eval('#fill-layer-save',e=>e.disabled));
 await p.click('#fill-grd-use');
 await p.waitForFunction(()=>document.querySelector('#fill-layer-mode').value==='grd');
 assert.equal((await p.$$('.tl-clip')).length,0);
 assert.equal((await p.$$('[data-grd-stop-value]')).length,7);
 const finish=async()=>{await p.click('#fill-layer-save');await p.waitForFunction(()=>!document.querySelector('#fill-layer-dialog').open);};
 const save=async()=>{
  const response=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');assert.equal((await response).status(),200);await p.waitForFunction(()=>/저장했어요|saved/i.test(document.querySelector('#project-status').textContent));
  return JSON.parse(fs.readFileSync(path.join(c.store,'projects','grd-fixture.cutstudio.json')));
 };
 const exported=await downloadGrd();
 assert.deepEqual(fs.readFileSync(exported),fs.readFileSync(valid)); // Independent binary generator.
 assert.match(await p.$eval('#fill-layer-status',e=>e.textContent),/각도와 전체 불투명도는 포함하지/);
 await upload(exported);
 await p.waitForFunction(()=>document.querySelector('#fill-layer-status').textContent.includes('RGB와 알파 정지점'));
 assert.equal(await p.$eval('[data-grd-stop-value=alphas-1]',e=>e.value),'75');
 await finish();const native=await save();
 assert.deepEqual(native.clips[0].fillDocument.grd,{name:'RGB alpha chart',colors:[{at:0,value:'#0c2ade'},{at:2048,value:'#84668e'},{at:4096,value:'#d4b62a'}],
   alphas:[{at:0,value:100},{at:1024,value:75},{at:3072,value:50},{at:4096,value:100}]});
 await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
 await p.click('.tl-clip');await p.click('#fill-layer-edit');
 assert.equal(await p.$eval('[data-grd-stop-value="alphas-1"]',e=>e.value),'75');await p.click('#fill-layer-close');
 const downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
 await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
 await p.click('#export-frame-png');
 let file;for(let i=0;i<100&&!file;i++){file=fs.readdirSync(downloads).find(n=>n.endsWith('.png'));if(!file)await new Promise(r=>setTimeout(r,100));}
 assert.ok(file);
 const raw=execFileSync(ff,['-v','error','-i',path.join(downloads,file),'-pix_fmt','rgba','-frames:v','1','-f','rawvideo','-'],{maxBuffer:W*H*4+65536});
 const actual=sampleX.map(x=>Array.from(raw.subarray(4*(360*W+x),4*(360*W+x)+4)));check(actual);
 await p.click('#fill-layer-edit');
 await p.$eval('[data-grd-stop-value="alphas-1"]',e=>{e.value='90';e.dispatchEvent(new Event('change',{bubbles:true}));});
 await finish();
 assert.equal((await save()).clips[0].fillDocument.grd.alphas[1].value,90);
 await p.select('#ui-language','en');await p.click('#fill-layer-edit');
 await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:grdDownloads});
 const edited=await downloadGrd(), editedBytes=fs.readFileSync(edited);
 const editable=await p.evaluate(d=>window.CutStudioGRD.toEditable(window.CutStudioGRD.parse(Uint8Array.from(d))),[...editedBytes]);
 assert.equal(editable.alphas[1].value,90);
 const replacement={...project,id:'grd-roundtrip',name:'GRD roundtrip'};
 const preRoundtrip=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(replacement)});
 assert.ok(preRoundtrip.ok);
 await p.click('#fill-layer-close');
 await p.click('#export-frame-png');
 async function waitImage(dir){
  for(let i=0;i<150;i++){
   const p=fs.readdirSync(dir).find(f=>f.endsWith('.png'));
   if(p)return path.join(dir,p);
   await new Promise(r=>setTimeout(r,50));
  }
  throw Error('Missing rendered PNG');
 }
 const trueEdited=await waitImage(grdDownloads);
 const decode=(f)=>execFileSync(ff,['-v','error','-i',f,'-pix_fmt','rgba','-frames:v','1','-f','rawvideo','-'],{maxBuffer:W*H*4+65536});
 const beforeRoundtrip=decode(trueEdited);
 await p.evaluate(()=>localStorage.setItem('cutStudioLast','grd-roundtrip'));await p.reload({waitUntil:'networkidle0'});
 await p.waitForFunction(()=>document.querySelector('#project-name').value==='GRD roundtrip');
 await p.click('#fill-layer-open');await (await p.$('#fill-grd-file')).uploadFile(edited);
 await p.waitForFunction(()=>document.querySelector('#fill-layer-mode').value==='grd');
 assert.equal(await p.$eval('[data-grd-stop-value=alphas-1]',e=>e.value),'90');
 await finish();
 const regen=path.join(c.store,'regen');fs.mkdirSync(regen);
 await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:regen});
 await p.click('#export-frame-png');
 assert.deepEqual(decode(await waitImage(regen)),beforeRoundtrip);
 await p.click('#fill-layer-edit');
 assert.match(await p.$eval('#fill-grd-stops legend',n=>n.textContent),/Color stops/);
 await p.click('#fill-layer-close');await p.click('#fill-layer-open');
 const second=path.join(root,'Second.grd');fs.writeFileSync(second,collection(member(0,'둘째 RGB',50,37)));
 await (await p.$('#fill-grd-file')).uploadFile(second);
 await p.waitForFunction(()=>document.querySelector('#fill-layer-mode').value==='grd');
 await p.$eval('[data-grd-stop-value=alphas-1]',e=>{e.value='38';e.dispatchEvent(new Event('change',{bubbles:true}));});
 await finish();
 await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
 const collectionSave=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.ok());
 await p.click('#project-save');
 const applied=(await (await collectionSave).json()).project.clips;
 assert.equal(applied.length,2);
 await p.click('#fill-layer-open');
 await p.waitForSelector('#fill-grd-collection-export',{visible:true});
 assert.match(await p.$eval('#fill-grd-collection-export',e=>e.textContent),/\(2\)/);
 const outDir=path.join(c.store,'collection-export');fs.mkdirSync(outDir);
 await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:outDir});
 await p.click('#fill-grd-collection-export');
 const packFile=path.join(outDir,'cut-studio-gradient-collection.grd');
 for(let i=0;i<150&&!fs.existsSync(packFile);i++)await new Promise(r=>setTimeout(r,50));
 assert.ok(fs.existsSync(packFile));
 const expected=collection(...applied.map(clip=>member(0,clip.fillDocument.grd.name,50,clip.fillDocument.grd.alphas[1].value)));
 assert.deepEqual(fs.readFileSync(packFile),expected);
 assert.match(await p.$eval('#fill-layer-status',e=>e.textContent),/Unapplied edits|편집 중인 초안/);
 await (await p.$('#fill-grd-file')).uploadFile(packFile);
 await p.waitForFunction(()=>document.querySelector('#fill-grd-selection').options.length===2);
 for(let i=0;i<applied.length;i++){
  await p.select('#fill-grd-selection',String(i));
  await p.click('#fill-grd-use');
  assert.equal(Number(await p.$eval('[data-grd-stop-value=alphas-1]',e=>e.value)),applied[i].fillDocument.grd.alphas[1].value);
 }
 const limitRefused=await p.evaluate(d=>{
  try{window.CutStudioGRD.encodeCollection(Array(20).fill(d));return false;}catch(e){return e.message==='GRD_UNSUPPORTED';}
 },applied[0].fillDocument.grd);
 assert.equal(limitRefused,true);
 await p.click('#fill-layer-close');
 assert.deepEqual(c.errors,[]);
 console.log('PST-08 collection PASS: actual downloadable PNG five stops, maximum RGB delta 2 and alpha delta 1; native independent stop edit/reopen, unsupported inputs rejected.',actual);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
