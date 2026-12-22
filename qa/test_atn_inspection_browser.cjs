const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',W=720;
const bytes=Buffer.from,cat=Buffer.concat,u=(n,...v)=>{const b=Buffer.alloc(n*v.length);v.forEach((x,i)=>b.writeUIntBE(x,i*n,n));return b;};
const ascii=s=>cat([u(4,s.length),bytes(s)]);
const id=s=>cat([u(4,s.length===4?0:s.length),bytes(s)]);
const text=s=>cat([u(4,s.length+1),bytes(s+'\0','utf16le').swap16()]);
const alias=bytes('file:///sample/private/location');
const payload=cat([text(''),id('null'),u(4,1),id('In  '),bytes('alis'),u(4,alias.length),alias]);
const step=(event,label,active,dialog,descriptor=[])=>cat([bytes([0,active,dialog,0]),bytes('TEXT'),ascii(event),ascii(label),
 u(4,descriptor.length?0xffffffff:0),...descriptor]);
const data=cat([u(4,16),text('Exact action names'),bytes([1]),u(4,1),
 u(2,0),bytes([0,0]),u(2,0),text('Photo label'),bytes([0]),u(4,3),
 step('posterize','Posterize',1,0),step('open','Open example file',1,1,[payload]),step('url','<b>Open example URL</b>',0,0)]);
(async()=>{
 const c=await launch(),p=c.page;
 try{
 const sample=path.join(c.store,'safety.atn'),bad=path.join(c.store,'truncated.atn'),unsupported=path.join(c.store,'v12.atn');
 fs.writeFileSync(sample,data);fs.writeFileSync(bad,data.subarray(0,data.length-1));
 const other=Buffer.from(data);other.writeUInt32BE(12);fs.writeFileSync(unsupported,other);
 const image=path.join(c.store,'plate.png');
 execFileSync(ff,['-v','error','-f','lavfi','-i','color=red:s=64x64','-frames:v','1','-threads','1',image]);
 const post=async(route,d,filename)=>{
  const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},body:filename?d:JSON.stringify(d)});
  return {status:r.status,d:await r.json()};
 };
 const a=await post('api/assets',fs.readFileSync(image),'plate.png');assert.equal(a.status,201);
 const id='atn-audit-fixture';
 const saved=await post('api/save',{version:1,id,name:'ATN safety fixture',width:W,height:W,fps:24,
  tracks:[{id:'t',name:'Visual',type:'visual'}],assets:[a.d.asset],
  clips:[{id:'r',trackId:'t',kind:'image',assetId:a.d.asset.id,start:0,duration:1}],exportRange:{in:0,out:.5}});
 assert.ok(saved.status<300);await p.goto(c.info,{waitUntil:'networkidle0'});
 await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
 const file=path.join(c.store,'projects',id+'.cutstudio.json');
 const save=async()=>{await p.click('#project-save');await p.waitForFunction(()=>/저장했어요|saved/i.test(document.querySelector('#project-status').textContent));return fs.readFileSync(file);};
 const before=await save();
 const px=()=>p.$eval('#viewer-canvas',n=>[...n.getContext('2d').getImageData(360,360,1,1).data]);
 const red=await px();assert.ok(red[0]>240&&red[1]<5);
 await p.click('#atn-open');
 const upload=async file=>{await (await p.$('#atn-file')).uploadFile(file);};
 await upload(sample);await p.waitForSelector('#atn-report details');
 const contents=()=>p.$eval('#atn-report',n=>n.textContent);
 assert.match(await p.$eval('#atn-status',n=>n.textContent),/액션 1개, 단계 3개/);
 assert.match(await contents(),/Posterize.*Open example file.*<b>Open example URL<\/b>/);
 assert.doesNotMatch(await contents(),/sample\/private/);
 assert.equal(await p.$('#atn-report b'),null);
 assert.equal(await p.$$('#atn-dialog button').then(b=>b.length),1); // Close only.
 if(process.env.CUT_STUDIO_EXTERNAL_ATN){
  await upload(process.env.CUT_STUDIO_EXTERNAL_ATN);
  await p.waitForFunction(()=>document.querySelector('#atn-status').textContent.includes('13개'));
  const actions=await p.$$eval('#atn-report details summary',xs=>xs.map(e=>e.textContent));
  assert.deepEqual(actions,['Cross Process 1 (Dark) (4)','Cross Process 2 (9)']);
  assert.match(await contents(),/Unsharp Mask/);
  console.log('Independent ATN: two Photoshop actions, all 13 steps displayed and inert.');
 }
 await upload(bad);await p.waitForFunction(()=>document.querySelector('#atn-status').textContent.includes('일부'));
 assert.equal(await p.$('#atn-report details'),null);
 await upload(unsupported);await p.waitForFunction(()=>document.querySelector('#atn-status').textContent.includes('v16'));
 assert.equal(await p.$('#atn-report details'),null);
 await p.click('#atn-close');
 assert.deepEqual(await save(),before);assert.deepEqual(await px(),red);
 const downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
 await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
 await p.click('#export-frame-png');
 let name;for(let i=0;i<100&&!name;i++){name=fs.readdirSync(downloads).find(n=>n.endsWith('.png'));if(!name)await new Promise(r=>setTimeout(r,100));}
 assert.ok(name);
 const img=execFileSync(ff,['-v','error','-i',path.join(downloads,name),'-pix_fmt','rgba','-frames:v','1','-f','rawvideo','-'],{maxBuffer:W*W*4+65536});
 assert.deepEqual([...img.subarray(4*(360*W+360),4*(360*W+360)+4)],red);
 await p.select('#ui-language','en');await p.click('#atn-open');await upload(sample);
 await p.waitForFunction(()=>document.querySelector('#atn-status').textContent.includes('Read-only'));
 assert.match(await p.$eval('#atn-heading',n=>n.textContent),/Inspect Photoshop ATN/);
 assert.deepEqual(c.errors,[]);
 console.log('PST-07 partial: actual Mac Chrome inspection reports descriptor events, no file/URL dispatch or native mutations; malformed/version errors and literal DOM output verified.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
