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
const at=n=>field('Lctn','long',u(4,n)), mid=field('Mdpn','long',u(4,50));
const color=(stop,r,g,b)=>obj('Clrt',field('Type','enum',en('Clry','UsrS')),at(stop),mid,
  field('Clr ','Objc',obj('RGBC',field('Rd  ','doub',dbl(r)),field('Grn ','doub',dbl(g)),field('Bl  ','doub',dbl(b)))));
const alpha=(stop,a)=>obj('TrnS',at(stop),mid,field('Opct','UntF',cat([bytes('#Prc'),dbl(a)])));
function fixture(smooth=0){
 const g=obj('Grdn',field('Nm  ','TEXT',str('RGB alpha chart')),field('GrdF','enum',en('GrdF','CstS')),
   field('Intr','doub',dbl(smooth)),field('Clrs','VlLs',list(color(0,12,42,222),color(2048,132,102,142),color(4096,212,182,42))),
   field('Trns','VlLs',list(alpha(0,100),alpha(1024,75),alpha(3072,50),alpha(4096,100))));
 return cat([bytes('8BGR'),u(2,5),u(4,16),obj('null',field('GrdL','VlLs',list(obj('Grdn',field('Grad','Objc',g)))))]);
}
const sampleX=[0,180,360,539,719], table=[[12,42,222,255],[72,72,182,191],[132,102,142,159],[172,142,92,128],[212,182,42,255]];
const check=p=>p.forEach((row,i)=>row.forEach((v,j)=>assert.ok(Math.abs(v-table[i][j])<=(j===3?1:2),JSON.stringify({i,j,v,expected:table[i][j],row}))));
(async()=>{
 const c=await launch(),p=c.page;
 try{
 const root=path.join(c.store,'fixtures');fs.mkdirSync(root);
 const valid=path.join(root,'RGBalpha.grd'),bad=path.join(root,'Unsupported.grd'),short=path.join(root,'Truncated.grd');
 fs.writeFileSync(valid,fixture());fs.writeFileSync(bad,fixture(4096));fs.writeFileSync(short,fixture().subarray(0,34));
 const project={version:1,id:'grd-fixture',name:'Gradient test',width:W,height:H,fps:24,
   tracks:[{id:'t',name:'Visual',type:'visual'}],assets:[],clips:[]};
 const res=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(project)});
 assert.ok(res.ok,await res.text());await p.goto(c.info,{waitUntil:'networkidle0'});
 await p.evaluate(()=>localStorage.setItem('cutStudioLast','grd-fixture'));await p.reload({waitUntil:'networkidle0'});
 await p.click('#fill-layer-open');
 const input=await p.$('#fill-grd-file'), upload=file=>input.uploadFile(file);
 for(const f of [short,bad]){
  await upload(f);
  await p.waitForFunction(()=>document.querySelector('#fill-layer-status').textContent.includes('지원'));
  assert.ok(await p.$eval('#fill-layer-save',e=>e.disabled));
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
 const finish=async()=>{await p.click('#fill-layer-save');await p.waitForFunction(()=>!document.querySelector('#fill-layer-dialog').open);};
 const save=async()=>{
  await p.click('#project-save');await p.waitForFunction(()=>/저장했어요|saved/i.test(document.querySelector('#project-status').textContent));
  return JSON.parse(fs.readFileSync(path.join(c.store,'projects','grd-fixture.cutstudio.json')));
 };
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
 assert.match(await p.$eval('#fill-grd-stops legend',n=>n.textContent),/Color stops/);
 assert.deepEqual(c.errors,[]);
 console.log('PST-08 PASS: actual downloadable PNG five stops, maximum RGB delta 2 and alpha delta 1; native independent stop edit/reopen, unsupported inputs rejected.',actual);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
