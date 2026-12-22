// CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_psd_group_import_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process'),crypto=require('node:crypto');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 const siblings=process.env.CUT_STUDIO_GROUP_SIBLINGS==='1',count=siblings?6:3;
 try{
  const positive=path.join(c.store,'folder.psd'),negative=path.join(c.store,'half-opacity-folder.psd');
  cp.execFileSync('python3',['-B','-c','from qa.test_psd_group_import import fixture; from pathlib import Path; import sys; Path(sys.argv[1]).write_bytes(fixture(siblings=sys.argv[3]=="1")); Path(sys.argv[2]).write_bytes(fixture(folder_opacity=128))',positive,negative,siblings?"1":"0"]);
  let id='psd-folder';
  const saved=()=>path.join(c.store,'projects',id+'.cutstudio.json');
  const response=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
    body:JSON.stringify({version:1,id,name:id,width:1280,height:720,fps:30,assets:[],clips:[],tracks:[{id:'empty',name:'Empty',type:'visual'}]})});
  assert.ok(response.ok);
  const files=()=>fs.readdirSync(path.join(c.store,'media')).sort();
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const open=async(n)=>{
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction((id,n)=>document.querySelector('#project-name').value===id&&document.querySelectorAll('.tl-clip').length===n,{},id,n);
  };
  await open(0);
  const picker='#psd-folder-children-input',dialog='.psd-import-report[open]';
  const select=async(file)=>{
   await p.waitForSelector('#psd-folder-children-button:not([disabled])');
   await (await p.$(picker)).uploadFile(file);
   await p.waitForSelector(dialog);
  };
  const finish=async(filter)=>{
   await p.$eval(dialog+' .psd-report-actions button:'+filter+'-child',n=>n.focus());
   await p.keyboard.press('Enter');await p.waitForSelector(dialog,{hidden:true});
  };
  const initial=files();
  await select(negative);assert.equal(await p.$$eval(dialog+' button',a=>a.length),1);await finish('first');
  assert.deepEqual(files(),initial);
  if(process.env.CUT_STUDIO_PSD_REAL_GROUP){
   const file=process.env.CUT_STUDIO_PSD_REAL_GROUP;
   assert.equal(crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex'),'1aaf572b69f0b0fa7c04b7b3a14c97e310a0c7bbdc06e733c9dd0d0cdcf7df1c');
   await select(file);assert.equal(await p.$$eval(dialog+' button',a=>a.length),1);await finish('first');
   assert.deepEqual(files(),initial);
  }
  await select(positive);
  assert.match(await p.$eval(dialog,n=>n.textContent),/폴더 이름과 소속도 유지해요/);
  assert.equal(await p.$$eval(dialog+' button',a=>a.length),2);
  assert.deepEqual(files(),initial);await finish('first');assert.deepEqual(files(),initial);
  await select(positive);await finish('last');await p.waitForFunction(n=>document.querySelectorAll('.tl-clip').length===n,{},count);
  const save=async()=>{
   const pending=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');assert.equal((await pending).status(),200);return JSON.parse(fs.readFileSync(saved()));
  };
  let doc=await save();
  assert.deepEqual(doc.tracks.map(t=>t.name),siblings?['Empty','Loose yellow','Child red','Child green','Child blue','Child cyan','Loose white']:['Empty','Child red','Child green','Child blue']);
  assert.deepEqual(doc.clips.map(x=>x.opacity),siblings?[1,1,191/255,1,204/255,128/255]:[1,191/255,1]);
  if(siblings){
   const asset=doc.assets.find(a=>a.id===doc.clips[4].assetId);
   const raw=decoded(path.join(c.store,'media',asset.id+'.png')),i=4*(600*1280+1000);
   assert.deepEqual([...raw.subarray(i,i+4)],[0,255,255,0]);
  }
  await open(count);
  const session=await p.createCDPSession();
  function decoded(file){return cp.execFileSync(ff,['-v','error','-threads','1','-i',file,'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});}
  async function pixels(compare=false){
   const dir=fs.mkdtempSync(path.join(c.store,'png-'));await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
   await p.click('#export-frame-png');
   let file;
   for(let i=0;i<100&&!file;i++){file=fs.readdirSync(dir).find(x=>x.endsWith('.png'));if(!file)await new Promise(r=>setTimeout(r,50));}
   assert.ok(file);
   const a=decoded(path.join(dir,file));
   if(compare){
    const source=path.join(dir,'source.png');
    cp.execFileSync('/usr/bin/sips',['-s','format','png',positive,'--out',source]);
    const b=decoded(source);
    assert.equal(a.length,b.length);
    assert.ok(a.every((v,i)=>Math.abs(v-b[i])<=1),'Photoshop composite and native raster tracks differ');
   }
   return [[10,10],[350,200],[640,360]].map(([x,y])=>[...a.subarray(4*(y*1280+x),4*(y*1280+x)+4)]);
  }
  function expect(actual,expected){
   assert.ok(actual.every((px,j)=>px.every((v,k)=>Math.abs(v-expected[j][k])<=1)),JSON.stringify({actual,expected}));
  }
  expect(await pixels(siblings),[siblings?[255,255,64,255]:[255,0,0,255],[159,96,0,255],[79,48,128,255]]);
  if(siblings){
   assert.deepEqual(doc.tracks.filter(t=>t.psdRaster).map(t=>t.psdRaster.folder?.name??null),
                    [null,'Folder only','Folder only','Folder only','Closed group',null]);
   assert.deepEqual(doc.tracks.filter(t=>t.psdRaster).map(t=>t.psdRaster.folder?.closed??null),
                    [null,false,false,false,true,null]);
   assert.match(await p.$eval('.tl-track[data-track-id="'+doc.clips[1].trackId+'"] .tl-track-name',n=>n.title),/Folder only/);
   await p.click('#open-layers');await p.waitForSelector('#layers-overlay[open]');
   const closed=doc.tracks.find(t=>t.psdRaster?.folder?.closed).psdRaster.folder.id;
   await p.$eval('[data-psd-folder-name="'+closed+'"]',n=>{n.value='닫힌 샘플 폴더';n.dispatchEvent(new Event('change',{bubbles:true}));});
   await p.click('#layers-close');doc=await save();
   assert.equal(doc.tracks.find(t=>t.psdRaster?.folder?.closed).psdRaster.folder.name,'닫힌 샘플 폴더');
   const exported=path.join(c.store,'cut-studio-folders.psd');
   await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:c.store});
   await p.click('#psd-folders-export');
   for(let i=0;i<160&&!fs.existsSync(exported);i++)await new Promise(r=>setTimeout(r,50));
   assert.ok(fs.existsSync(exported));
   const out=path.join(c.store,'exported-reference.png'),baseline=path.join(c.store,'original-reference.png');
   cp.execFileSync('/usr/bin/sips',['-s','format','png',exported,'--out',out]);
   cp.execFileSync('/usr/bin/sips',['-s','format','png',positive,'--out',baseline]);
   assert.ok(decoded(out).equals(decoded(baseline)));
   const check=await fetch(c.info+'api/psd/export-folders',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
    body:JSON.stringify({project:{...doc,clips:doc.clips.map((c,i)=>i===1?{...c,rotation:5}:c)},frame:0})});
   assert.equal(check.status,400);
   id='psd-folder-roundtrip';
   assert.ok((await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
    body:JSON.stringify({version:1,id,name:id,width:1280,height:720,fps:30,assets:[],clips:[],tracks:[{id:'empty',name:'Empty',type:'visual'}]})})).ok);
   await open(0);await select(exported);await finish('last');await p.waitForFunction(n=>document.querySelectorAll('.tl-clip').length===n,{},count);
   const next=await save(),folds=t=>({bounds:t.psdRaster?.bounds,folder:t.psdRaster?.folder?.name,closed:t.psdRaster?.folder?.closed});
   assert.deepEqual(next.tracks.map(folds),doc.tracks.map(folds));assert.deepEqual(next.tracks.map(t=>t.name),doc.tracks.map(t=>t.name));
   for(let i=0;i<count;i++){
    const asset=clip=>path.join(c.store,'media',clip.assetId+'.png');
    assert.ok(decoded(asset(next.clips[i])).equals(decoded(asset(doc.clips[i]))));
   }
   await open(count);doc=next;
  }
  const blue=siblings?3:2;
  await p.$eval('.tl-clip[data-clip-id="'+doc.clips[blue].id+'"]',n=>n.focus());await p.keyboard.press('Enter');
  await p.$eval('#inspector [data-clip-field=opacity]',n=>{n.value=0;n.dispatchEvent(new Event('input',{bubbles:true}));n.dispatchEvent(new Event('change',{bubbles:true}));});
  assert.equal((await save()).clips[blue].opacity,0);await open(count);
  expect(await pixels(),[siblings?[255,255,64,255]:[255,0,0,255],[159,96,0,255],[159,96,0,255]]);
  assert.deepEqual(c.errors,[]);
  console.log('PSD group import: '+count+' independent ordered raster tracks, hierarchy consent, decoded PNG and edited opacity after reopen; unsupported groups refused.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
