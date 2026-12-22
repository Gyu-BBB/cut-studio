'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON;
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 assert.ok(python);
 const c=await launch(),p=c.page;
 try{
  const sourceId='caption-source',manualId='caption-native';
  const tracks=[{id:'v1',name:'Video',type:'visual'},
    {id:'caption',name:'Caption',type:'visual',role:'caption'}];
  const cue={kind:'text',trackId:'caption',start:0,duration:1,sourceIn:0,
    fontSize:60,fontFamily:'Apple SD Gothic Neo',textAlign:'center',color:'#b199e8',lineSpacing:11,x:.5,y:.7};
  const doc={id:sourceId,name:'Synthetic caption style',version:1,width:1280,height:720,fps:30,
    tracks,assets:[],clips:[
      {...cue,id:'target',text:'합성 자막\nSynthetic English'},
      {...cue,id:'second',start:1.5,text:'두 번째 자막'},
      {...cue,id:'ordinary',trackId:'v1',start:2.5,text:'Ordinary title'},
    ]};
  const style={size:'64',horizontal:'60',vertical:'30',color:'#00ff00',spacing:'17',align:'left'};
  const patch={fontSize:64,x:.6,y:.3,lineSpacing:17,color:'#00ff00',textAlign:'left'};
  const file=id=>path.join(c.store,'projects',id+'.cutstudio.json');
  const read=id=>JSON.parse(fs.readFileSync(file(id)));
  const write=async project=>{
   const r=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(project)});
   assert.ok(r.ok,await r.clone().text());
  };
  await write(doc);
  // This is the harness-owned scratch directory, not a user's project store.
  fs.chmodSync(path.join(c.store,'projects'),0o700);
  const untouched=fs.readFileSync(file(sourceId)),before=read(sourceId);
  const reply=JSON.parse(cp.execFileSync(python,['-B','-m','qa.test_mcp_approved_caption_style_copy','--browser-copy',c.store],
    {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:25000}));
  assert.equal(reply.cueCount,2);assert.equal(reply.changedCueCount,2);
  const fromMcp=read(reply.projectId),mcpExpected=structuredClone(before);
  mcpExpected.id=reply.projectId;
  for(const c of mcpExpected.clips)if(c.trackId==='caption')Object.assign(c,patch);
  assert.deepEqual(fromMcp,mcpExpected);
  assert.ok(fs.readFileSync(file(sourceId)).equals(untouched));

  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(id){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=target]');
   assert.equal(await p.$eval('#project-name',n=>n.value),'Synthetic caption style');
  }
  async function dialog(){
   await p.click('#srt-menu summary');await p.click('#srt-track-style');
   await p.waitForSelector('#caption-style-dialog[open]');
  }
  const session=await p.createCDPSession();
  async function download(ext,button){
   const out=fs.mkdtempSync(path.join(c.store,'caption-download-'));
   await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:out});
   await p.click(button);
   for(let i=0;i<150;i++){
    const name=fs.readdirSync(out).find(n=>n.endsWith(ext));if(name)return path.join(out,name);
    await new Promise(r=>setTimeout(r,40));
   }
   assert.fail('No '+ext+' download');
  }
  async function srt(){
   await p.click('#srt-menu summary');
   return fs.readFileSync(await download('.srt','#srt-export'));
  }
  async function decoded(){
   const name=await download('.png','#export-frame-png');
   return cp.execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-threads','1','-i',name,'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],
    {maxBuffer:1280*720*4+65536});
  }
  await open(sourceId);
  const original=await decoded(),srcSrt=await srt();
  assert.equal(srcSrt.toString(),'1\n00:00:00,000 --> 00:00:01,000\n합성 자막\nSynthetic English\n\n2\n00:00:01,500 --> 00:00:02,500\n두 번째 자막\n');
  await open(reply.projectId);
  assert.ok((await srt()).equals(srcSrt));
  const copied=await decoded();
  await write({...before,id:manualId});await open(manualId);await dialog();
  for(const [name,value] of Object.entries(style)){
   await p.$eval('#caption-style-form [name='+name+']',(n,v)=>{n.value=v;},value);
  }
  await p.click('#caption-style-form button[type=submit]');
  await p.waitForFunction(()=>!document.querySelector('#caption-style-dialog').open);
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
  await p.click('#project-save');await save;
  assert.deepEqual(read(manualId),{...mcpExpected,id:manualId});
  await open(manualId);await dialog();
  for(const [name,value] of Object.entries(style)){
   assert.equal(await p.$eval('#caption-style-form [name='+name+']',n=>n.value),value);
  }
  await p.keyboard.press('Escape');
  assert.ok((await srt()).equals(srcSrt));
  assert.ok((await decoded()).equals(copied));
  assert.ok(!original.equals(copied));
  let px=0;
  for(let i=0;i<copied.length;i+=4)if(copied[i+1]>240&&copied[i]<15&&copied[i+2]<15&&copied[i+3]>200)px++;
  assert.ok(px>500);
  assert.ok(fs.readFileSync(file(sourceId)).equals(untouched));assert.deepEqual(c.errors,[]);
  console.log('GFX-18: native browser track styles and approved MCP copy are identical after reopen and PNG decode; SRT is unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
