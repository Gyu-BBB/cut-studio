const assert=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs');
const {createHash}=require('node:crypto');
const {launch}=require('./test_audio_meter_browser.cjs');

function validRle(filename,w,h){
  const header=Buffer.alloc(44);
  header.write('8BPS');header.writeUInt16BE(2,4);header.writeUInt16BE(3,12);
  header.writeUInt32BE(h,14);header.writeUInt32BE(w,18);header.writeUInt16BE(8,22);
  header.writeUInt16BE(3,24);header.writeUInt16BE(1,42);
  const rowBytes=Math.ceil(w/128)*2, lengths=Buffer.alloc(h*3*4);
  for(let i=0;i<h*3;i++)lengths.writeUInt32BE(rowBytes,i*4);
  const data=Buffer.alloc(h*3*rowBytes);
  for(let channel=0;channel<3;channel++){
    for(let y=0;y<h;y++){
      const at=(channel*h+y)*rowBytes;
      for(let x=0;x<w;x+=128){
        const i=at+Math.floor(x/128)*2;
        data[i]=257-Math.min(128,w-x);
        data[i+1]=[30,90,150][channel]+Math.floor(y/1000)+Math.floor(x/128)%3;
      }
    }
  }
  fs.writeFileSync(filename,Buffer.concat([header,lengths,data]));
}
const rgb=(x,y)=>[30,90,150].map(v=>v+Math.floor(y/1000)+Math.floor(x/128)%3);
const hash=f=>createHash('sha256').update(fs.readFileSync(f)).digest('hex');

(async()=>{
 const c=await launch(),p=c.page;
 try{
  const large=path.join(c.store,'landscape-5000x3000.psb'),oversized=path.join(c.store,'landscape-6200x4000.psb');
  validRle(large,5000,3000);validRle(oversized,6200,4000);
  const originals=[large,oversized].map(hash);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('#psd-import-button');
  await p.evaluate(()=>{
    window.__psbCalls=[];
    const send=window.fetch.bind(window);
    window.fetch=(input,opts)=>{
      if(typeof input==='string'&&(input==='/api/psd/import'||input==='/api/psb/header-preflight'))
        window.__psbCalls.push([input,opts?.body?.byteLength??opts?.body?.size??null]);
      return send(input,opts);
    };
  });
  const media=()=>fs.readdirSync(path.join(c.store,'media')).sort();
  const initial=media();
  const n=await p.$$eval('.asset-card',x=>x.length);
  const calls=()=>p.evaluate(()=>window.__psbCalls);
  const attempt=async file=>{
    await p.waitForSelector('#psd-import-button:not([disabled])');
    await (await p.$('#psd-import-button + input')).uploadFile(file);
    await p.waitForSelector('.psd-import-report[open]');
  };
  const close=async()=>{
    await p.click('.psd-report-actions button:first-child');
    await p.waitForSelector('#psd-import-button:not([disabled])');
  };
  await attempt(oversized);
  const warning=await p.$eval('.psd-import-report',e=>e.textContent);
  assert.match(warning,/6200 × 4000/);assert.match(warning,/1800만 픽셀/);
  assert.match(warning,/헤더만 읽었습니다/);assert.match(warning,/95 MiB/);
  assert.equal(await p.$$eval('.psd-report-actions button',e=>e.length),1);
  assert.deepEqual(await calls(),[['/api/psb/header-preflight',26]]);
  await close();assert.deepEqual(media(),initial);
  await attempt(large);
  const supported=await p.$eval('.psd-import-report',e=>e.textContent);
  assert.match(supported,/5000 × 3000/);assert.match(supported,/58 MiB/);
  assert.match(supported,/원본 레이어·편집 효과는 가져오지/);
  assert.deepEqual(media(),initial);
  await close();assert.deepEqual(media(),initial);
  const copy=path.join(c.store,'confirmed-5000x3000.psb');fs.copyFileSync(large,copy);
  await attempt(copy);await p.click('.psd-report-actions button:last-child');
  await p.waitForFunction(n=>document.querySelectorAll('.asset-card').length===n+1,{timeout:40000},n);
  const id=await p.$$eval('.asset-card',
    els=>els.find(e=>e.textContent.includes('confirmed-5000x3000')).dataset.assetId);
  const metadata=JSON.parse(fs.readFileSync(path.join(c.store,'media',id+'.json')));
  assert.deepEqual([metadata.width,metadata.height],[5000,3000]);
  await p.waitForSelector('.psd-import-report[open]',{hidden:true});
  const assetButton='.asset-card[data-asset-id="'+id+'"] .asset-info';
  await p.$eval(assetButton,b=>b.focus());
  await p.keyboard.press('Enter');
  await p.waitForSelector('#source-overlay[open] #source-screen img');
  const points=[[0,0],[128,0],[256,1000],[2499,1999],[4999,2999]];
  const pixels=await p.$eval('#source-screen img',async(img,points)=>{
    await img.decode();
    const canvas=document.createElement('canvas');canvas.width=canvas.height=1;
    const ctx=canvas.getContext('2d');
    return points.map(([x,y])=>{
      ctx.drawImage(img,x,y,1,1,0,0,1,1);
      return [...ctx.getImageData(0,0,1,1).data];
    });
  },points);
  assert.deepEqual(pixels,points.map(point=>[...rgb(...point),255]));
  assert.deepEqual([large,oversized].map(hash),originals);
  assert.deepEqual(c.errors,[]);
  console.log('PSB 15 MP: five exact RGB pixels after confirmation; valid 24.8 MP file refused after 26 header bytes only.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
