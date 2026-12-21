// Mac: node qa/test_media_bin_browser.cjs (uses the shared isolated Chrome launcher)
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
(async()=> {
 const c=await launch(),p=c.page;
 try{
  const image=execFileSync(ff,['-v','error','-f','lavfi','-i','color=c=purple:s=64x36:r=1','-frames:v','1','-c:v','png','-f','image2pipe','-']);
  const post=async(url,body,file)=>{
    const r=await fetch(c.info+url,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',
      ...(file?{'X-Filename':encodeURIComponent(file)}:{})},body:file?body:JSON.stringify(body)});
    const result=await r.json();assert.ok(r.ok,JSON.stringify(result));return result;
  };
  const list=[];
  for(let block=0;block<100;block+=8){
    list.push(...await Promise.all(Array.from({length:Math.min(8,100-block)},(_,k)=>{
      const i=block+k,name=i===37?'동행-FOCUS-Café-037.png':'Scene-'+String(i).padStart(3,'0')+'.png';
      return post('api/assets',image,name).then(d=>d.asset);
    })));
  }
  const doc={id:'media-bin-qa',version:1,name:'Media Bin QA',width:1280,height:720,fps:30,tracks:[{id:'v1',name:'Video',type:'visual'}],
     assets:list,clips:[]};
  await post('api/save',doc);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(()=>localStorage.setItem('cutStudioLast','media-bin-qa'));
  await p.reload({waitUntil:'networkidle0'});
  const cards=async n=>p.waitForFunction(n=>document.querySelectorAll('#asset-list .asset-card').length===n,{timeout:8000},n);
  await cards(100);
  assert.equal(await p.$eval('#media-bin-search',n=>n.getAttribute('aria-label')),'미디어 이름 검색');
  const search=async q=>p.$eval('#media-bin-search',(e,q)=>{e.value=q;e.dispatchEvent(new Event('input',{bubbles:true}));},q);
  await search('fOcUs-Cafe\u0301–absent');await cards(0);
  assert.match(await p.$eval('#asset-list',e=>e.textContent),/맞는 미디어가 없어요/);
  await search('fOcUs-Cafe\u0301');await cards(1);
  assert.equal(await p.$eval('#asset-list .asset-name',e=>e.textContent),'동행-FOCUS-Café-037.png');
  const stableId=list[37].id,stableUrl=list[37].url;
  await p.click('#asset-list .asset-info');
  await p.waitForSelector('#source-overlay[open]');
  assert.equal(await p.$eval('#source-name',e=>e.textContent),'동행-FOCUS-Café-037.png');
  await p.click('#source-close');
  await p.click('#asset-list .asset-add');
  await p.waitForSelector('.tl-clip.kind-image');
  assert.equal(await p.$eval('.tl-clip-label',n=>n.textContent),'동행-FOCUS-Café-037.png');
  await p.click('#media-bin-clear');await cards(100);
  const manage=()=>p.click('#media-bin-manage');
  const close=()=>p.click('#media-bin-close');
  const choose=async(sel,id)=>p.select(sel,id);
  const named=async(s)=>p.$eval('#media-bin-name',(node,value)=>{node.value=value;},s);
  const folder=async(folderName)=>p.$eval('#media-bin-managed',(n,v)=>Array.from(n.options).find(o=>o.textContent===v)?.value,folderName);
  await manage();
  await named('촬영 A');await p.click('#media-bin-add');
  const folderA=await folder('촬영 A');assert.ok(folderA);
  await named('Review');await p.click('#media-bin-add');
  const review=await folder('Review');assert.ok(review);
  await named('review');await p.click('#media-bin-add');
  assert.match(await p.$eval('.media-bin-message',e=>e.textContent),/같은 이름/);
  await choose('#media-bin-target',folderA);
  const box=id=>'#media-bin-files input[data-asset-id="'+id+'"]';
  await p.click(box(stableId));
  await p.click(box(list[4].id));
  await p.click('#media-bin-move');
  assert.match(await p.$eval('.media-bin-message',e=>e.textContent),/2개/);
  await close();
  await choose('#media-bin-folder',folderA);await cards(2);
  assert.equal(await p.$eval('#media-bin-count',n=>n.textContent),'2 / 100개 표시');
  await search('동행');await cards(1);
  await p.click('#media-bin-clear');await cards(2);
  // Real browser file import with a selected folder creates membership without changing the source path.
  const local=path.join(c.store,'new-camera.png');fs.writeFileSync(local,image);
  await (await p.$('#media-input')).uploadFile(local);
  await cards(3);
  await p.waitForFunction(()=>Array.from(document.querySelectorAll('#asset-list .asset-name')).some(n=>n.textContent==='new-camera.png'));
  const fresh=await p.$$eval('#asset-list .asset-card',rows=>rows.find(row=>row.querySelector('.asset-name').textContent==='new-camera.png').dataset.assetId);
  await manage();await choose('#media-bin-managed',folderA);
  await named('촬영본');await p.click('#media-bin-rename');
  assert.equal(await folder('촬영본'),folderA);
  await choose('#media-bin-target',review);
  await p.click(box(list[4].id));await p.click('#media-bin-move');
  await close();await cards(2);
  await p.click('#project-save');
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요')&&!document.querySelector('#project-save').disabled);
  const disk=JSON.parse(fs.readFileSync(path.join(c.store,'projects/media-bin-qa.cutstudio.json'),'utf8'));
  assert.equal(disk.assets.length,101);
  assert.equal(disk.clips[0].assetId,stableId);
  assert.equal(disk.assets.find(a=>a.id===stableId).url,stableUrl);
  assert.deepEqual(disk.mediaBin.assignments,{[list[4].id]:review,[stableId]:folderA,[fresh]:folderA});
  const fetched=await fetch(new URL(stableUrl,c.info));assert.ok(fetched.ok);
  assert.deepEqual(Buffer.from(await fetched.arrayBuffer()),image);
  await p.reload({waitUntil:'networkidle0'});
  await cards(101);
  await choose('#media-bin-folder',review);await cards(1);
  await choose('#media-bin-folder',folderA);await cards(2);
  assert.equal(await p.$eval('.tl-clip-label',n=>n.textContent),'동행-FOCUS-Café-037.png');
  await p.select('#ui-language','en');
  assert.equal(await p.$eval('#media-bin-search',n=>n.getAttribute('aria-label')),'Search media names');
  assert.equal(await p.$eval('#media-bin-folder',n=>n.value),folderA);
  await manage();await choose('#media-bin-managed',folderA);await p.click('#media-bin-remove');
  assert.match(await p.$eval('.media-bin-message',n=>n.textContent),/still available/);
  await close();
  await cards(101);
  await choose('#media-bin-folder','unfiled');await cards(100);
  assert.ok(await p.$('#asset-list .asset-card[data-asset-id="'+stableId+'"]'));
  assert.equal(await p.$eval('.tl-clip-label',n=>n.textContent),'동행-FOCUS-Café-037.png');
  assert.deepEqual(c.errors,[]);
  console.log('PASS Mac Chrome media bin: 100-name search and clear, source/timeline operation, batch move, folder filtering, import into folder, safe rename/delete, same ID/URL/bytes after move, save/reopen and Korean/English.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
