const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),{createHash}=require('node:crypto'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const external=process.env.CUT_STUDIO_ADOBE_MOGRT_TUTORIAL;
(async()=>{
 const c=await launch(),p=c.page;
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  const files=()=>['projects','media','exports'].map(sub=>{
    const dir=path.join(c.store,sub);
    return fs.existsSync(dir)?fs.readdirSync(dir).sort().map(n=>[n,createHash('sha256').update(fs.readFileSync(path.join(dir,n))).digest('hex')]):[];
  });const initial=files();const requests=[];
  p.on('request',r=>requests.push(r.url()));
  await p.$eval('#mogrt-open',n=>n.focus());await p.keyboard.press('Enter');
  await p.waitForSelector('#mogrt-dialog[open]');
  const filesByName={};
  if(external){
   const entries={
     'Sports Title':'1d4b21c2b84797d086783335b2d1b3711dd21446958a2c8d59150c46559094a0',
     'Sports Lower Third (CSV)':'e943883fcf6512208d9f0f98569e3dc9a351d854bd783667751993a45800b7b8'
   };
   for(const [name,hash] of Object.entries(entries)){
     const entry='Distribution version of MOGRTS/Sports Motion Graphics Package 1080p/Example MOGRTS/'+name+'.mogrt';
     const bytes=cp.execFileSync('/usr/bin/unzip',['-p',external,entry],{maxBuffer:16*1024**2});
     assert.equal(createHash('sha256').update(bytes).digest('hex'),hash);
     filesByName[name]=path.join(c.store,name+'.mogrt');fs.writeFileSync(filesByName[name],bytes);
   }
  }else{
   filesByName['Sports Title']=path.join(c.store,'synthetic.mogrt');
   cp.execFileSync('python3',['-B','-c',"from qa.test_mogrt_inspect import samples,container; import sys; d=samples(); d['capsuleName']='Sports Title'; open(sys.argv[1],'wb').write(container(d))",filesByName['Sports Title']],{cwd:path.resolve(__dirname,'..')});
  }
  async function display(filename,message){
   const reply=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/exchange/mogrt/inspect');
   await (await p.$('#mogrt-file')).uploadFile(filename);
   const response=await reply;
   await p.waitForFunction(s=>document.querySelector('#mogrt-status').textContent.includes(s),{},message);
   return response.status();
  }
  assert.equal(await display(filesByName['Sports Title'],'읽기 전용'),200);
  let report=await p.$eval('#mogrt-report',n=>n.textContent);
  assert.match(report,/Sports Title.*Color Choice슬라이더/);
  if(external){
   assert.match(report,/Text line 1GET TO THE/);assert.match(report,/SolProMedium-Italic/);assert.match(report,/ADBE Box Blur2/);
   assert.equal(await display(filesByName['Sports Lower Third (CSV)'],'2개 컨트롤 선언'),200);
   report=await p.$eval('#mogrt-report',n=>n.textContent);
   assert.match(report,/Spreadsheet미지원 타입 11/);assert.match(report,/\.ai, \.csv/);
  }
  assert.equal(await p.$$('#mogrt-dialog button').then(n=>n.length),1);
  const invalid=path.join(c.store,'ordinary-text.mogrt');fs.writeFileSync(invalid,'No manifest');
  assert.ok(await display(invalid,'지원하지 않아요')>=400);
  assert.equal(await p.$eval('#mogrt-report',n=>n.textContent),'');
  assert.ok(requests.length>0);
  assert.ok(requests.every(url=>new URL(url).origin===new URL(c.info).origin&&new URL(url).pathname==='/api/exchange/mogrt/inspect'),requests);
  assert.deepEqual(files(),initial);assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome: MOGRT declared controls and dependencies read only, invalid file refused, unchanged store'+(external?' / official Adobe title and CSV fixtures':''));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
