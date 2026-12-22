'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON;assert.ok(python);
 const c=await launch(),p=c.page;
 try{
  const blank={id:'srt-reimport',version:1,name:'SRT Reimport',width:1280,height:720,fps:24,
        assets:[],tracks:[{id:'visual',name:'Ordinary',type:'visual'}],clips:[]};
  const cue=(id,trackId,text,start,duration)=>({id,trackId,text,start,duration,kind:'text',sourceIn:0});
  const source={...blank,id:'srt-source',name:'Synthetic SRT native parity',
    tracks:[...blank.tracks,{id:'c1',name:'Caption A',type:'visual',role:'caption'},
            {id:'c2',name:'Caption B',type:'visual',role:'caption',muted:true,locked:true}],
    clips:[cue('ordinary','visual','Ordinary title not exported',0,1),
           cue('second','c2',' English 100%\n \nSecond line ',.25,.5),
           cue('first','c1',' 한글 자막\n두 번째 줄 ',1/24,.5),
           cue('tie','c1','Stable tie',.25,.5)]};
  const save=async project=>{
   const r=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(project)});
   assert.ok(r.ok,await r.clone().text());
  };
  await save(source);await save(blank);
  const file=id=>path.join(c.store,'projects',id+'.cutstudio.json');
  const original=fs.readFileSync(file(source.id));
  const privateOut=path.join(c.store,'mcp-render-output');fs.mkdirSync(privateOut,{mode:0o700});
  const receipt=JSON.parse(cp.execFileSync(python,
   ['-B','-m','qa.test_mcp_approved_srt_export','--browser-export',c.store],
   {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:25000}));
  assert.equal(receipt.cueCount,3);assert.equal(receipt.captionTrackCount,2);
  const generated=path.join(privateOut,receipt.exportId+'.srt');
  assert.equal(fs.statSync(generated).mode&0o777,0o600);
  const output=fs.readFileSync(generated);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(id,name){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},name);
  }
  await open(source.id,source.name);
  const session=await p.createCDPSession();
  async function download(){
   const dir=fs.mkdtempSync(path.join(c.store,'srt-download-'));
   await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
   await p.click('#srt-menu summary');await p.click('#srt-export');
   for(let i=0;i<120;i++){
    const match=fs.readdirSync(dir).find(f=>f.endsWith('.srt'));
    if(match)return fs.readFileSync(path.join(dir,match));
    await new Promise(r=>setTimeout(r,50));
   }
   assert.fail('SRT did not download');
  }
  assert.ok((await download()).equals(output));
  const expected='1\n00:00:00,042 --> 00:00:00,542\n한글 자막\n두 번째 줄\n\n2\n00:00:00,250 --> 00:00:00,750\nEnglish 100%\nSecond line\n\n3\n00:00:00,250 --> 00:00:00,750\nStable tie\n';
  assert.equal(output.toString(),expected);
  await open(blank.id,blank.name);
  const picker=await p.$('#srt-file');await picker.uploadFile(generated);
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind=text]').length===3);
  const persisted=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
  await p.click('#project-save');await persisted;
  const imported=JSON.parse(fs.readFileSync(file(blank.id)));
  assert.equal(imported.tracks.filter(t=>t.role==='caption').length,1);
  assert.deepEqual(imported.clips.map(x=>[x.start,x.duration,x.text]),[
   [1/24,.5,'한글 자막\n두 번째 줄'],[.25,.5,'English 100%\nSecond line'],[.25,.5,'Stable tie'],
  ]);
  await open(blank.id,blank.name);
  assert.ok((await download()).equals(output));
  assert.ok(fs.readFileSync(file(source.id)).equals(original));assert.deepEqual(c.errors,[]);
  console.log('GFX-10: real native browser download and approved MCP SRT bytes identical, Korean multiline/frame-edge cues and stable ties reimport/reopen unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
