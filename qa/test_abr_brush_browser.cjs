const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const crypto=require('node:crypto');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', W=720,H=720;
const b=Buffer.from,cat=Buffer.concat,u=(n,...v)=>{const a=Buffer.alloc(n*v.length);v.forEach((v,i)=>a.writeUIntBE(v,n*i,n));return a;};
const str=s=>cat([u(4,s.length+1),b(s+'\0','utf16le').swap16()]);
const id=s=>cat([u(4,s.length===4?0:s.length),b(s)]);
const d=n=>{const sum=Buffer.alloc(8);sum.writeDoubleBE(n);return sum;};
const f=(k,t,v)=>cat([id(k),b(t),v]),obj=(c,...xs)=>cat([str(''),id(c),u(4,xs.length),...xs]);
const unit=(k,u,n)=>f(k,'UntF',cat([b(u),d(n)]));
const txt=(k,v)=>f(k,'TEXT',str(v)),bool=(k,v)=>f(k,'bool',b([v?1:0]));
const chunk=(t,x)=>cat([b('8BIM'+t),u(4,x.length),x]);
const guid='12345678-90ab-cdef-0123-123456789abc';
const alpha=(x,y)=>y<2||y>5?0:x>=5&&x<=10?255:x>=3&&x<=12?128:0;
const mask=Buffer.from(Array.from({length:128},(_,i)=>alpha(i%16,Math.floor(i/16))));
function fixture(dynamic){
 const payload=cat([b([guid.length]),b(guid),Buffer.alloc(264),u(4,0,0,8,16),u(2,8),b([0]),mask]);
 const sample=cat([u(4,payload.length),payload,Buffer.alloc((4-payload.length%4)%4)]);
 const shape=obj('sampledBrush',txt('Nm  ','Known bitmap'),txt('sampledData',guid),unit('Dmtr','#Pxl',16),unit('Angl','#Ang',0),
   unit('Rndn','#Prc',100),unit('Spcn','#Prc',100),bool('Intr',true),bool('flipX',false),bool('flipY',false));
 const preset=obj('brushPreset',txt('Nm  ','Known bitmap'),f('Brsh','Objc',shape),bool('useTipDynamics',dynamic));
 return cat([u(2,6,2),chunk('samp',sample),chunk('desc',cat([u(4,16),obj('null',f('Brsh','VlLs',cat([u(4,1),b('Objc'),preset])))]))]);
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
 const base=path.join(c.store,'valid.abr'),bad=path.join(c.store,'invalid.abr'),dynamic=path.join(c.store,'dynamic.abr');
 fs.writeFileSync(base,fixture(false));fs.writeFileSync(bad,fixture(false).subarray(0,22));fs.writeFileSync(dynamic,fixture(true));
 const project={version:1,id:'abr-fixture',name:'ABR tips',width:W,height:H,fps:24,
  tracks:[{id:'t',name:'Visual',type:'visual'}],assets:[],clips:[]};
 const res=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(project)});
 assert.ok(res.ok,await res.text());await p.goto(c.info,{waitUntil:'networkidle0'});
 await p.evaluate(()=>localStorage.setItem('cutStudioLast','abr-fixture'));await p.reload({waitUntil:'networkidle0'});
 await p.click('#paint-layer');
 const box=()=>p.$eval('#paint-ink',n=>{const r=n.getBoundingClientRect();return {x:r.left,y:r.top,width:r.width,height:r.height};});
 const local=(g,x,y)=>[g.x+x*g.width/W,g.y+y*g.height/H];
 const click=async(x,y)=>{const g=await box();await p.mouse.click(...local(g,x,y));};
 const line=async(x,y,x2)=>{const g=await box();await p.mouse.move(...local(g,x,y));await p.mouse.down();await p.mouse.move(...local(g,x2,y),{steps:8});await p.mouse.up();};
 const upload=async(file)=>{await (await p.$('#paint-abr-file')).uploadFile(file);};
 const accept=async(file)=>{
  await upload(file);await p.waitForFunction(()=>!document.querySelector('#paint-abr-apply').disabled);
  await p.click('#paint-abr-apply');
 };
 const settings=()=>p.evaluate(()=>['paint-size','paint-spacing'].map(id=>document.getElementById(id).valueAsNumber));
 const expectedStrokes=[];
 if(process.env.CUT_STUDIO_EXTERNAL_ABR){
  await accept(process.env.CUT_STUDIO_EXTERNAL_ABR);
  assert.deepEqual(await settings(),[78,10]);
  assert.match(await p.$eval('#paint-abr-status',e=>e.textContent),/Individual Tree 001/);
  await click(170.5,170);
  expectedStrokes.push({size:78,spacing:.1,w:55,h:78,
    digest:'1d4c26c81340cf38141237861186791db5c12352aea123d40c989a137cb6e5a7'});
 }
 await accept(base);assert.deepEqual(await settings(),[16,100]);
 const initialCount=(await p.$$('#paint-strokes li')).length;
 for(const x of [bad,process.env.CUT_STUDIO_EXTERNAL_DYNAMIC_ABR||dynamic]){
  await upload(x);await p.waitForFunction(()=>/브러시가 없어요/.test(document.querySelector('#paint-abr-status').textContent));
  assert.ok(await p.$eval('#paint-abr-apply',e=>e.disabled));
  assert.deepEqual(await settings(),[16,100]);
  assert.equal((await p.$$('#paint-strokes li')).length,initialCount);
 }
 await p.$eval('#paint-color',n=>{n.value='#ffffff';});
 await line(300,280,367);
 await p.$eval('#paint-size',n=>{n.value='32';});
 await line(300,390,429);
 expectedStrokes.push(...[16,32].map(size=>({size,spacing:1,w:16,h:8,digest:crypto.createHash('sha256').update(mask).digest('hex')})));
 const inspect=()=>p.$eval('#paint-ink',n=>{
  const g=n.getContext('2d'), row=(x,y)=>g.getImageData(x,y,1,1).data[3];
  return [row(300,280),row(296,280),row(308,280),row(316,280),row(324,280),row(348,280),
          row(300,390),row(292,390),row(316,390),row(332,390),row(348,390),row(396,390)];
 });
 const original=await inspect();
 assert.deepEqual(original,[255,128,0,255,0,255,255,128,0,255,0,255]);
 await p.click('#paint-add');await p.waitForFunction(()=>!document.querySelector('#paint-dialog').open);
 await p.click('#project-save');await p.waitForFunction(()=>/저장했어요|saved/i.test(document.querySelector('#project-status').textContent));
 const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects','abr-fixture.cutstudio.json')));
 const rows=saved.clips[0].brushDocument.strokes;
 assert.deepEqual(rows.map(r=>({size:r.width,spacing:r.tip.spacing,w:r.tip.bitmap.width,h:r.tip.bitmap.height,
  digest:crypto.createHash('sha256').update(Buffer.from(r.tip.bitmap.alpha,'base64')).digest('hex')})),expectedStrokes);
 await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
 await p.click('.tl-clip');await p.click('#paint-edit');assert.deepEqual(await inspect(),original);
 await p.click('.paint-edit-stroke-tip[data-index="0"]');
 assert.equal(await p.$eval('#paint-saved-hardness',e=>e.disabled),true);
 assert.equal(await p.$eval('#paint-saved-texture',e=>e.disabled),true);
 assert.equal(await p.$eval('#paint-saved-spacing',e=>e.valueAsNumber),Math.round(rows[0].tip.spacing*100));
 assert.equal(await p.$eval('#paint-saved-tip-note',e=>e.hidden),false);
 assert.deepEqual(await inspect(),original);await p.click('#paint-close');
 const downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
 await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
 await p.click('#export-frame-png');
 let file;for(let i=0;i<100&&!file;i++){file=fs.readdirSync(downloads).find(n=>n.endsWith('.png'));if(!file)await new Promise(r=>setTimeout(r,100));}
 assert.ok(file);
 const raw=execFileSync(ff,['-v','error','-i',path.join(downloads,file),'-pix_fmt','rgba','-frames:v','1','-f','rawvideo','-'],{maxBuffer:W*H*4+65536});
 const probe=[[300,280],[296,280],[308,280],[316,280],[324,280],[348,280],[300,390],[292,390],[316,390],[332,390],[348,390],[396,390]];
 assert.deepEqual(probe.map(([x,y])=>raw[4*(W*y+x)+3]),original);
 if(process.env.CUT_STUDIO_EXTERNAL_ABR){
  const r=rows[0], [x,y]=r.points[0], bmp=r.tip.bitmap, expected=Buffer.from(bmp.alpha,'base64');
  let painted=0, reviewed=0,miss=0;
  for(let i=0;i<bmp.height;i++)for(let j=0;j<bmp.width;j++){
   const px=Math.floor(x-bmp.width/2+j+.0001),py=Math.floor(y-bmp.height/2+i+.0001);
   const got=raw[4*(py*W+px)+3], want=expected[i*bmp.width+j];
   if(want>0)painted++;
   if(Math.abs(got-want)>1)miss++;
   reviewed++;
  }
  assert.ok(painted>100&&miss/reviewed<.03,JSON.stringify({painted,miss,reviewed,x,y}));
  console.log('Licensed CC0 ABR stamp alpha:',{painted,miss,reviewed});
 }
 assert.deepEqual(c.errors,[]);
 console.log('PST-06 PASS: real Chrome and actual downloadable PNG show 16px/32px stamps at spacing 16px/32px with exact interior alpha; rejected metadata did not mutate active tip; native replay exact.',original);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
