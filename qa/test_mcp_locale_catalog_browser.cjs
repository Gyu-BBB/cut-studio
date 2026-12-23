const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');
(async()=>{
 const c=await launch(),p=c.page;
 try{
   const selectors={
     language:['#ui-language','aria-label'],newProject:['#project-new span'],openProject:['#project-open span'],
     saveProject:['#project-save span'],media:['#media-heading'],programMonitor:['#viewer-heading'],
     properties:['#properties-heading'],timeline:['#timeline-heading'],undo:['#undo','aria-label'],redo:['#redo','aria-label'],
     split:['#split-clip span'],remove:['#delete-clip span'],text:['#add-text span'],
     importedMedia:['#asset-list','aria-label'],projectName:['label[for=project-name]'],projectActions:['.top-actions','aria-label']
   };
   const snapshot=()=>p.evaluate(s=>({
     language:document.querySelector('#ui-language').value,
     docLanguage:document.documentElement.lang,
     options:[...document.querySelector('#ui-language').options].map(o=>o.value),
     storage:localStorage.getItem('cutStudioLanguage'),
     labels:Object.entries(s).map(([id,[selector,attr]])=>({id,label:attr?document.querySelector(selector).getAttribute(attr):document.querySelector(selector).textContent.trim()}))
   }),selectors);
   await p.goto(c.info,{waitUntil:"networkidle0"});

   const ko=await snapshot();
   assert.equal(ko.language,'ko');assert.equal(ko.docLanguage,'ko');assert.equal(ko.storage,null);
   await p.select('#ui-language','en');const en=await snapshot();
   assert.equal(en.language,'en');assert.equal(en.docLanguage,'en');assert.equal(en.storage,'en');
   await p.reload({waitUntil:'networkidle0'});assert.deepEqual(await snapshot(),en);
   const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON||'/opt/homebrew/bin/python3';
   const reports=JSON.parse(execFileSync(python,['-B','-m','qa.test_mcp_locale_catalog','--browser',c.store],{
      encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:45000}));
   for(const [native,r] of [[ko,reports[0]],[en,reports[1]]]){
      assert.deepEqual(native.labels,r.labels);assert.deepEqual(native.options,r.supportedLanguages);
      assert.equal(native.language,r.language);assert.equal(r.defaultLanguage,'ko');
      assert.equal(r.persistence,'browser_local_storage_if_available');
      assert.equal(r.readsLivePreferences,false);assert.equal(r.changesPreferences,false);
   }
   assert.deepEqual(await snapshot(),en);
   await p.select('#ui-language','ko');await p.reload({waitUntil:'networkidle0'});
   assert.deepEqual(await snapshot(),{...ko,storage:'ko'});
   // Unknown persisted locale falls back to Korean.
   await p.evaluate(()=>localStorage.setItem('cutStudioLanguage','invalid'));
   await p.reload({waitUntil:'networkidle0'});assert.equal((await snapshot()).language,'ko');
   assert.deepEqual(c.errors,[]);
   console.log('UI-02/03: default Korean, English & Korean selections persisted, 16 real native labels per language match SDK; preferences unaffected by SDK');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
