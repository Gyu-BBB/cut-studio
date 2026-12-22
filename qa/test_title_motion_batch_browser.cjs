const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch(), p=c.page;
 try{
   await p.goto(c.info,{waitUntil:'networkidle0'});await p.click('#project-new');
   await p.type('#new-project-form [name=name]','Motion batch test');
   await p.click('#new-project-form button[type=submit]');await p.click('#title-motion-open');
   const font=await p.$eval('#title-motion-font',e=>e.options[0].value);
   const preset=(revision,text,extra={})=>({schema:'cut-studio.title-motion-template',version:1,revision,name:'Same title',
     settings:{recipe:'lower',text,font,color:'#42ff11',duration:1.2},...extra});
   const make=(id,data)=>{const file=path.join(c.store,id+'.json');fs.writeFileSync(file,typeof data==='string'?data:JSON.stringify(data));return file;};
   const one=make('original-v1',preset(1,'First'));const two=make('colleague-v2',preset(2,'Second'));
   const unavailable=preset(3,'Wrong font');unavailable.settings.font='ZZ Missing Installed Font QQQ';
   const selection=[one,make('data-corrupt','{'),make('unsupported-schema',preset(4,'Bad',{version:2})),make('font',unavailable),
     two,make('conflict',preset(2,'Not overwrite'))];
   const key='cutstudio.titleMotion.library.v1';
   const lib=()=>p.evaluate(k=>JSON.parse(localStorage.getItem(k)||'[]'),key);
   await (await p.$('#title-motion-files')).uploadFile(...selection);
   await p.waitForFunction(()=>document.querySelectorAll('#title-motion-results li').length===6);
   assert.deepEqual(await lib(),[]);
   const inspected=await p.$eval('#title-motion-results',e=>e.textContent);
   assert.match(inspected,/original-v1.json.*r1.*형식 v1/u);
   assert.match(inspected,/colleague-v2.json.*r2.*형식 v1/u);
   assert.match(inspected,/없는 글꼴.*ZZ Missing Installed Font QQQ/u);
   assert.match(inspected,/지원하지 않는 형식/u);
   assert.equal(await p.$$eval('#title-motion-results input',e=>e.length),3);
   let accept=false;p.removeAllListeners('dialog');p.on('dialog',d=>accept?d.accept():d.dismiss());
   await p.click('#title-motion-import');assert.deepEqual(await lib(),[]);
   accept=true;await p.click('#title-motion-import');
   await p.waitForFunction(()=>document.querySelector('#title-motion-results').textContent.includes('저장됨'));
   assert.match(await p.$eval('#title-motion-results',e=>e.textContent),/conflict.json.*이미 있어요/u);
   assert.deepEqual((await lib()).map(e=>[e.name,e.revision,e.settings.text,e.file]),
     [['Same title',1,'First','original-v1.json'],['Same title',2,'Second','colleague-v2.json']]);
   assert.equal(await p.$$eval('.tl-clip[data-kind=text]',e=>e.length),0);
   await p.reload({waitUntil:'networkidle0'});await p.click('#project-new');
   await p.type('#new-project-form [name=name]','Native title from template');
   await p.click('#new-project-form button[type=submit]');await p.click('#title-motion-open');
   const names=await p.$$eval('#title-motion-library option',e=>e.map(x=>x.textContent));
   assert.match(names[1],/Same title · r1 · original-v1.json/u);assert.match(names[2],/Same title · r2 · colleague-v2.json/u);
   await p.select('#title-motion-library','1');await p.click('#title-motion-load');
   assert.equal(await p.$eval('#title-motion-text',e=>e.value),'Second');
   const downloads=path.join(c.store,'title-downloads');fs.mkdirSync(downloads);
   await p.browserContext().setDownloadBehavior({policy:'allow',downloadPath:downloads});
   await p.click('#title-motion-download');
   const downloaded=path.join(downloads,'cut-studio-title-r2.json');
   for(let t=0;t<80&&!fs.existsSync(downloaded);t++)await new Promise(r=>setTimeout(r,50));
   assert.deepEqual(JSON.parse(fs.readFileSync(downloaded,'utf-8')),preset(2,'Second'));
   await p.click('#title-motion-add');await p.waitForSelector('.tl-clip[data-kind=text]');
   await p.click('#project-save');
   await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
   const matching=fs.readdirSync(path.join(c.store,'projects')).map(f=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',f)))).find(x=>x.name==='Native title from template');
   assert.equal(matching.clips[0].text,'Second');assert.equal(matching.clips[0].fontFamily,font);
   assert.equal(matching.clips[0].color,'#42ff11');assert.equal(matching.clips[0].motionKeys.length,4);
   assert.deepEqual(c.errors,[]);
   console.log('PST-12 Mac Chrome: batch/cancel, same name revisions 1+2, duplicate/version/JSON/missing font, persisted filename and settings, native JSON download and editable title save.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
