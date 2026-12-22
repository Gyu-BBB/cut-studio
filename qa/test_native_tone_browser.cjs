// CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_native_tone_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3';
const raw=Buffer.from([255,0,0,255,0,255,0,128,0,0,255,0,201,51,99,240]);
const mono=Buffer.from([54,54,54,255,182,182,182,128,18,18,18,0,86,86,86,240]);
(async()=>{
 const c=await launch(),p=c.page;
 await p.setViewport({width:1420,height:940});
 try{
  const source=execFileSync(py,['-B','-c','import sys,native_tone as m;sys.stdout.buffer.write(m.encode(2,2,b"\\0",sys.stdin.buffer.read()))'],
    {cwd:path.resolve(__dirname,'..'),input:raw});
  const incompatible=execFileSync(py,['-B','-c','import sys,native_tone as m;x=sys.stdin.buffer.read();sys.stdout.buffer.write(x[:33]+m._chunk(b"gAMA",b"\\x00\\x01\\x86\\xa0")+x[33:])'],
    {cwd:path.resolve(__dirname,'..'),input:source});
  const send=async(route,value,name)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
    body:name?value:JSON.stringify(value)});
   return {status:r.status,data:await r.json()};
  };
  const asset=async (bytes,name)=>{
   const r=await send('api/assets',bytes,name);assert.equal(r.status,201,JSON.stringify(r));return r.data.asset;
  };
  const a=await asset(source,'Tone-source.png'), bad=await asset(incompatible,'Unsupported-color.png');
  const project={version:1,id:'native-tone-demo',name:'Native Tone Demo',width:1280,height:720,fps:30,
    tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[a,bad],clips:[]};
  assert.ok((await send('api/save',project)).status<300);
  const projectFile=path.join(c.store,'projects',project.id+'.cutstudio.json'), originalProject=fs.readFileSync(projectFile);
  const media=()=>fs.readdirSync(path.join(c.store,'media')).sort(), originalMedia=media();
  for(const invalid of [{assetId:bad.id,mode:'mono'},{assetId:a.id,mode:'external'},{assetId:a.id,mode:'mono',command:'unused'},{assetId:'../x.png',mode:'mono'}]){
   const rejected=await send('api/native-tone-copy',invalid);assert.equal(rejected.status,422,JSON.stringify(rejected));
   assert.deepEqual(media(),originalMedia);assert.deepEqual(fs.readFileSync(projectFile),originalProject);
  }
  const response=await fetch(c.info+'api/native-tone-copy',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({assetId:a.id,mode:'mono'})});assert.equal(response.status,403);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),project.id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.asset-card');
  const create=async mode=>{
   await p.$eval('[data-asset-id="'+a.id+'"] .asset-info',e=>e.click());
   await p.waitForSelector('#source-overlay[open]',{timeout:2000}).catch(e=>{throw Error(JSON.stringify(c.errors),{cause:e});});
   assert.equal(await p.$eval('#native-tone-section',e=>e.hidden),false,JSON.stringify({
    errors:c.errors,source:await p.$eval('#source-name',e=>e.textContent),asset:a,
    effectClient:await p.evaluate(()=>typeof window.CutStudioColorProof)
   }));
   await p.$eval('#native-tone-section summary',e=>e.click());await p.select('#native-tone-mode',mode);
   const [request]=await Promise.all([p.waitForResponse(r=>new URL(r.url()).pathname==='/api/native-tone-copy'),p.click('#native-tone-create')]);
   const answer=await request.json();
   assert.equal(request.status(),201,JSON.stringify(answer));
   await p.waitForFunction(()=>!document.querySelector('#native-tone-create').disabled,{timeout:2000});
   assert.match(await p.$eval('#native-tone-status',e=>e.textContent),/새 미디어를 추가|Added a new media item/,JSON.stringify(c.errors));
   await p.$eval('#source-close',e=>e.click());
   await p.waitForFunction(()=>!document.querySelector('#source-overlay').open&&document.querySelector('#native-tone-section').hidden,{timeout:3000});
   return answer.asset;
  };
  const n=await create('neutral'), m=await create('mono');
  assert.notEqual(n.id,a.id);assert.notEqual(m.id,a.id);assert.notEqual(n.id,m.id);
  assert.equal(m.width,2);assert.equal(m.height,2);
  const mediaBytes=async x=>Buffer.from(await (await fetch(c.info.slice(0,-1)+x.url)).arrayBuffer());
  const decode=bytes=>execFileSync(ff,['-v','error','-i','-','-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{input:bytes});
  assert.deepEqual(decode(await mediaBytes(n)),raw);assert.deepEqual(decode(await mediaBytes(m)),mono);
  assert.deepEqual(await mediaBytes(a),source);
  assert.ok((await mediaBytes(m)).includes(Buffer.from('sRGB')));
  assert.equal(media().length,originalMedia.length+4);
  assert.deepEqual(fs.readFileSync(projectFile),originalProject);
  const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await saved;await p.reload({waitUntil:'networkidle0'});
  await p.waitForSelector('[data-asset-id="'+m.id+'"]');
  await p.$eval('[data-asset-id="'+m.id+'"] .asset-add',e=>e.click());
  await p.waitForSelector('.tl-clip',{timeout:3000}).catch(e=>{throw Error(JSON.stringify({errors:c.errors,status:null}),{cause:e});});
  assert.deepEqual(c.errors,[]);
  console.log('PLG-04 native tone: actual Mac Chrome new editable neutral/mono media, all decoded RGBA exact, source unchanged, explicit project save/reopen and timeline insertion; unsupported structure/commands denied.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
