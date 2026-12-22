const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',w=1280,h=720,id='pkg-visual';
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const manifest=path.resolve(__dirname,'../examples/soft-mono.cutfx.json'), raw=fs.readFileSync(manifest,'utf8');
  const req=(route,data,filename)=>fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},
   body:filename?data:JSON.stringify(data)});
  async function json(route,data,filename){const r=await req(route,data,filename);assert.ok(r.ok,await r.clone().text());return r.json();}
  const pkg=d=>json('api/effect-packages',d);
  async function rejected(data){const r=await req('api/effect-packages',data);assert.equal(r.status,400,await r.clone().text());}
  const registry=path.join(c.store,'effect-packages-v1.json');
  for(const mutate of [
    d=>d.version=2,d=>d.contract='audio-clip',d=>d.script='alert(1)',d=>d.controls[0].min=true,
    d=>d.controls[0].max=25,d=>d.filters[0].type='custom',d=>d.filters[0].settings.file='/tmp/private',
    d=>d.filters[1].settings.x={control:'missing'},d=>d.name='https://bad.invalid'
  ]){
   const d=JSON.parse(raw);mutate(d);await rejected({action:'install',manifest:JSON.stringify(d)});
  }
  await rejected({action:'install',manifest:raw.replace('"version": 1','"version": 1, "version": 1')});
  await rejected({action:'install',manifest:raw+' '.repeat(25000)});
  assert.ok(!fs.existsSync(registry));
  const img=path.join(c.store,'rgb.png');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=c=0xc02010:size=1280x720,drawbox=x=600:y=300:w=48:h=100:color=0x2060e0:t=fill','-frames:v','1','-threads','1',img]);
  const {asset}=await json('api/assets',fs.readFileSync(img),'pkg.png');
  const existing={type:'sharpen',enabled:false,amount:75,radius:1,threshold:4};
  const source={version:1,id,name:id,width:w,height:h,fps:30,tracks:[{id:'v',name:'Visual',type:'visual'}],
     assets:[asset],clips:[{id:'clip',kind:'image',trackId:'v',assetId:asset.id,start:0,duration:.4,effects:[existing]}]};
  await json('api/save',source);

  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function load(){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(id=>document.querySelector('#project-name').value===id&&document.querySelector('.tl-clip'),{},id);
   await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');
   await p.waitForSelector('#effect-packages');
  }
  const notice=s=>p.waitForFunction(s=>document.querySelector('#project-status').textContent.includes(s),{timeout:15000},s);
  let dialogs=0,allow=false;
  p.removeAllListeners('dialog');
  p.on('dialog',d=>{dialogs++;void(allow?d.accept():d.dismiss());});
  const wait=async f=>{for(let i=0;i<150;i++){if(f())return;await new Promise(r=>setTimeout(r,60));}throw Error('wait timed out');};
  await load();
  await p.click('#effect-packages summary');
  const pick=()=>p.$('#fxpkg-file').then(el=>el.uploadFile(manifest));
  await pick();await wait(()=>dialogs===1);assert.ok(!fs.existsSync(registry));
  allow=true;await pick();await notice('패키지를 설치했어요');
  const {items:[item]}=await pkg({action:'list'});
  assert.equal(item.enabled,false);
  const ident={id:item.id,revision:item.revision};
  await rejected({action:'apply',...ident,values:{softness:8}});
  const untouched=fs.readFileSync(registry);
  await rejected({action:'install',manifest:raw});
  assert.deepEqual(fs.readFileSync(registry),untouched);
  await p.click('#fxpkg-enable');
  await p.waitForFunction(()=>!document.querySelector('#fxpkg-apply').disabled);
  await rejected({action:'apply',...ident,revision:'stale',values:{softness:8}});
  await rejected({action:'apply',...ident,values:{softness:21}});
  const domVal='#fxpkg-controls input';
  await p.$eval(domVal,n=>{n.value='8';});
  await p.click('#fxpkg-apply');await notice('내장 효과를 추가했어요');
  const effects=[existing,{type:'photoGray',enabled:true},{type:'gaussianBlur',enabled:true,x:8,y:8}];
  await p.click('#project-save');await notice('저장했어요');
  const file=path.join(c.store,'projects',id+'.cutstudio.json');
  const disk=fs.readFileSync(file);const saved=JSON.parse(disk);
  assert.deepEqual(saved.clips[0].effects,effects);assert.equal(saved.clips[0].assetId,asset.id);
  assert.equal(saved.clips[0].duration,.4);
  async function render(){
    const prev=await p.$eval('#export-link',el=>el.getAttribute('href'));
    await p.click('#project-export');
    await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return e&&!e.hidden&&e.getAttribute('href')!==old;},{timeout:35000},prev);
    const out=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
    const codec=execFileSync(ff.replace(/ffmpeg$/,'ffprobe'),['-v','error','-select_streams','v:0','-show_entries','stream=codec_name',
      '-of','default=nw=1:nk=1',out],{encoding:'utf8'}).trim();
    assert.equal(codec,'h264');
    return execFileSync(ff,['-v','error','-i',out,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-'],{maxBuffer:w*h*4});
  }
  async function still(){
    await p.evaluate(()=>{if(!window.captureEffectBlob){
      const make=URL.createObjectURL;URL.createObjectURL=function(blob){if(blob.type==='image/png')window.captureEffectBlob=blob;return make.call(this,blob);};
    } window.captureEffectBlob=null;});
    await p.click('#export-frame-png');await p.waitForFunction(()=>window.captureEffectBlob?.size>100);
    const bytes=await p.evaluate(async()=>Array.from(new Uint8Array(await window.captureEffectBlob.arrayBuffer())));
    const out=path.join(c.store,'rendered.png');fs.writeFileSync(out,Buffer.from(bytes));
    return execFileSync(ff,['-v','error','-i',out,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-'],{maxBuffer:w*h*4});
  }
  function monochrome(bytes){
   const src=execFileSync(ff,['-v','error','-i',img,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-'],{maxBuffer:w*h*4});
   assert.ok(src[0]-src[2]>100);assert.ok(Math.max(...bytes.subarray(0,3))-Math.min(...bytes.subarray(0,3))<5);
   assert.notEqual(bytes[0],src[0]);assert.notEqual(bytes[3*(340*w+601)],bytes[3*(340*w+610)]);
  }
  const mp4=await render(),png=await still();monochrome(mp4);monochrome(png);
  await load();await p.click('#effect-packages summary');
  await p.waitForFunction(()=>document.querySelector('#fxpkg-select option[value="example.soft-mono"]'));
  await p.select('#fxpkg-select',item.id);await p.click('#fxpkg-remove');
  await p.waitForFunction(()=>!document.querySelector('#fxpkg-select option[value="example.soft-mono"]'));
  assert.deepEqual((await pkg({action:'list'})).items,[]);
  assert.deepEqual(fs.readFileSync(file),disk);
  await load();assert.deepEqual(await render(),mp4);assert.deepEqual(await still(),png);
  assert.deepEqual(c.errors,[]);
  console.log('Effect package inspected, explicitly installed/enabled and applied, PNG/H.264 rendered; removal preserves exact reopened project output');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
