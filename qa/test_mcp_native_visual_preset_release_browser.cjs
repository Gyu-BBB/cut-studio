'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON,W=1280,H=720,ff='/opt/homebrew/bin/ffmpeg';
const run=(argv,input)=>cp.execFileSync(ff,['-v','error','-threads','1',...argv],{input,maxBuffer:W*H*5,timeout:20000});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');assert.ok(python);
 const c=await launch(),p=c.page;
 p.removeAllListeners('dialog');p.on('dialog',d=>d.accept());
 try{
  const stem=path.join(c.store,'synthetic-preset.png'),raw=Buffer.alloc(W*H*4);
  raw.fill(Buffer.from([46,55,67,255]));
  for(let y=120;y<200;y++)for(let x=200;x<370;x++)raw.set([170,90,130,255],(y*W+x)*4);
  run(['-f','rawvideo','-pixel_format','rgba','-video_size',W+'x'+H,'-i','-','-frames:v','1','-threads','1','-c:v','png',stem],raw);
  const media=fs.readFileSync(stem);
  const upload=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':'synthetic-preset.png'},body:media});
  assert.equal(upload.status,201);const {asset}=await upload.json();
  const effects=[{type:'posterize',enabled:true,levels:4},{type:'gaussianBlur',enabled:true,x:2.5,y:5.25}];
  const blank={version:1,id:'preset-release-target',name:'Native visual preset proof',width:W,height:H,fps:30,
   assets:[asset],tracks:[{id:'v1',name:'Visual',type:'visual'}],clips:[{kind:'image',id:'clip',trackId:'v1',assetId:asset.id,
    start:0,duration:2/30,sourceIn:0}]};
  const source={...blank,id:'preset-release-source',clips:[{...blank.clips[0],duration:1/30,effects}]};
  const save=async doc=>{
   const r=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(doc)});
   assert.ok(r.ok,await r.clone().text());
  };
  const sharp={...source,id:'preset-release-quantized',clips:[{...source.clips[0],effects:[effects[0]]}]};
  await save(source);await save(blank);await save(sharp);
  const file=id=>path.join(c.store,'projects',id+'.cutstudio.json');
  const before=fs.readFileSync(file(source.id));
  const out=path.join(c.store,'mcp-render-output');fs.mkdirSync(out,{mode:0o700});
  const receipt=JSON.parse(cp.execFileSync(python,['-B','-m','qa.test_mcp_native_visual_preset_release','--browser-export',c.store],
   {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:25000}));
  assert.equal(receipt.effectCount,2);assert.equal(receipt.release,7);
  const approved=path.join(out,receipt.exportId+'.cutpreset.json');
  assert.equal(fs.statSync(approved).mode&0o777,0o600);
  const approvedBytes=fs.readFileSync(approved);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(id){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(name=>document.querySelector('#project-name').value===name&&document.querySelector('.tl-clip'),{},source.name);
   await p.$eval('.tl-clip[data-clip-id=clip]',n=>n.focus());await p.keyboard.press('Enter');
   await p.waitForSelector('#preset-export',{visible:true});
  }
  const session=await p.createCDPSession();
  async function download(button,extension){
   const dir=fs.mkdtempSync(path.join(c.store,'dl-preset-'));
   await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
   await p.click(button);
   for(let i=0;i<160;i++){
    const n=fs.readdirSync(dir).find(n=>n.endsWith(extension));if(n)return path.join(dir,n);
    await new Promise(r=>setTimeout(r,50));
   }
   assert.fail('Missing download '+extension);
  }
  const decode=f=>run(['-i',f,'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-']);
  const png=async()=>decode(await download('#export-frame-png','.png'));
  await open(source.id);
  await p.type('#preset-title','컷 스튜디오 효과 프리셋');
  await p.$eval('#preset-release',n=>{n.value='7';});
  const actual=await download('#preset-export','.cutpreset.json');
  assert.match(path.basename(actual),/-r7\.cutpreset\.json$/);
  assert.ok(fs.readFileSync(actual).equals(approvedBytes));
  const expected=await png();
  await open(sharp.id);const quantized=await png();
  const pix=(b,x,y)=>[...b.subarray(4*(y*W+x),4*(y*W+x)+4)];
  assert.notDeepEqual(pix(expected,200,155),pix(quantized,200,155));
  assert.deepEqual(pix(expected,280,155),pix(quantized,280,155));
  await open(blank.id);const baseline=await png();assert.ok(!baseline.equals(expected));
  await (await p.$('#preset-file')).uploadFile(approved);
  await p.waitForSelector('[data-fx-type=posterize]');
  const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
  await p.click('#project-save');await saved;
  const applied=JSON.parse(fs.readFileSync(file(blank.id)));
  assert.deepEqual(applied.clips[0].effects,effects);
  assert.equal(applied.clips[0].duration,2/30);assert.equal(applied.clips[0].assetId,asset.id);
  await open(blank.id);assert.deepEqual(await png(),expected);
  assert.ok(fs.readFileSync(file(source.id)).equals(before));
  assert.ok(fs.readFileSync(path.join(c.store,'media',asset.id+'.png')).equals(media));
  assert.deepEqual(c.errors,[]);
  console.log('PST-02 Mac Chrome versioned Gaussian+Posterize native preset byte parity, exact reapply after save/reopen, and independently changed blur edge.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
