'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{createHash}=require('node:crypto');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const chart=path.join(c.store,'chart16.tif'),big=path.join(c.store,'chart16be.tif');
  const fixture=path.join(__dirname,'cmyk_reference_fixture.py');
  const expected=JSON.parse(execFileSync('python3',['-B',fixture,chart,'16'],{encoding:'utf8'}));
  execFileSync('python3',['-B',fixture,big,'16','be']);
  const raw=fs.readFileSync(chart), base=c.info+'api/color-proof-cmyk';
  const request=(bytes,sub='')=>fetch(base+sub,{method:'POST',body:bytes,headers:{'X-Cut-Studio':'local',
    'Content-Type':'application/octet-stream','X-Filename':'chart16.tif','X-Cut-Revision':createHash('sha256').update(bytes).digest('hex')}});
  const original=fs.readdirSync(path.join(c.store,'media'));
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.click('#cmyk-proof-open');
  const response=p.waitForResponse(r=>r.url()===base&&r.status()===200);
  await (await p.$('#cmyk-proof-input')).uploadFile(chart);
  const proof=Buffer.from(await (await response).buffer());
  await p.waitForSelector('#cmyk-proof-download:not([hidden])');
  assert.ok(await p.$eval('#cmyk-proof-import',x=>x.hidden));
  assert.deepEqual([proof[24],proof[25]],[16,2]);
  const screen=await p.$eval('#cmyk-proof-image',im=>{
   const canvas=document.createElement('canvas');canvas.width=120;canvas.height=16;
   const ctx=canvas.getContext('2d',{colorSpace:'srgb'});ctx.drawImage(im,0,0);
   return Array.from({length:10},(_,i)=>[...ctx.getImageData(i*12+6,8,1,1).data].slice(0,3));
  });
  const dir=path.join(c.store,'download');fs.mkdirSync(dir);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
  await p.click('#cmyk-proof-download');
  const output=path.join(dir,'chart16-srgb16-proof.png');
  for(let i=0;i<80&&!fs.existsSync(output);i++)await new Promise(r=>setTimeout(r,50));
  assert.deepEqual(fs.readFileSync(output),proof);
  const icc=path.join(dir,'profile.icc');
  execFileSync('/usr/bin/sips',['-x',icc,output]);
  assert.deepEqual(fs.readFileSync(icc),fs.readFileSync('/System/Library/ColorSync/Profiles/sRGB Profile.icc'));
  const pixels=execFileSync('/opt/homebrew/bin/ffmpeg',
    ['-v','error','-i',output,'-frames:v','1','-pix_fmt','rgb48be','-f','rawvideo','-']);
  const read=i=>[0,1,2].map(k=>pixels.readUInt16BE((8*120+i*12+6)*6+k*2));
  const worst=Math.max(...expected.flatMap((ref,i)=>ref.map((x,k)=>Math.abs(read(i)[k]-x))));
  assert.ok(worst<=225,worst); // different ICC LUT interpolation; < 1/255 code over references
  assert.ok(screen.every((s,i)=>s.every((v,k)=>Math.abs(v-Math.round(read(i)[k]/257))<=1)),JSON.stringify(screen));
  assert.notEqual(read(8)[0],read(9)[0]);
  assert.equal(Math.round(read(8)[0]/257),Math.round(read(9)[0]/257));
  assert.ok(read(8).some(v=>v%257!==0));
  const be=await request(fs.readFileSync(big));assert.equal(be.status,200);
  assert.deepEqual(Buffer.from(await be.arrayBuffer()),proof);
  const reject=await request(raw,'/import');assert.equal(reject.status,422);
  const modified=Buffer.from(raw);
  const iccEntry=Array.from({length:raw.readUInt16LE(8)},(_,n)=>10+n*12).find(n=>raw.readUInt16LE(n)===34675);
  modified[modified.readUInt32LE(iccEntry+8)+84]^=1;
  assert.equal((await request(modified)).status,422);
  assert.deepEqual(fs.readdirSync(path.join(c.store,'media')),original);
  assert.deepEqual(fs.readFileSync(chart),raw);
  assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({actualMacDownload:true,sourceOnly:true,RGB16:true,patches:10,worstLittleCMSDelta:worst,
    matchingBigEndian:true,lowWordDetail:true,profileExact:true,screenMatches:true}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
