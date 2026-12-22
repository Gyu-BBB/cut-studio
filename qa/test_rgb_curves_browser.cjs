const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',W=1280,H=720;
const px=b=>[160,480,800,1120].map(x=>[...b.subarray((360*W+x)*4,(360*W+x)*4+4)]);
function fixture(file){
 const rgb=Buffer.alloc(W*H*4);
 for(let y=0;y<H;y++)for(let x=0;x<960;x++){
  const v=[41,128,214][Math.floor(x/320)],i=(y*W+x)*4;
  rgb[i]=rgb[i+1]=rgb[i+2]=v;rgb[i+3]=255;
 }
 execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgba','-s',W+'x'+H,'-i','-',
  '-frames:v','1','-threads','1',file],{input:rgb});
}
function sample(file){
 const b=execFileSync(ff,['-v','error','-i',file,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:W*H*5});
 assert.equal(b.length,W*H*4);return px(b);
}
const near=(a,b,n=3)=>assert.ok(a.every((p,i)=>p.every((v,j)=>Math.abs(v-b[i][j])<=n)),JSON.stringify({a,b,n}));
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const file=path.join(c.store,'curves.png'),downloads=path.join(c.store,'downloads');fixture(file);fs.mkdirSync(downloads);
  const cdp=await p.createCDPSession();await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.click('#project-new');
  await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(file);await p.waitForSelector('.asset-add');await p.click('.asset-add');
  const set=(name,v)=>p.$eval('[data-fx-field="'+name+'"]',(e,n)=>{e.value=String(n);e.dispatchEvent(new Event('change',{bubbles:true}));},v);
  const cap=async()=>{
   await p.click('#export-frame-png');
   for(let i=0;i<140;i++){
    const name=fs.readdirSync(downloads).find(n=>n.endsWith('.png')&&!n.startsWith('.'));
    if(name){const f=path.join(downloads,name),data=sample(f);fs.unlinkSync(f);return data;}
    await new Promise(r=>setTimeout(r,50));
   }
   throw Error('PNG did not download');
  };
  const movie=async()=>{
    await p.click('#export-format-open');await p.click('#export-format-form input[value=prores4444Alpha]');
    await p.click('#export-format-form button[type=submit]');
    await p.click('#project-export');await p.waitForSelector('#export-link:not([hidden])',{timeout:30000});
    return sample(path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download)));
  };
  const base=await cap();
  near(base,[[41,41,41,255],[128,128,128,255],[214,214,214,255],[0,0,0,0]],2);
  await p.select('#fx-type','rgbCurves');await p.click('#fx-add');await set('curveRed',70);
  const rgb=await cap();
  assert.ok(rgb[1][0]>base[1][0]+44,JSON.stringify(rgb));
  for(let i=0;i<3;i++)assert.deepEqual(rgb[i].slice(1),base[i].slice(1));
  await set('curveRed',50);
  const wheelButton=await p.$('[data-fx-wheel=shadow]');
  await wheelButton.evaluate(e=>e.scrollIntoView({block:'center'}));
  const bounds=await wheelButton.boundingBox();
  await p.mouse.click(bounds.x+.85*bounds.width,bounds.y+.5*bounds.height);
  assert.ok(Math.abs(Number(await p.$eval('[data-fx-field=shadowX]',n=>n.value))-35)<=2);
  await set('shadowX',35);await set('shadowY',0);
  const wheel=await cap();
  assert.ok(wheel[0][0]>base[0][0]+12&&wheel[0][2]<base[0][2]-15,JSON.stringify(wheel));
  assert.deepEqual(wheel.slice(1),base.slice(1));
  await set('shadowX',0);await set('midY',28);const middle=await cap();
  assert.ok(middle[1][0]>base[1][0]+10&&middle[1][1]<base[1][1]-3,JSON.stringify(middle));
  assert.deepEqual([middle[0],middle[2]],[base[0],base[2]]);
  await set('lightX',-26);await set('curveRed',64);
  await p.click('[data-fx-type=rgbCurves] .fx-enabled');near(await cap(),base,0);
  await p.click('[data-fx-type=rgbCurves] .fx-enabled');const active=await cap();
  await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  await p.reload({waitUntil:'networkidle0'});await p.click('.tl-clip[data-kind=image]');
  assert.equal(await p.$eval('[data-fx-field=curveRed]',n=>n.value),'64');
  assert.equal(await p.$eval('[data-fx-field=lightX]',n=>n.value),'-26');
  near(await cap(),active,0);
  const output=await movie();near(output,active,4);assert.equal(output[3][3],0);
  await p.select('#ui-language','en');await p.click('.tl-clip[data-kind=image]');assert.equal(await p.$eval('[data-fx-type=rgbCurves] legend',e=>e.textContent),'RGB curves and color wheels');
  assert.deepEqual(c.errors,[]);
  console.log('COL-07 patch RGB/alpha isolation, bypass, save/reopen and decoded ProRes:',{base,rgb,wheel,middle,active,output});
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
