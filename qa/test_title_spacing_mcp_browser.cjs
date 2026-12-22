'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON;
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 assert.ok(python);
 const c=await launch(),p=c.page;
 try{
  const sourceId='title-space-source',manualId='title-space-native';
  const doc={id:sourceId,name:'Synthetic title line spacing',version:1,width:1280,height:720,fps:30,
    tracks:[{id:'v1',name:'Video',type:'visual'}],assets:[],
    clips:[{id:'target',kind:'text',trackId:'v1',start:0,duration:1,sourceIn:0,
     text:'합성 제목\nSynthetic English',fontSize:70,fontFamily:'Apple SD Gothic Neo',lineSpacing:11,
     color:'#b199e8',scale:.8,opacity:.85,x:.56,y:.60}]};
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
  const reply=JSON.parse(cp.execFileSync(python,['-B','-m','qa.test_mcp_approved_title_spacing_copy','--browser-copy',c.store],
    {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:25000}));
  assert.equal(reply.beforeLineSpacing,11);assert.equal(reply.targetLineSpacing,74);
  const fromMcp=read(reply.projectId),mcpExpected=structuredClone(before);
  mcpExpected.id=reply.projectId;mcpExpected.clips[0].lineSpacing=74;
  assert.deepEqual(fromMcp,mcpExpected);
  assert.ok(fs.readFileSync(file(sourceId)).equals(untouched));

  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(id){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=target]');
   assert.equal(await p.$eval('#project-name',n=>n.value),'Synthetic title line spacing');
   await p.$eval('.tl-clip[data-clip-id=target]',n=>n.focus());await p.keyboard.press('Enter');
   await p.waitForSelector('[data-clip-field=lineSpacing]',{visible:true});
  }
  const session=await p.createCDPSession();
  async function decoded(){
   const out=fs.mkdtempSync(path.join(c.store,'spacing-png-'));
   await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:out});
   await p.click('#export-frame-png');
   let name;
   for(let i=0;i<120&&!name;i++){name=fs.readdirSync(out).find(n=>n.endsWith('.png'));if(!name)await new Promise(r=>setTimeout(r,40));}
   assert.ok(name);
   return cp.execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-threads','1','-i',path.join(out,name),'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],
    {maxBuffer:1280*720*4+65536});
  }
  await open(sourceId);
  const original=await decoded();
  await open(reply.projectId);
  assert.equal(await p.$eval('[data-clip-field=lineSpacing]',n=>n.value),'74');
  const copied=await decoded();
  await write({...before,id:manualId});await open(manualId);
  await p.$eval('[data-clip-field=lineSpacing]', n=>{
   n.value='74';n.dispatchEvent(new Event('change',{bubbles:true}));
  });
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
  await p.click('#project-save');await save;
  const manual=read(manualId);
  assert.deepEqual(manual,{...mcpExpected,id:manualId});
  await open(manualId);
  assert.equal(await p.$eval('[data-clip-field=lineSpacing]',n=>n.value),'74');
  assert.ok((await decoded()).equals(copied));
  const bounds=raw=>{
   let min=720,max=-1,count=0;
   for(let i=3;i<raw.length;i+=4)if(raw[i]>128){const x=Math.floor((i-3)/4/1280);min=Math.min(min,x);max=Math.max(max,x);count++;}
   return [min,max,count];
  };
  const beforeBounds=bounds(original),afterBounds=bounds(copied);
  assert.ok(beforeBounds[2]>500&&afterBounds[2]>500);
  assert.ok(beforeBounds[0]>afterBounds[0]+20&&beforeBounds[1]+20<afterBounds[1],
            JSON.stringify({beforeBounds,afterBounds}));
  assert.ok(fs.readFileSync(file(sourceId)).equals(untouched));assert.deepEqual(c.errors,[]);
  console.log('GFX-02 MCP line spacing: official SDK private copy and actual Chrome manual 74px line spacing save/reopen and decoded PNG match exactly.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
