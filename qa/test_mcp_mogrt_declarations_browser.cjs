const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),{createHash}=require('node:crypto'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch(),p=c.page;
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  const files=()=>['projects','media','exports'].map(sub=>{
    const dir=path.join(c.store,sub);
    return fs.existsSync(dir)?fs.readdirSync(dir).sort().map(n=>[n,createHash('sha256').update(fs.readFileSync(path.join(dir,n))).digest('hex')]):[];
  });const initial=files();const requests=[];
  p.on('request',r=>requests.push(r.url()));
  await p.$eval('#mogrt-open',n=>n.focus());await p.keyboard.press('Enter');
  await p.waitForSelector('#mogrt-dialog[open]');
  const reply=cp.execFileSync(process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3',['-B','qa/test_mcp_mogrt_declarations.py','--browser-bridge',c.store],{env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8'});
  const assessment=JSON.parse(reply);
  const filesByName={'Sports Title':path.join(c.store,'mcp-media-import','b'.repeat(32)+'.mogrt')};
  const digest=createHash('sha256').update(fs.readFileSync(filesByName['Sports Title'])).digest('hex');
  async function display(filename,message){
   const reply=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/exchange/mogrt/inspect');
   await (await p.$('#mogrt-file')).uploadFile(filename);
   const response=await reply;
   await p.waitForFunction(s=>document.querySelector('#mogrt-status').textContent.includes(s),{},message);
   return response.status();
  }
  assert.equal(await display(filesByName['Sports Title'],'읽기 전용'),200);
  let report=await p.$eval('#mogrt-report',n=>n.textContent);
  assert.match(report,/Private sample/);
  assert.equal(await p.$$('#mogrt-report [data-mogrt-plain-title]').then(x=>x.length),assessment.nativePlainTitleCount);
  assert.equal(await p.$eval('#mogrt-title-swatch',e=>e.options.length-1),assessment.opaqueSwatchCount);
  assert.match(report,/원본 레이아웃·글꼴·애니메이션·효과는 포함되지/);
  assert.match(await p.$eval('#mogrt-status',e=>e.textContent),new RegExp(String(assessment.controlCount)+'개'));
  const invalid=path.join(c.store,'ordinary-text.mogrt');fs.writeFileSync(invalid,'No manifest');
  assert.ok(await display(invalid,'지원하지 않아요')>=400);
  assert.equal(await p.$eval('#mogrt-report',n=>n.textContent),'');
  assert.ok(requests.length>0);
  assert.ok(requests.every(url=>new URL(url).origin===new URL(c.info).origin&&new URL(url).pathname==='/api/exchange/mogrt/inspect'),requests);
  assert.deepEqual(files(),initial);
  await p.$eval('#mogrt-close',n=>n.focus());await p.keyboard.press('Enter');
  await p.waitForSelector('#mogrt-dialog[open]',{hidden:true});
  const id='native-mogrt-text';
  const response=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
    body:JSON.stringify({version:1,id,name:id,width:1280,height:720,fps:30,assets:[],clips:[],tracks:[{id:'v',name:'Title rail',type:'visual'}]})});
  assert.ok(response.ok);
  const reopen=async count=>{
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction((id,n)=>document.querySelector('#project-name').value===id&&document.querySelectorAll('.tl-clip').length===n,{},id,count);
  };
  await reopen(0);
  await p.click('#mogrt-open');
  const beforeAdd=files();
  assert.equal(await display(filesByName['Sports Title'],'읽기 전용'),200);
  const source=await p.$eval('[data-mogrt-plain-title]',e=>e.parentElement.firstChild.textContent.trim());
  assert.equal(source,'Hello');
  await p.select('#mogrt-title-swatch','0');
  assert.deepEqual(files(),beforeAdd);assert.equal(await p.$$('.tl-clip').then(n=>n.length),0);
  await p.$eval('[data-mogrt-plain-title]',n=>n.focus());await p.keyboard.press('Enter');
  await p.waitForSelector('#mogrt-dialog[open]',{hidden:true});
  await p.waitForSelector('.tl-clip[data-kind=text]');
  const read=()=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'),'utf8'));
  async function save(){
   const reply=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');assert.equal((await reply).status(),200);
   return read();
  }
  let data=await save();
  assert.equal(data.assets.length,0);
  assert.equal(data.clips.length,1);assert.equal(data.clips[0].kind,'text');
  assert.equal(data.clips[0].text.trim(),source);assert.equal(data.clips[0].color,'#3399cc');
  assert.equal(data.clips[0].trackId,'v');
  assert.deepEqual(files()[1],beforeAdd[1]); // No copied/template media.
  await reopen(1);await p.$eval('.tl-clip[data-kind=text]',n=>n.focus());await p.keyboard.press('Enter');
  await p.waitForSelector('[data-clip-field=text]');
  assert.equal(await p.$eval('[data-clip-field=text]',e=>e.value.trim()),source);
  await p.$eval('[data-clip-field=text]',e=>{e.value='Editable title';e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));});
  data=await save();assert.equal(data.clips[0].text,'Editable title');await reopen(1);
  const downloads=fs.mkdtempSync(path.join(c.store,'title-png-'));
  const session=await p.createCDPSession();await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  await p.click('#export-frame-png');
  let file;
  for(let i=0;i<120&&!file;i++){file=fs.readdirSync(downloads).find(f=>f.endsWith('.png'));if(!file)await new Promise(r=>setTimeout(r,50));}
  assert.ok(file,'Title PNG not downloaded');
  const pixels=cp.execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-i',path.join(downloads,file),'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
  const count=pixels.filter((v,i)=>i%4===3&&v>200).length;
  assert.ok(count>500&&count<70_000);
  assert.ok(pixels.some((v,i)=>i%4===0&&v===51&&pixels[i+1]===153&&pixels[i+2]===204&&pixels[i+3]===255),'native swatch visible in output');
  assert.equal(pixels[3],0);
  assert.deepEqual(c.errors,[]);
  assert.equal(createHash('sha256').update(fs.readFileSync(filesByName['Sports Title'])).digest('hex'),digest);
  console.log('Mac Chrome: MOGRT declarations read only until optional Source Text action; native editable title save/reopen and PNG, invalid file refused');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
