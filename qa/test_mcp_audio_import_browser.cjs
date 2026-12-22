'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';

function wav(bits,channels,rate=48000,extensible=false){
 const w=bits/8,stride=w*channels,n=19200,pcm=n*stride,header=extensible?68:44;
 const out=Buffer.alloc(header+pcm);
 out.write('RIFF');out.writeUInt32LE(out.length-8,4);out.write('WAVEfmt ',8);
 out.writeUInt32LE(extensible?40:16,16);out.writeUInt16LE(extensible?0xfffe:1,20);
 out.writeUInt16LE(channels,22);out.writeUInt32LE(rate,24);out.writeUInt32LE(rate*stride,28);
 out.writeUInt16LE(stride,32);out.writeUInt16LE(bits,34);
 if(extensible){
  out.writeUInt16LE(22,36);out.writeUInt16LE(bits,38);out.writeUInt32LE(channels===1?4:3,40);
  Buffer.from('0100000000001000800000aa00389b71','hex').copy(out,44);
 }
 out.write('data',header-8);out.writeUInt32LE(pcm,header-4);
 for(let k=0;k<n;k++)for(let channel=0;channel<channels;channel++){
  const hz=[440,659][channel],value=Math.round((2**(bits-1)-1)*.22*Math.sin(2*Math.PI*hz*k/rate));
  out.writeIntLE(value,header+k*stride+channel*w,w);
 }
 return out;
}
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const requireAttach=process.env.CUT_STUDIO_QA_REQUIRE_MCP_AUDIO_DIALOG==='1';
 const c=await launch(),p=c.page;
 try{
  for(const dir of ['media','projects'])fs.chmodSync(path.join(c.store,dir),0o700);
  const staging=path.join(c.store,'mcp-media-import');fs.mkdirSync(staging,{mode:0o700});
  const post=(endpoint,body,file)=>fetch(c.info+'api/'+endpoint,{method:'POST',
   headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},
   body:file?body:JSON.stringify(body)});
  const bridge=(token,...options)=>JSON.parse(execFileSync(py,['-B','qa/test_mcp_audio_import.py',c.store,token,...options],{
   env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:44000}));
  const mediaBefore=fs.readdirSync(path.join(c.store,'media'));

  const declined=wav(16,1,44100);
  const bad='8'.repeat(32);
  fs.writeFileSync(path.join(staging,bad+'.wav'),declined,{mode:0o600});
  assert.equal(bridge(bad,'AUDIO_IMPORT_UNSUPPORTED'),null);
  const trailing=Buffer.concat([wav(16,1),Buffer.from('unrecognized trailing data')]);
  fs.writeFileSync(path.join(staging,'9'.repeat(32)+'.wav'),trailing,{mode:0o600});
  assert.equal(bridge('9'.repeat(32),'AUDIO_IMPORT_UNSUPPORTED'),null);
  assert.deepEqual(fs.readdirSync(path.join(c.store,'media')),mediaBefore);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const hasAttach=await p.evaluate(()=>!!document.querySelector('#attach-approved-kind option[value="audio"]'));
  if(requireAttach)assert.equal(hasAttach,true);
  const attach=async(id,name)=>{
   if(hasAttach){
    await p.click('#project-new');await p.type('#new-project-form [name=name]',name);
    await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
    await p.click('#attach-approved-video');await p.waitForSelector('#attach-approved-dialog[open]');
    await p.select('#attach-approved-kind','audio');await p.type('#attach-approved-id',id);await p.click('#attach-approved-submit');
    await p.waitForFunction(()=>!document.querySelector('#attach-approved-dialog').open);
    return;
   }
   const attached=await post('assets/attach-approved-audio',{assetId:id});assert.equal(attached.status,200);
   const {asset}=await attached.json();assert.equal(asset.type,'audio');assert.equal(asset.nativeWavSamples,19200);
   await openPrepared(name,asset);
  };
  async function openPrepared(name,asset){
   const project={id:name,version:1,name,width:1280,height:720,fps:30,clips:[],assets:[asset],
    tracks:[{id:'audio',name:'Audio',type:'audio'}]};
   assert.equal((await post('save',project)).status,200);
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),name);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},name);
  }
  async function placeSaveRender(id){
   const card='[data-asset-id="'+id+'"]';
   await p.waitForSelector(card);await p.$eval(card+' .asset-add',e=>e.click());
   await p.waitForSelector('.tl-clip[data-kind=audio]');
   const saved=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');assert.equal((await saved).status(),200);
   await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-kind=audio]');
   const prior=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click('#export-format-open');await p.click('#export-wav');
   await p.waitForFunction(old=>{const el=document.querySelector('#export-link');return !el.hidden&&el.getAttribute('href')!==old;},{timeout:25000},prior);
   const file=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   return execFileSync(ff,['-nostdin','-v','error','-i',file,'-map','0:a:0','-f','s24le','pipe:1'],{timeout:8000});
  }
  for(const [i,bits,channels] of [[1,16,1],[2,24,2]]){
   const token=String(i).repeat(32),bytes=wav(bits,channels,48000,bits===24);
   const file=path.join(staging,token+'.wav');fs.writeFileSync(file,bytes,{mode:0o600});
   const approval=bridge(token);
   assert.deepEqual([approval.bitsPerSample,approval.channels,approval.sampleRate,approval.duration],[bits,channels,48000,.4]);
   const entry=path.join(c.store,'media',approval.id+'.wav'),meta=path.join(c.store,'media',approval.id+'.json');
   assert.deepEqual(fs.readFileSync(entry),bytes);assert.deepEqual(fs.readFileSync(file),bytes);
   assert.equal(fs.statSync(entry).mode&0o777,0o600);assert.equal(fs.statSync(meta).mode&0o777,0o600);
   assert.ok(!fs.readdirSync(path.join(c.store,'media')).some(n=>n.includes('-preview')||n.endsWith('.pending')));
   const direct=await post('assets',bytes,'direct.wav');assert.equal(direct.status,201);
   const {asset}=await direct.json();
   assert.equal((await post('assets/attach-approved-audio',{assetId:asset.id})).status,404);
   assert.equal((await post('assets/attach-approved-audio',{assetId:approval.id,path:'not-an-input'})).status,400);
   await attach(approval.id,'mcp-audio-fixture-'+i);
   const approved=await placeSaveRender(approval.id);
   await openPrepared('ordinary-audio-fixture-'+i,asset);
   const ordinary=await placeSaveRender(asset.id);
   assert.deepEqual(approved,ordinary);assert.equal(approved.length,19200*6);
   const counts=[0,1].map(ch=>{let crossings=0,previous=0;
    for(let k=1000;k<18600;k++){
     const value=approved.readIntLE(k*6+ch*3,3);
     if(previous<=0&&value>0)crossings++;
     previous=value;
    }
    return crossings*48000/17600;
   });
   assert.ok(Math.abs(counts[0]-440)<4&&Math.abs(counts[1]-(channels===1?440:659))<4,JSON.stringify(counts));
  }
  assert.deepEqual(c.errors,[]);
  console.log('MED-03: PCM16 mono + PCM24 stereo, 19200 frames per output, exact original and native Chrome WAV parity. Full attach dialog tested: '+hasAttach);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
