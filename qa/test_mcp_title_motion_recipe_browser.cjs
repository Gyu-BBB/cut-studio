'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',W=1280,H=720;
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON;assert.ok(python);
 const c=await launch(),p=c.page;
 try{
  const source={id:'motion-source',version:1,name:'Synthetic title motion approval',width:W,height:H,fps:24,
             assets:[],tracks:[{id:'v1',name:'Title',type:'visual'}],clips:[]};
  const file=id=>path.join(c.store,'projects',id+'.cutstudio.json');
  const write=async project=>{
   const r=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(project)});
   assert.ok(r.ok,await r.clone().text());
  };
  await write(source);await write({...source,id:'motion-manual'});
  fs.chmodSync(path.join(c.store,'projects'),0o700);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(id,count){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction((name,count)=>document.querySelector('#project-name').value===name&&
    document.querySelectorAll('.tl-clip[data-kind=text]').length===count,{},source.name,count);
  }
  async function add(recipe,duration){
   await p.click('#title-motion-open');
   await p.waitForSelector('#title-motion-dialog[open]');
   await p.select('#title-motion-recipe',recipe);
   const values={text:'합성 Title Motion',font:'Apple SD Gothic Neo',color:'#ff4400',duration:String(duration)};
   for(const [name,value] of Object.entries(values)){
    await p.$eval('#title-motion-'+name,(e,v)=>{e.value=v;},value);
   }
   await p.click('#title-motion-add');
   await p.waitForSelector('.tl-clip[data-kind=text]');
   const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
   await p.click('#project-save');await save;
  }
  await open(source.id,0);await add('title',1);
  const original=fs.readFileSync(file(source.id));
  const before=JSON.parse(original);
  const receipt=JSON.parse(cp.execFileSync(python,
   ['-B','-m','qa.test_mcp_title_motion_recipe','--browser-copy',c.store],
   {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:25000}));
  assert.equal(receipt.beforeRecipe,'title');assert.equal(receipt.targetRecipe,'lower');
  assert.equal(receipt.targetDurationFrames,36);
  const approved=JSON.parse(fs.readFileSync(file(receipt.projectId)));
  assert.equal(approved.clips[0].id,before.clips[0].id);
  assert.equal(approved.clips[0].text,before.clips[0].text);
  assert.equal(approved.clips[0].color,before.clips[0].color);
  assert.equal(approved.clips[0].fontFamily,before.clips[0].fontFamily);
  await open('motion-manual',0);await add('lower',1.5);
  const manual=JSON.parse(fs.readFileSync(file('motion-manual')));
  manual.id=approved.id;manual.clips[0].id=approved.clips[0].id;
  assert.deepEqual(manual,approved);
  async function movie(){
   const old=await p.$eval('#export-link',n=>n.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const n=document.querySelector('#export-link');return !n.hidden&&n.getAttribute('href')!==old;},{timeout:30000},old);
   const out=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
   return cp.execFileSync(ff,['-v','error','-threads','1','-i',out,'-vf',"select='eq(n,1)+eq(n,10)',format=rgb24",
       '-fps_mode','passthrough','-threads','1','-f','rawvideo','-'],{maxBuffer:W*H*3*2+65536,timeout:15000});
  }
  await open(source.id,1);const baseline=await movie();
  await open(receipt.projectId,1);const copied=await movie();
  await open('motion-manual',1);assert.deepEqual(await movie(),copied);
  assert.ok(!baseline.equals(copied));
  const stride=W*H*3;assert.equal(copied.length,2*stride);
  const bounds=[0,1].map(k=>{
   let min=W, count=0;
   for(let y=480;y<625;y++)for(let x=0;x<1100;x++){
    const i=k*stride+(y*W+x)*3;
    if(copied[i]>55&&copied[i+1]<60&&copied[i+2]<55){min=Math.min(min,x);count++;}
   }
   return {min,count};
  });
  assert.ok(bounds.every(v=>v.count>100)&&bounds[1].min-bounds[0].min>60,JSON.stringify(bounds));
  assert.ok(fs.readFileSync(file(source.id)).equals(original));assert.deepEqual(c.errors,[]);
  console.log('GFX-19: actual native preset dialog and approved copy match saved title and decoded video after reopen. Lower-third motion bounds:',bounds);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
