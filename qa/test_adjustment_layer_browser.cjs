const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const group=process.argv.includes('--groups');
 const c=await launch(),p=c.page,ff='/opt/homebrew/bin/ffmpeg';
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const colors=['#787878','#2fc840','#506478'];
  const assets=[];
  for(const [i,color] of colors.entries()){
    const png=await p.evaluate(shade=>{const img=document.createElement('canvas');img.width=320;img.height=180;const g=img.getContext('2d');g.fillStyle=shade;g.fillRect(0,0,320,180);return img.toDataURL().split(',')[1];},color);
    const res=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':'adjust-'+i+'.png'},body:Buffer.from(png,'base64')});assert.equal(res.status,201);
    assets.push((await res.json()).asset);
  }
  const project={version:1,id:'route-fixture',name:'Adjustment fixture',width:1280,height:720,fps:24,
     tracks:[{id:'target',name:'Target',type:'visual'},{id:'unchanged',name:'Peer',type:'visual'},...(group?[{id:'second',name:'Second group',type:'visual'}]:[]),{id:'owner',name:'Control',type:'visual'}],
     assets,clips:[{id:'base',trackId:'target',assetId:assets[0].id,kind:'image',start:0,duration:.6},
        {id:'peer',trackId:'unchanged',assetId:assets[1].id,kind:'image',start:0,duration:.6,x:group?.82:.75,scale:.28},...(group?[{id:'secondary',trackId:'second',assetId:assets[2].id,kind:'image',start:0,duration:.6,x:.6,scale:.2}]:[])]};
  const save=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(project)});assert.equal(save.status,200);
  await p.click('#project-open');await p.waitForSelector('#project-list button');
  await p.$$eval('#project-list button',rows=>rows.find(x=>x.textContent.includes('Adjustment fixture')).click());
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='Adjustment fixture');
  const samples=[[430,360],[100,300],[group?1050:960,360]],plain=[[120,120,120],[120,120,120],[47,200,64]],lit=[[168,168,168],[120,120,120],[47,200,64]];
  if(group){samples.push([768,360]);plain.push([80,100,120]);lit.push([112,140,168]);}
  const expect=async values=>p.waitForFunction((coords,wanted)=>{
    const g=document.querySelector('#viewer-canvas').getContext('2d');
    return coords.every(([x,y],i)=>[...g.getImageData(x,y,1,1).data].slice(0,3).every((v,j)=>Math.abs(v-wanted[i][j])<=2));
  },{},samples,values);
  await expect(plain);
  await p.click('#adjustment-open');await p.select('#adjustment-owner','owner');await p.select('#adjustment-target',...(group?['target','second']:['target']));
  assert.deepEqual(await p.$$eval('#adjustment-target option',v=>v.map(x=>x.value)),group?['second','unchanged','target']:['unchanged','target']);
  await p.$eval('#adjustment-amount',e=>e.value='40');
  await p.click('#adjustment-apply');await expect(lit);
  await p.click('#adjustment-open');await p.click('#adjustment-enabled');await p.click('#adjustment-apply');await expect(plain);
  await p.click('#adjustment-open');
  assert.equal(await p.$eval('#adjustment-amount',e=>e.value),'40');
  assert.equal(await p.$eval('#adjustment-x',e=>e.value),'25');
  await p.click('#adjustment-enabled');await p.click('#adjustment-apply');await expect(lit);
  await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  const file=path.join(c.store,'projects','route-fixture.cutstudio.json'), d=JSON.parse(fs.readFileSync(file));
  assert.deepEqual(d.trackAdjustment,{...(group?{version:2,targetIds:['second','target']}:{version:1,targetId:'target'}),ownerId:'owner',enabled:true,amount:.4,bounds:[.25,.25,.5,.5]});
  await p.reload({waitUntil:'networkidle0'});await expect(lit);
  await p.click('#project-export');await p.waitForSelector('#export-link:not([hidden])',{timeout:30000});
  const output=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  const rgba=execFileSync(ff,['-v','error','-i',output,'-pix_fmt','rgba','-frames:v','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
  const got=samples.map(([x,y])=>[...rgba.subarray((y*1280+x)*4,(y*1280+x)*4+3)]);
  assert.ok(got.every((pixel,i)=>pixel.every((v,j)=>Math.abs(v-lit[i][j])<=5)),JSON.stringify(got));assert.deepEqual(c.errors,[]);
  console.log(group?'GFX-07 selected lower groups: saved native recipe, unchanged unselected group, rendered independent pixels.':'GFX-14 scoped adjustment: real Mac Chrome lower target mask, stored disable/re-enable and native reload, decoded MP4 and unchanged upper peer.',got);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
