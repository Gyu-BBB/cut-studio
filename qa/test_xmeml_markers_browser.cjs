const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const source=path.join(c.store,'red-blue.mp4');
  cp.execFileSync(ff,['-v','error','-f','lavfi','-i','color=red:s=1280x720:r=30:d=0.4','-f','lavfi','-i','color=blue:s=1280x720:r=30:d=0.8',
    '-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0','-c:v','libx264','-threads','1','-pix_fmt','yuv420p',source]);
  const post=(route,data,file)=>fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?data:JSON.stringify(data)});
  const media=await post('api/assets',fs.readFileSync(source),'red-blue.mp4');assert.ok(media.ok);
  const {asset}=await media.json();
  const ids=[['m0','첫 프레임',0],['m4','파랑 & 씬',4],['m13','끝 부근',13]];
  const id='xmeml-marker-proof';
  const doc={version:1,id,name:id,fps:30,width:1280,height:720,assets:[asset],tracks:[{id:'v',name:'Visual',type:'visual'}],
    clips:[{id:'blue',kind:'video',trackId:'v',assetId:asset.id,start:0,duration:15/30,sourceIn:12/30}],
    markers:ids.map(([id,name,f])=>({id,name,time:f/30}))};
  const seeded=await post('api/save',doc);assert.ok(seeded.ok,await seeded.clone().text());
  const original=path.join(c.store,'projects',id+'.cutstudio.json'),bytes=fs.readFileSync(original);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
  const session=await p.createCDPSession();
  const downloads=fs.mkdtempSync(path.join(c.store,'xml-export-'));
  await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  const preExport=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/exchange/export');
  await p.click('#exchange-menu summary');
  await p.$$eval('#exchange-menu button',entries=>{
    const button=entries.find(b=>b.textContent==='컷·제목·마커 XML 내보내기');
    if(!button)throw Error('Missing named FCP7 export');
    button.click();
  });
  const ex=await preExport;assert.ok(ex.ok());assert.deepEqual((await ex.json()).omittedItems,{});
  async function wait(ext){
   for(let i=0;i<120;i++){
    const n=fs.readdirSync(downloads).find(f=>f.endsWith(ext));
    if(n)return path.join(downloads,n);
    await sleep(50);
   }
   throw Error('No '+ext+' download');
  }
  const xml=await wait('.xml');
  const independent=JSON.parse(cp.execFileSync('python3',['-B','-c',
    'import sys, json,xml.etree.ElementTree as E; s=E.parse(sys.argv[1]).getroot().find("sequence"); print(json.dumps([(n.findtext("name"),int(n.findtext("in")),int(n.findtext("out"))) for n in s.findall("marker")]))',xml],{encoding:'utf8'}));
  assert.deepEqual(independent,ids.map(([,n,f])=>[n,f,-1]));
  let incoming=fs.readFileSync(xml,'utf8').replace('<xmeml version="5">','<xmeml version="4">')
    .replace('</marker>','<comment>Not transferred</comment></marker>')
    .replace('</sequence>','<marker><name>Unsupported range</name><in>5</in><out>7</out></marker></sequence>')
    .replace('</clipitem>','<marker><name>Source note</name><in>12</in><out>-1</out></marker></clipitem>');
  incoming=incoming.replace(/<pathurl>[^<]+<\/pathurl>/,'<pathurl>https://never-contact.invalid/red-blue.mp4</pathurl>');
  const foreign=path.join(downloads,'independent-v4.xml');fs.writeFileSync(foreign,incoming);
  const confirm=new Promise(resolve=>p.once('dialog',d=>resolve(d.message())));
  const imported=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.ok());
  await (await p.$('#exchange-menu input[accept=".xml,text/xml,application/xml"]')).uploadFile(foreign);
  const notice=await confirm;
  assert.match(notice,/가져오지 않는 항목/);assert.match(notice,/마커 색상·설명: 1/);assert.match(notice,/위치의 시퀀스 마커: 1/);assert.match(notice,/클립·소스에 붙은 마커: 1/);
  const saved=(await (await imported).json()).project;
  assert.notEqual(saved.id,id);
  assert.deepEqual(saved.markers.map(m=>[m.name,Math.round(m.time*30)]),ids.map(([,n,f])=>[n,f]));
  assert.deepEqual(saved.clips.map(q=>[q.start,q.duration,q.sourceIn]),[[0,.5,.4]]);
  assert.deepEqual(fs.readFileSync(original),bytes);
  await p.reload({waitUntil:'networkidle0'});
  await p.click('#sequence-marks');
  await p.waitForFunction(()=>document.querySelectorAll('[data-marker-id]').length===3);
  assert.deepEqual(await p.$$eval('#marks-list input',entries=>entries.map(e=>e.value)),ids.map(([,n])=>n));
  await p.click('#marks-close');
  await p.click('#export-frame-png');const preview=await wait('.png');
  const raw=cp.execFileSync(ff,['-v','error','-i',preview,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
  const [r,g,b,a]=[...raw.subarray(4*(360*1280+640),4*(360*1280+640)+4)];
  assert.ok(r<20&&g<20&&b>230&&a===255);
  assert.deepEqual(c.errors,[]);
  console.log('XMEML point markers at exact native frames with named UTF-8, disclosed lossy types, actual preserved source trim and rendered blue PNG.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
