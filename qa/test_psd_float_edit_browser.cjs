'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process'),crypto=require('node:crypto');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const pinned=process.env.CUT_STUDIO_FLOAT_PSD;
  if(pinned)assert.equal(crypto.createHash('sha256').update(fs.readFileSync(pinned)).digest('hex'),'66a4260e6bb8a60deff94031a66fa502c74870d75a723b4180aef02c35a97d0e');
  const raw=path.join(c.store,'float-native.psd');
  cp.execFileSync('python3',['-B','-m','qa.test_psd_float_edit','--fixture',raw,...(pinned?[pinned]:[])]);
  const original=fs.readFileSync(raw);
  const assets=f=>fs.readdirSync(path.join(c.store,f)).sort();
  const initial=[assets('media'),assets('projects')];
  const directory=path.join(c.store,'output');fs.mkdirSync(directory);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const before=await p.$eval('#project-name',n=>n.value);
  const session=await p.createCDPSession();
  await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:directory});
  const inspector='#psd-float-edit-dialog[open]';
  async function select(file){
   await p.waitForSelector('#psd-float-edit-button:not([disabled])');
   await (await p.$('#psd-float-edit-input')).uploadFile(file);
   await p.waitForSelector(inspector);
  }
  async function save(button,ext){
   await p.click('#'+button);
   let out;
   for(let i=0;i<120&&!out;i++){out=fs.readdirSync(directory).find(n=>n.endsWith(ext));if(!out)await new Promise(r=>setTimeout(r,50));}
   assert.ok(out);
   const dest=path.join(directory,out);
   const proof=JSON.parse(cp.execFileSync('python3',['-B','-m','qa.test_psd_float_edit',ext==='.psd'?'--psd':'--tiff',dest],{encoding:'utf8'}));
   const renamed=dest+'-done';fs.renameSync(dest,renamed);
   return [proof,renamed];
  }
  const source=JSON.parse(cp.execFileSync('python3',['-B','-m','qa.test_psd_float_edit','--psd',raw],{encoding:'utf8'}));
  await select(raw);
  assert.equal(await p.$eval(inspector+' [data-float-visible="1"]',n=>n.disabled),true);
  await p.$eval(inspector+' [data-float-name="0"]',n=>n.value='원본 정밀 레이어');
  const [on]=await save('psd-float-edit-download','.psd');
  const [onTiff]=await save('psd-float-edit-proof','.tiff');
  assert.deepEqual(on.source,source.source);
  assert.deepEqual(on.names,['원본 정밀 레이어','Base']);
  assert.deepEqual(on.visible,[true,true]);
  assert.deepEqual(on.exact,source.exact);
  assert.deepEqual(onTiff.exact,on.exact);
  assert.equal(onTiff.icc,source.icc);
  assert.deepEqual([onTiff.depth,onTiff.format,onTiff.channels],[32,3,4]);
  const named=[-.875,1,3.625,1].map(x=>{const b=Buffer.alloc(4);b.writeFloatBE(x);return b.toString('hex');});
  assert.deepEqual(onTiff.exact.slice(0,4),named);
  await p.click(inspector+' [data-float-visible="0"]');
  const [off,edited]=await save('psd-float-edit-download','.psd');
  const [offTiff]=await save('psd-float-edit-proof','.tiff');
  assert.equal(off.icc,source.icc);assert.deepEqual(off.visible,[false,true]);assert.deepEqual(off.source,source.source);
  assert.deepEqual(offTiff.exact,off.exact);
  assert.deepEqual(offTiff.exact,Array(4).fill(['be800000','3f000000','40000000','3f800000']).flat());
  await p.click('#psd-float-edit-close');
  const clean=edited+'.psd';fs.renameSync(edited,clean);
  await select(clean);
  assert.equal(await p.$eval(inspector+' [data-float-name="0"]',n=>n.value),'원본 정밀 레이어');
  assert.equal(await p.$eval(inspector+' [data-float-visible="0"]',n=>n.checked),false);
  await p.click(inspector+' [data-float-visible="0"]');
  const [again]=await save('psd-float-edit-proof','.tiff');
  assert.deepEqual(again.exact,source.exact);
  await p.click('#psd-float-edit-close');
  assert.deepEqual([assets('media'),assets('projects')],initial);
  assert.ok(fs.readFileSync(raw).equals(original));
  assert.equal(await p.$eval('#project-name',n=>n.value),before);
  assert.deepEqual(c.errors,[]);
  console.log('Float32 PSD standalone edits: original ICC and layer bits, IEEE FP TIFF and independently parsed PSD composite exact in both visibility states, reversible after reopening.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
