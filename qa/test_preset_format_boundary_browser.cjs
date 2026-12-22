const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const body=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a68cAAAAASUVORK5CYII=','base64');
  async function post(route,data,filename){
   const response=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},body:filename?data:JSON.stringify(data)});
   assert.ok(response.ok,await response.clone().text());return response.json();
  }
  const {asset}=await post('api/assets',body,'sample.png');
  await post('api/save',{version:1,id:'preset-boundary',name:'preset-boundary',width:1280,height:720,fps:30,
   tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],clips:[{id:'clip',kind:'image',assetId:asset.id,trackId:'v',start:0,duration:1,effects:[{type:'posterize',enabled:true,levels:6}]}]});
  const project=path.join(c.store,'projects','preset-boundary.cutstudio.json'), original=fs.readFileSync(project);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(()=>localStorage.setItem('cutStudioLast','preset-boundary'));await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='preset-boundary'&&document.querySelector('.tl-clip'));
  await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');
  await p.waitForSelector('#preset-export');
  assert.match(await p.$eval('#preset-export',n=>n.textContent),/컷 스튜디오 JSON/);
  assert.match(await p.$eval('#preset-format-hint',n=>n.textContent),/\.cutpreset\.json.*\.prfpset.*읽기 전용/);
  await p.select('#ui-language','en');
  assert.match(await p.$eval('#preset-export',n=>n.textContent),/Save Cut Studio JSON/);
  assert.match(await p.$eval('#preset-format-hint',n=>n.textContent),/only be inspected/);
  const downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  await p.type('#preset-title','Roundtrip control');
  await p.$eval('#preset-export',n=>n.focus());await p.keyboard.press('Enter');
  const exported=path.join(downloads,'Roundtrip control.cutpreset.json');
  for(let i=0;i<100&&!fs.existsSync(exported);i++)await new Promise(r=>setTimeout(r,60));
  assert.deepEqual(fs.readdirSync(downloads),['Roundtrip control.cutpreset.json']);
  const native=JSON.parse(fs.readFileSync(exported));
  assert.equal(native.schema,'cut-studio.visual-preset');assert.equal(native.version,1);
  assert.deepEqual(native.settings.effects,[{type:'posterize',enabled:true,levels:6}]);
  const adobe=path.join(c.store,'not-for-native-import.prfpset');fs.writeFileSync(adobe,'PremiereData sample label only');
  const requests=[];p.on('request',r=>requests.push(r.url()));
  await (await p.$('#preset-file')).uploadFile(adobe);
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('Use Inspect PRFPSET'));
  assert.deepEqual(requests,[]);
  assert.deepEqual(fs.readFileSync(project),original);assert.deepEqual(c.errors,[]);
  console.log('Native-only visual preset download and Adobe wrong-picker guard (no mutation/request) verified in KR/EN');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
