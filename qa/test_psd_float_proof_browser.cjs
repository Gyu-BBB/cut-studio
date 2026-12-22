const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process'),crypto=require('node:crypto');
const {launch}=require('./test_audio_meter_browser.cjs');
const sha=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const external=process.env.CUT_STUDIO_FLOAT_PSD;
  assert.equal(sha(external),'66a4260e6bb8a60deff94031a66fa502c74870d75a723b4180aef02c35a97d0e');
  const raw=path.join(c.store,'float-raw.psd');
  cp.execFileSync('python3',['-B','-m','qa.test_psd_float_proof','--fixture',raw]);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const files=()=>fs.readdirSync(path.join(c.store,'media')).sort(),before=files();
  const idBefore=await p.$eval('#project-name',n=>n.value), pack=path.join(c.store,'proofs');fs.mkdirSync(pack);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:pack});
  async function source(file,index){
   await p.waitForSelector('#psd-float-proof:not([disabled])');
   await (await p.$('#psd-float-proof-input')).uploadFile(file);
   await p.waitForSelector('#psd-float-proof-report[open]');
   assert.equal(await p.$eval('#psd-float-proof-download',n=>n.disabled),true);
   assert.match(await p.$eval('#psd-float-proof-report',n=>n.textContent),/프로젝트는 변경하지/);
   await p.select('#psd-float-proof-layer',String(index));
   await p.click('#psd-float-proof-download');
   let tiff;
   for(let i=0;i<150&&!tiff;i++){
    const n=fs.readdirSync(pack).find(n=>n.endsWith('.tiff'));
    if(n)tiff=path.join(pack,n);else await new Promise(r=>setTimeout(r,50));
   }
   assert.ok(tiff);
   const proof=JSON.parse(cp.execFileSync('python3',['-B','-m','qa.test_psd_float_proof','--inspect',tiff],{encoding:'utf8'}));
   fs.unlinkSync(tiff);
   assert.equal(proof.depth,32);assert.equal(proof.format,3);assert.equal(proof.channels,4);
   return proof;
  }
  const synthetic=await source(raw,0);
  const expect=[-.25,1.5,4,0,2.125,.125,.5,.375,0,1.25,-.125,1,2.25,-.5,.25,.75].map(x=>{
   const b=Buffer.alloc(4);b.writeFloatBE(x);return b.toString('hex');
  });
  assert.deepEqual(synthetic.exact,expect);
  assert.equal(synthetic.icc,sha('/System/Library/ColorSync/Profiles/sRGB Profile.icc'));
  assert.match(synthetic.description,/191\/255 unbaked/);
  const independent=await source(external,2);
  assert.deepEqual([independent.width,independent.height],[1,3]);
  assert.deepEqual(independent.exact,[...Array(3)].flatMap(()=>['3ce6e0e7','3f0d8d8e','3e0ea48f','3f800000']));
  assert.equal(independent.icc,'79bd351c9cda51cb01a2f2feb7a2bfe042aa3ae58904d3d3d1b1ae7317ccea3c');
  assert.match(independent.description,/rectangle 4,1,1,3 on 5x5/);
  const wide=await source(external,1);
  assert.deepEqual([wide.width,wide.height],[5,5]);
  assert.equal(crypto.createHash('sha256').update(wide.exact.join('')).digest('hex'),'faa5932ac37edc112bf4fc3653f5952d0d38c27b58d12c5bc7e6b20114dd40d2');
  assert.deepEqual(files(),before);
  assert.equal(await p.$eval('#project-name',n=>n.value),idBefore);
  const altered=await fetch(c.info+'api/psd/float-layer-proof',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream',
   'X-PSD-Float-Layer':'1','X-PSD-Float-Digest':'0'.repeat(64)},body:fs.readFileSync(external)});
  assert.equal(altered.status,422);
  assert.deepEqual(c.errors,[]);
  console.log('Mac browser downloaded native IEEEFP RGBA TIFF; libtiff has all exact original values in synthetic RAW and independently authored predicted ZIP PSD.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
