'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON;
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 assert.ok(python);
 const c=await launch(),p=c.page;
 try{
  const sourceId='mixed-title-source',manualId='mixed-title-native';
  const v=path.join(c.store,'owned-synthetic-cyan.mp4');
  cp.execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-f','lavfi','-i','color=cyan:s=160x90:r=30:d=0.6',
   '-an','-c:v','libx264','-threads','1','-pix_fmt','yuv420p',v]);
  const upload=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local',
    'X-Filename':path.basename(v),'Content-Type':'application/octet-stream'},body:fs.readFileSync(v)});
  assert.ok(upload.ok,await upload.clone().text());
  const asset=(await upload.json()).asset;
  const doc={id:sourceId,name:'Synthetic title alignment',version:1,width:1280,height:720,fps:30,
    tracks:[{id:'v1',name:'Video',type:'visual'}],assets:[asset],
    clips:[{id:'target',kind:'text',trackId:'v1',start:0,duration:1,sourceIn:0,
     text:'합성 제목\nSynthetic English',fontSize:70,fontFamily:'Apple SD Gothic Neo',textAlign:'left',
     color:'#b199e8',lineSpacing:11,scale:.8,opacity:.85,x:.56,y:.60},
     {id:'tail',trackId:'v1',kind:'video',assetId:asset.id,start:1.2,duration:.6,sourceIn:0}]};
  const plan={cuts:[{op:'trim',clip_id:'tail',start_frame:42,end_frame_exclusive:54}],
   properties:[{op:'title_alignment',clip_id:'target',track_id:'v1',text_align:'right'},
               {op:'title_color',clip_id:'target',track_id:'v1',color_hex:'#00ff00'}]};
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
  const reply=JSON.parse(cp.execFileSync(python,['-B','qa/test_mcp_approved_mixed_transaction.py','--browser-bridge',c.store,sourceId,JSON.stringify(plan)],
    {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:25000}));
  assert.equal(reply.stepCount,3);
  assert.deepEqual(reply.propertyPlan.changes.map(c=>c.target),[{textAlign:'right'},{color:'#00ff00'}]);
  const fromMcp=read(reply.projectId),mcpExpected=structuredClone(before);
  mcpExpected.id=reply.projectId;Object.assign(mcpExpected.clips[0],{textAlign:'right',color:'#00ff00'});
  Object.assign(mcpExpected.clips[1],{start:1.4,duration:.4,sourceIn:.2});
  assert.deepEqual(fromMcp,mcpExpected);
  assert.ok(fs.readFileSync(file(sourceId)).equals(untouched));

  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(id){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=target]');
   assert.equal(await p.$eval('#project-name',n=>n.value),'Synthetic title alignment');
   await p.$eval('.tl-clip[data-clip-id=target]',n=>n.focus());await p.keyboard.press('Enter');
   await p.waitForSelector('[data-clip-field=textAlign]',{visible:true});
  }
  const session=await p.createCDPSession();
  async function decoded(){
   const out=fs.mkdtempSync(path.join(c.store,'alignment-png-'));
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
  assert.equal(await p.$eval('[data-clip-field=textAlign]',n=>n.value),'right');
  const copied=await decoded();
  assert.equal(await p.$eval('[data-clip-field=color]',n=>n.value),'#00ff00');
  const control=structuredClone(before);
  control.id=manualId;control.clips[1]=mcpExpected.clips[1];
  await write(control);await open(manualId);
  await p.select('[data-clip-field=textAlign]','right');
  await p.$eval('[data-clip-field=color]',n=>{n.value='#00ff00';n.dispatchEvent(new Event('input',{bubbles:true}));n.dispatchEvent(new Event('change',{bubbles:true}));});
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
  await p.click('#project-save');await save;
  const manual=read(manualId);
  assert.deepEqual(manual,{...mcpExpected,id:manualId});
  await open(manualId);
  assert.equal(await p.$eval('[data-clip-field=textAlign]',n=>n.value),'right');
  assert.ok((await decoded()).equals(copied));
  let green=0;
  for(let i=0;i<copied.length;i+=4)if(copied[i+3]>180&&copied[i]<12&&copied[i+1]>240&&copied[i+2]<12)green++;
  assert.ok(green>500,green);
  const bounds=raw=>{
   let min=1280,max=-1,count=0;
   for(let i=3;i<raw.length;i+=4)if(raw[i]>128){const x=((i-3)/4)%1280;min=Math.min(min,x);max=Math.max(max,x);count++;}
   return [min,max,count];
  };
  const beforeBounds=bounds(original),afterBounds=bounds(copied);
  assert.ok(beforeBounds[2]>500&&afterBounds[2]>500);
  assert.ok(beforeBounds[0]>afterBounds[0]+50&&beforeBounds[1]>afterBounds[1]+50,
            JSON.stringify({beforeBounds,afterBounds}));
  await open(reply.projectId);
  await p.click('#project-export');
  await p.waitForFunction(()=>!document.querySelector('#export-link').hidden,{timeout:25000});
  const video=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
  const probe=spawn=>cp.execFileSync('/opt/homebrew/bin/'+spawn[0],spawn.slice(1));
  const meta=JSON.parse(probe(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=nb_frames','-of','json',video]));
  assert.equal(Number(meta.streams[0].nb_frames),54);
  const at=ts=>[...probe(['ffmpeg','-v','error','-ss',ts,'-i',video,'-frames:v','1','-vf','scale=1:1',
    '-pix_fmt','rgb24','-f','rawvideo','-'])];
  const gap=at('1.3'),tail=at('1.5');
  assert.ok(gap.length===3&&gap.every(x=>x<12),gap);
  assert.ok(tail.length===3&&tail[0]<12&&tail[1]>235&&tail[2]>235,tail);
  assert.ok(fs.readFileSync(file(sourceId)).equals(untouched));assert.deepEqual(c.errors,[]);
  console.log('Official SDK mixed trim + GFX-02 alignment/color: isolated Chrome native inspector save/reopen, decoded green title pixels/right alignment and manual PNG equality; decoded output keeps the exact 54-frame cut with black gap then cyan.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
