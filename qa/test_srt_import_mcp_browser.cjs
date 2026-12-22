'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const srt='\uFEFF2\r\n00:00:00,833 --> 00:00:01,250\r\n<b>English 100%</b>\r\n\r\n1\r\n00:00:00,000 --> 00:00:00,500\r\n한글 자막\r\n둘째 줄\r\n';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON;assert.ok(python);
 const c=await launch(),p=c.page;
 try{
  const source={id:'srt-import-source',version:1,name:'Synthetic SRT approval',width:1280,height:720,fps:24,assets:[],
    tracks:[{id:'visual',name:'Ordinary',type:'visual'}],
    clips:[{id:'protected',kind:'text',trackId:'visual',sourceIn:0,start:0,duration:1,y:.15,text:'Existing ordinary title'}]};
  const save=async project=>{
   const r=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(project)});
   assert.ok(r.ok,await r.clone().text());
  };
  await save(source);await save({...source,id:'srt-import-native'});
  const file=id=>path.join(c.store,'projects',id+'.cutstudio.json');
  const original=fs.readFileSync(file(source.id));
  fs.chmodSync(path.join(c.store,'projects'),0o700);
  const receipt=JSON.parse(cp.execFileSync(python,
   ['-B','-m','qa.test_mcp_approved_srt_import','--browser-import',c.store],
   {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:25000}));
  assert.equal(receipt.cueCount,2);
  const generated=JSON.parse(fs.readFileSync(file(receipt.projectId)));
  assert.equal(generated.tracks.at(-1).id,receipt.trackId);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(id,count){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction((name,count)=>document.querySelector('#project-name').value===name&&
     document.querySelectorAll('.tl-clip[data-kind=text]').length===count,{},source.name,count);
  }
  const session=await p.createCDPSession();
  async function download(kind,button){
   const dir=fs.mkdtempSync(path.join(c.store,'srt-import-download-'));
   await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
   if(kind==='srt')await p.click('#srt-menu summary');
   await p.click(button);
   for(let i=0;i<120;i++){
    const match=fs.readdirSync(dir).find(f=>f.endsWith('.'+kind));
    if(match)return path.join(dir,match);
    await new Promise(r=>setTimeout(r,50));
   }
   assert.fail(kind+' did not download');
  }
  async function png(){
   const shot=await download('png','#export-frame-png');
   return cp.execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-threads','1','-i',shot,'-frames:v','1',
     '-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
  }
  await open(source.id,1);const baseline=await png();
  await open(receipt.projectId,3);
  const approvedSrt=fs.readFileSync(await download('srt','#srt-export'));
  const branded=await png();
  assert.ok(!branded.equals(baseline));
  await open('srt-import-native',1);
  const fixture=path.join(c.store,'literal.srt');fs.writeFileSync(fixture,srt,'utf8');
  await (await p.$('#srt-file')).uploadFile(fixture);
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind=text]').length===3);
  const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
  await p.click('#project-save');await saved;
  const manual=JSON.parse(fs.readFileSync(file('srt-import-native')));
  const canonical=structuredClone(manual);
  canonical.id=receipt.projectId;
  canonical.tracks[1].id=receipt.trackId;
  for(let i=1;i<canonical.clips.length;i++){
   canonical.clips[i].id=generated.clips[i].id;
   canonical.clips[i].trackId=receipt.trackId;
  }
  assert.deepEqual(canonical,generated);
  await open('srt-import-native',3);
  assert.ok(fs.readFileSync(await download('srt','#srt-export')).equals(approvedSrt));
  assert.equal(approvedSrt.toString(),'1\n00:00:00,000 --> 00:00:00,500\n한글 자막\n둘째 줄\n\n2\n00:00:00,833 --> 00:00:01,250\nEnglish 100%\n');
  assert.ok((await png()).equals(branded));
  assert.ok(fs.readFileSync(file(source.id)).equals(original));assert.deepEqual(c.errors,[]);
  console.log('GFX-09: native Korean SRT import and approved copy persist identical cues, exact downloaded SRT and decoded PNG; original untouched.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
