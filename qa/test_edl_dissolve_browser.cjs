'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {launch}=require('./test_audio_meter_browser.cjs'),{execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const fps=Number(process.env.CUT_STUDIO_EDL_RATE||25);
assert.ok([24,25,30].includes(fps));
(async()=>{
 const c=await launch(),p=c.page;
 try{
   const post=async(route,body,filename)=>{
    const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},body:filename?body:JSON.stringify(body)});
    assert.ok(r.ok,await r.clone().text());return r.json();
   };
   const names=['red','blue'],assets=[];
   for(const name of names){
    const f=path.join(c.store,name+'.mp4');
    execFileSync(ff,['-v','error','-f','lavfi','-i','color='+name+':s=320x180:r='+fps+':d=1','-c:v','libx264','-threads','1',f]);
    assets.push((await post('api/assets',fs.readFileSync(f),path.basename(f))).asset);
   }
   const id='edl-dissolve-reference';
   await post('api/save',{version:1,id,name:id,width:1280,height:720,fps,tracks:[{id:'v',type:'visual'}],assets,clips:[]});
   const test=path.join(c.store,'pair.edl');
   fs.writeFileSync(test,execFileSync('python3',['-B','-c','from qa.test_edl_dissolve import fixture; print(fixture('+fps+'))']));
   const session=await p.createCDPSession(),dl=path.join(c.store,'download');fs.mkdirSync(dl);
   await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dl});
   await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(x=>localStorage.setItem('cutStudioLast',x),id);
   await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(x=>document.querySelector('#project-name').value===x,{},id);
   async function load(f,prior){
    await p.click('#exchange-menu summary');await p.click('[data-action=import-edl]');
    await (await p.$('#exchange-menu input[accept=".edl,text/plain"]')).uploadFile(f);
    await p.waitForSelector('#edl-import-dialog[open]');
    await p.click('#edl-import-dialog button[type=submit]');
    await p.waitForFunction(x=>localStorage.getItem('cutStudioLast')!==x,{},prior);
    return p.evaluate(()=>localStorage.getItem('cutStudioLast'));
   }
   const first=await load(test,id), projectFile=x=>path.join(c.store,'projects',x+'.cutstudio.json');
   const project=JSON.parse(fs.readFileSync(projectFile(first)));
   const timing=d=>d.clips.map(x=>[x.assetId,x.start,x.duration,x.sourceIn,x.transition?.kind,x.transition?.duration]);
   assert.deepEqual(timing(project),[[assets[0].id,0,12/fps,2/fps,undefined,undefined],
     [assets[1].id,8/fps,12/fps,3/fps,'dissolve',Number((4/fps).toFixed(8))]]);
   assert.equal(project.clips[1].transition.fromId,project.clips[0].id);
   assert.deepEqual(project.edlExchange,{fps,recordOrigin:'10:00:00:00',sourceOrigin:'01:00:00:00',
     reels:{[assets[0].id]:'CAM_A',[assets[1].id]:'CAM_B'}});
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind=video]').length===2);
   await p.click('#seek-start');
   for(let i=0;i<10;i++)await p.keyboard.press('ArrowRight');
   await p.waitForFunction(()=>{
    const cv=document.querySelector('#viewer-canvas'),px=cv.getContext('2d').getImageData(cv.width/2,cv.height/2,1,1).data;
    return px[0]>110&&px[0]<145&&px[2]>110&&px[2]<145;
   });
   async function render(){
    const old=await p.$eval('#export-link',n=>n.download);
    await p.click('#project-export');
    await p.waitForFunction(v=>{const a=document.querySelector('#export-link');return !a.hidden&&a.download!==v;},{timeout:45000},old);
    const media=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
    return {
      raw:execFileSync(ff,['-v','error','-xerror','-i',media,'-an','-vf','scale=1:1','-pix_fmt','rgb24','-f','rawvideo','-']),
      digests:execFileSync(ff,['-v','error','-xerror','-i',media,'-map','0:v:0','-f','framemd5','-'],{encoding:'utf8'}),
    };
   }
   const firstRender=await render(),{raw}=firstRender;assert.equal(raw.length,20*3);
   assert.equal(firstRender.digests.split("\n").filter(x=>x&&!x.startsWith("#")).length,20);
   const px=i=>[...raw.subarray(3*i,3*i+3)];
   assert.ok(px(7)[0]>235&&px(8)[0]>235);
   assert.ok(px(9)[0]>170&&px(9)[2]>45,JSON.stringify(px(9)));
   assert.ok(px(10)[0]>110&&px(10)[0]<145&&px(10)[2]>110&&px(10)[2]<145,JSON.stringify(px(10)));
   assert.ok(px(12)[2]>235&&px(13)[2]>235);
   await p.click('#exchange-menu summary');await p.click('[data-action=export-edl]');
   let f;
   for(let i=0;i<75&&!f;i++){f=fs.readdirSync(dl).find(x=>x.endsWith('.edl'));if(!f)await new Promise(r=>setTimeout(r,80));}
   assert.ok(f);
   const exported=path.join(dl,f),body=fs.readFileSync(exported,'utf8');
   assert.match(body,/002\s+CAM_A\s+V\s+C\s+01:00:00:10\s+01:00:00:10\s+10:00:00:08\s+10:00:00:08/);
   assert.match(body,/002\s+CAM_B\s+V\s+D 004\s+01:00:00:03/);
   const second=await load(exported,first),reopened=JSON.parse(fs.readFileSync(projectFile(second)));
   assert.deepEqual(timing(reopened),timing(project));assert.deepEqual(reopened.edlExchange,project.edlExchange);
   assert.deepEqual(await render(),firstRender);
   assert.deepEqual(c.errors,[]);
   console.log('CMX3600 NDF '+fps+'fps real pair: save/reopen, midpoint browser + rendered dissolve, roundtrip origins and reels, all decoded MP4 pixels identical across native renders.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
