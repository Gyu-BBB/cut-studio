// Mac: CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_preset_batch_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const {execFileSync}=require('node:child_process');
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const img=path.join(c.store,'fixture.png');
  execFileSync(process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',['-v','error','-f','lavfi','-i','color=red:s=16x16','-frames:v','1','-threads','1',img]);
  const post=async(route,body,file)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const {asset}=await post('api/assets',fs.readFileSync(img),'fixture.png');
  const clip={id:'clip',kind:'image',trackId:'v',assetId:asset.id,start:0,duration:.5,effects:[]};
  const doc={version:1,id:'batch-test',name:'batch-test',width:1280,height:720,fps:30,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],clips:[clip]};
  await post('api/save',doc);
  const project=path.join(c.store,'projects','batch-test.cutstudio.json'), original=fs.readFileSync(project);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(()=>localStorage.setItem('cutStudioLast','batch-test'));
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForSelector('.tl-clip');await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');
  await p.waitForSelector('#preset-inspect');
  const {preset}=await post('api/preset/export',{name:'같은 이름',clip});
  const cube='LUT_3D_SIZE 2\n0 0 0\n1 0 0\n0 1 0\n1 1 0\n0 0 1\n1 0 1\n0 1 1\n1 1 1\n';
  const entries=[preset,{...preset,version:42},{...preset,lut:{name:'Identity',cube}},{...preset,lut:{name:'Missing',cube:''}},'{'];
  const files=entries.map((x,i)=>{const f=path.join(c.store,i+'.cutpreset.json');fs.writeFileSync(f,typeof x==='string'?x:JSON.stringify(x));return f;});
  const calls=[];
  p.on('request',r=>{if(new URL(r.url()).pathname.startsWith('/api/preset/'))calls.push(new URL(r.url()).pathname);});
  const upload=async f=>(await p.$('#preset-inspect-files')).uploadFile(...f);
  await upload(files);
  await p.waitForFunction(()=>document.querySelector('#preset-inspect-report [role=status]')?.textContent.includes('2개 사용 가능 / 3개 검사 실패'));
  const result=await p.$$eval('#preset-inspect-report li',rows=>rows.map(x=>({result:x.dataset.result,detail:x.textContent})));
  assert.deepEqual(result.map(x=>x.result),['valid','invalid','valid','invalid','invalid']);
  assert.match(result[0].detail,/0\.cutpreset\.json: 같은 이름 · 형식 버전 1/);
  assert.match(result[1].detail,/1\.cutpreset\.json: 형식 버전 42/);
  assert.match(result[2].detail,/2\.cutpreset\.json: 같은 이름.+LUT 포함/);
  assert.equal(calls.length,3);
  assert.ok(calls.every(x=>x==='/api/preset/check'));
  assert.deepEqual(fs.readFileSync(project),original);
  const luts=path.join(c.store,'luts');assert.deepEqual(fs.existsSync(luts)?fs.readdirSync(luts):[],[]);
  assert.equal(await p.evaluate(()=>localStorage.getItem('cut-studio-visual-preset-library-v1')),null);
  const over=Array.from({length:11},(_,i)=>{const f=path.join(c.store,'test-'+i+'.json');fs.writeFileSync(f,'{}');return f;});
  await upload(over);await p.waitForFunction(()=>document.querySelector('#preset-inspect-report [role=status]').textContent.includes('최대 10개'));
  assert.equal(calls.length,3);assert.deepEqual(c.errors,[]);
  console.log('PST-12 partial: same-name file diagnosis, malformed/version/LUT rejection without stopping later rows, request bound, no mutations');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
