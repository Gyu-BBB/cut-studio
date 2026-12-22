const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync,spawn}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',py='/opt/homebrew/bin/python3';
(async()=>{
 const c=await launch(),p=c.page;
 let restarted,context;
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const headers={'X-Cut-Studio':'local','Content-Type':'application/json'};
  async function json(route,body,status=200){
    const response=await fetch(c.info+route,body===undefined?{}:{method:'POST',headers,body:JSON.stringify(body)});
    assert.equal(response.status,status,await response.clone().text());return response.json();
  }
  async function upload(name,bytes){
    const r=await fetch(c.info+'api/assets',{method:'POST',headers:{...headers,'Content-Type':'application/octet-stream','X-Filename':name},body:bytes});
    assert.equal(r.status,201,await r.clone().text());return (await r.json()).asset;
  }
  const colors=[[33,157,84],[203,32,62],[23,85,204],[222,178,36]],assets=[];
  for(const [i,rgb] of colors.entries()){
    const uri=await p.evaluate(rgb=>{
      const canvas=document.createElement('canvas');canvas.width=320;canvas.height=180;
      const ctx=canvas.getContext('2d');ctx.fillStyle='rgb('+rgb.join(',')+')';ctx.fillRect(0,0,320,180);
      return canvas.toDataURL().split(',')[1];
    },rgb);
    assets.push(await upload('native-'+i+'.png',Buffer.from(uri,'base64')));
  }
  const wav=execFileSync(ff,['-v','error','-f','lavfi','-i','sine=frequency=369:sample_rate=48000','-t','0.4','-f','wav','-']);
  assets.push(await upload('owned-tone.wav',wav));
  const id='nest-native-fixture',store='api/nested-native/',projectFile=path.join(c.store,'projects',id+'.cutstudio.json');
  const image=(id,i,start,frames)=>({id,trackId:'v',kind:'image',assetId:assets[i].id,start:start/30,duration:frames/30});
  const nested=(id,startFrame,sourceFrame,lengthFrames)=>({id,startFrame,sourceFrame,lengthFrames,kind:'sequence',sequenceId:'child'});
  const project={id,version:1,name:'Native fixture',width:1280,height:720,fps:30,assets,tracks:[
    {id:'v',name:'Visual',type:'visual',customNote:{untouched:true}},{id:'a',name:'Audio',type:'audio'}],
    clips:[image('intro',0,0,2),image('ending',3,10,2),{id:'tone',trackId:'a',kind:'audio',assetId:assets[4].id,start:0,duration:.4}],
    futureExtension:{preserve:['before','after']},nestedTimeline:{version:1,projectId:id,trackId:'v',fps:30,
      instances:[nested('left',2,1,2),nested('right',7,0,3)],children:[{
        id:'child',durationFrames:3,items:[{id:'still',kind:'media',assetId:assets[1].id,startFrame:0,sourceFrame:0,lengthFrames:3}]
      }]}};
  const before=await json(store+'save',{project,expectedRevision:null});
  const originalBytes=fs.readFileSync(projectFile);
  assert.deepEqual((await json(store+id)).project,project);
  assert.ok(!(await json('api/projects')).projects.some(pr=>pr.id===id));
  await json('api/project/'+id,undefined,400);await json('api/relink/'+id,undefined,400);
  await json('api/package/export',project,400);await json('api/exchange/export',project,400);
  await json('api/render-range',project,400);await json('api/save',project,400);
  const {nestedTimeline,...ordinary}=project;await json('api/save',ordinary,400);
  assert.deepEqual(fs.readFileSync(projectFile),originalBytes);
  const mcp=execFileSync(py,['-c',[
    'import sys;from mcp_read_store import ProjectStore,ReadFault',
    's=ProjectStore(sys.argv[1])',
    'try: s.get_timeline(sys.argv[2])',
    'except ReadFault as e: print(str(e))'
  ].join('\n'),c.store,id],{env:{...process.env,PYTHONPATH:'.',PYTHONDONTWRITEBYTECODE:'1'}}).toString().trim();
  assert.equal(mcp,'INVALID_PROJECT');
  async function render(revision,expected,refresh=true){
    if(refresh){await p.waitForSelector('#refresh:not([disabled])');await p.click('#refresh');}
    await p.waitForFunction(rev=>document.querySelector('#revision').dataset.revision===rev&&document.querySelector('#preview').readyState>=2,{timeout:30000},revision);
    const urls=await p.evaluate(()=>[document.querySelector('video').currentSrc,document.querySelector('#download').href]);
    assert.equal(new URL(urls[0]).pathname,new URL(urls[1]).pathname);
    const source=path.join(c.store,'exports',decodeURIComponent(new URL(urls[0]).pathname.split('/').pop()));
    const browser=[];
    for(const [f,rgb] of expected){
      const color=await p.evaluate(async f=>{
        const video=document.querySelector('#preview');
        const at=(f+.2)/30;
        if(Math.abs(video.currentTime-at)>1e-6){
          const done=new Promise((resolve,reject)=>{
            const timer=setTimeout(()=>reject(Error('Seek timeout')),4000);
            video.addEventListener('seeked',()=>{clearTimeout(timer);resolve();},{once:true});
          });
          video.currentTime=at;await done;
        }
        const canvas=document.createElement('canvas');canvas.width=canvas.height=1;
        const ctx=canvas.getContext('2d');ctx.drawImage(video,640,360,1,1,0,0,1,1);
        return [...ctx.getImageData(0,0,1,1).data].slice(0,3);
      },f);
      assert.ok(rgb.every((v,i)=>Math.abs(v-color[i])<=(rgb.some(Boolean)?20:2)),JSON.stringify({browser:true,f,rgb,color}));
      browser.push([f,color]);
    }
      const raw=execFileSync(ff,['-v','error','-i',source,'-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','-']);
      assert.equal(raw.length,12*12);
      for(const [f,rgb] of expected)
        assert.ok(rgb.every((v,i)=>Math.abs(v-raw[f*12+i])<=5),JSON.stringify({f,rgb,got:[...raw.subarray(f*12,f*12+3)]}));
      const audio=execFileSync(ff,['-v','error','-i',source,'-map','0:a:0','-c:a','pcm_s16le','-f','s16le','-']);
      assert.ok(audio.length>19000);
      assert.ok(audio.subarray(8000,16000).some(v=>v!==0));
      console.log('Preview browser RGB',browser);
      return audio;
  }
  await p.goto(c.info+'nested-native-view.html?id='+id,{waitUntil:'networkidle0'});
  const originalAudio=await render(before.revision,[[0,colors[0]],[2,colors[1]],[4,[0,0,0]],[7,colors[1]],[11,colors[3]]]);
  const next=structuredClone(project);
  next.nestedTimeline.children[0].items[0].assetId=assets[2].id;
  next.nestedTimeline.instances[0].startFrame=3;
  next.nestedTimeline.instances[0].sourceFrame=0;
  await json(store+'save',{project:next,expectedRevision:null},400);
  assert.deepEqual(fs.readFileSync(projectFile),originalBytes);
  const oldSrc=await p.$eval('#preview',v=>v.currentSrc);
  assert.equal(await p.$$eval('#parent-rows [data-kind="nested"]',rows=>rows.length),2);
  assert.equal(await p.$$eval('#parent-rows [data-kind="ordinary"] input',rows=>rows.length),0);
  const field=async(selector,value)=>p.$eval(selector,(node,value)=>{
    node.value=value;node.dispatchEvent(new Event('input',{bubbles:true}));
  },value);
  await field('[data-clip-id="left"] [data-field="startFrame"]',3);
  await field('[data-clip-id="left"] [data-field="sourceFrame"]',0);
  await p.select('[data-child-item="still"] [data-field="assetId"]',assets[2].id);
  assert.deepEqual(fs.readFileSync(projectFile),originalBytes);
  await p.click('#save-project');
  await p.waitForFunction(()=>document.querySelector('#revision').dataset.revision&&
    !document.querySelector('#refresh').disabled&&document.querySelector('#preview').readyState>=2);
  const after=await json(store+id);
  assert.deepEqual(after.project,next);assert.notEqual(after.graphRevision,before.graphRevision);
  await json(store+'render',{id,expectedRevision:before.revision},400);
  const newAudio=await render(after.revision,[[0,colors[0]],[2,[0,0,0]],[3,colors[2]],[4,colors[2]],[5,[0,0,0]],[7,colors[2]],[11,colors[3]]],false);
  assert.deepEqual(newAudio,originalAudio);
  assert.notEqual(await p.$eval('#preview',v=>v.currentSrc),oldSrc);
  await p.reload({waitUntil:'networkidle0'});await p.click('#refresh');
  await p.waitForFunction(rev=>document.querySelector('#revision').dataset.revision===rev&&!document.querySelector('#refresh').disabled,{},after.revision);
  assert.equal(await p.$eval('[data-clip-id="left"] [data-field="startFrame"]',x=>x.valueAsNumber),3);
  assert.equal(await p.$eval('[data-clip-id="left"] [data-field="sourceFrame"]',x=>x.valueAsNumber),0);
  assert.equal(await p.$eval('[data-clip-id="right"] [data-field="startFrame"]',x=>x.valueAsNumber),7);
  assert.equal(await p.$eval('[data-child-item="still"] [data-field="assetId"]',x=>x.value),assets[2].id);
  await field('[data-clip-id="left"] [data-field="startFrame"]',4);
  const otherWindow=structuredClone(next);otherWindow.name='Another revision';
  const concurrent=await json(store+'save',{project:otherWindow,expectedRevision:after.revision});
  const bytes=fs.readFileSync(projectFile);
  await p.click('#save-project');
  await p.waitForFunction(()=>document.querySelector('#status').textContent.includes('바뀌었어요')&&!document.querySelector('#refresh').disabled);
  assert.equal(await p.$eval('[data-clip-id="left"] [data-field="startFrame"]',x=>x.valueAsNumber),4);
  assert.deepEqual(fs.readFileSync(projectFile),bytes);
  assert.equal((await json(store+id)).revision,concurrent.revision);
  const unsafe=structuredClone(next);
  unsafe.nestedTimeline.children[0].items[0].assetId=assets[4].id;
  await json(store+'save',{project:unsafe,expectedRevision:concurrent.revision},400);
  assert.deepEqual(fs.readFileSync(projectFile),bytes);
  await p.goto(c.info+'nested-workbench.html',{waitUntil:'networkidle0'});
  const recipe={width:1280,height:720,assetIds:assets.slice(0,4).map(a=>a.id),
    graph:{version:1,fps:30,rootId:'root',nodes:[
      {id:'root',durationFrames:12,items:[{id:'opening',kind:'media',assetId:assets[0].id,startFrame:0,sourceFrame:0,lengthFrames:2},
        ...next.nestedTimeline.instances,{id:'closing',kind:'media',assetId:assets[3].id,startFrame:10,sourceFrame:0,lengthFrames:2}]},
      ...next.nestedTimeline.children]}};
  const input=path.join(c.store,'workbench.json');fs.writeFileSync(input,JSON.stringify(recipe));
  await (await p.$('#open')).uploadFile(input);
  await p.waitForFunction(()=>!document.querySelector('#publish-native').disabled);
  await p.click('#publish-native');
  await p.waitForFunction(()=>new URL(document.querySelector('#native-view-link').href).searchParams.has('id'));
  const issued=await p.$eval('#native-view-link',a=>new URL(a.href).searchParams.get('id'));
  assert.notEqual(issued,id);
  const copy=(await json(store+issued)).project;
  assert.deepEqual(copy.nestedTimeline.instances,next.nestedTimeline.instances);
  assert.deepEqual(copy.clips.map(row=>row.id),['opening','closing']);
  await json('api/project/'+issued,undefined,400);
  assert.deepEqual(fs.readFileSync(projectFile),bytes);
  const legacy={...ordinary,id:'native-entry-ordinary',name:'Ordinary source'};
  await json('api/save',legacy);
  const ordinaryPath=path.join(c.store,'projects',legacy.id+'.cutstudio.json');
  const ordinaryBytes=fs.readFileSync(ordinaryPath);
  const older=new Date(Date.now()-10000);fs.utimesSync(projectFile,older,older);
  // Stop the old application, then use a new process and clean browser
  // context with just the saved project store and no prior last-project state.
  await json('api/shutdown',{});
  restarted=spawn(process.env.PYTHON||'python3',[path.resolve(__dirname,'../server.py'),'--port','0'],{
    env:{...process.env,CUT_STUDIO_DATA:c.store,PYTHONDONTWRITEBYTECODE:'1'}
  });
  restarted.stderr.pipe(process.stderr);
  const local=await new Promise((resolve,reject)=>{
    let line='';
    const time=setTimeout(()=>reject(Error('Restart timeout')),20000);
    restarted.stdout.on('data',data=>{
      line+=data;
      const url=line.match(/http:\/\/127\.0\.0\.1:\d+\//);
      if(url){clearTimeout(time);resolve(url[0]);}
    });
    restarted.once('error',error=>{clearTimeout(time);reject(error);});
  });
  context=await p.browser().createBrowserContext();
  const fresh=await context.newPage();
  const freshErrors=[];fresh.on('pageerror',error=>freshErrors.push(error.message));
  await fresh.goto(local,{waitUntil:'networkidle0'});
  await fresh.evaluate(id=>localStorage.setItem('cutStudioLast',id),legacy.id);
  await fresh.reload({waitUntil:'networkidle0'});
  await fresh.waitForFunction(()=>document.querySelector('#project-name').value==='Ordinary source');
  await fresh.$eval('#project-name',input=>{input.value='Unsaved ordinary source';input.dispatchEvent(new Event('change',{bubbles:true}));});
  await fresh.waitForFunction(()=>document.title.startsWith('● Unsaved ordinary source'));
  await fresh.click('#project-open');
  await fresh.waitForFunction(()=>document.querySelectorAll('#protected-project-list a').length===2);
  assert.deepEqual(await fresh.$$eval('#protected-project-list a',rows=>rows.map(a=>a.dataset.projectId)),[issued,id]);
  const stamps=await fresh.$$eval('#protected-project-list time',stamps=>stamps.map(t=>Date.parse(t.dateTime)));
  assert.ok(stamps[0]>stamps[1]);
  assert.ok(!(await fresh.$$eval('#project-list button',buttons=>buttons.map(b=>b.textContent))).some(t=>t.includes('Another revision')));
  const opening=new Promise(resolve=>fresh.once('popup',resolve));
  await fresh.click('#protected-project-list a[data-project-id="'+id+'"]');
  const protectedTab=await opening;
  assert.ok(new URL(protectedTab.url()).searchParams.get('id')===id);
  await protectedTab.waitForFunction(()=>!document.querySelector('#protected-edit').hidden&&!document.querySelector('#refresh').disabled);
  assert.equal(await protectedTab.$eval('[data-clip-id="left"] [data-field="startFrame"]',x=>x.valueAsNumber),3);
  assert.equal(await protectedTab.$eval('[data-child-item="still"] [data-field="assetId"]',x=>x.value),assets[2].id);
  assert.equal(await protectedTab.$eval('#preview',v=>v.hidden),true);
  assert.match(await fresh.title(),/^● Unsaved ordinary source/);
  assert.deepEqual(fs.readFileSync(ordinaryPath),ordinaryBytes);
  assert.deepEqual(fs.readFileSync(projectFile),bytes);
  assert.deepEqual(freshErrors,[]);
  assert.deepEqual(c.errors,[]);
  console.log('Protected project catalog verified after application restart and fresh Chromium context. Newest first, protected tab has saved parent/child, ordinary project remains dirty.');
  console.log('Native nested save/reopen and actual H.264: independent placements, shared child, exact sampled gaps/end and identical decoded program audio, unsupported paths refused.');
 }finally{
  if(context)await context.close();
  if(restarted&&restarted.exitCode===null&&restarted.signalCode===null)
    await new Promise(resolve=>{restarted.once('close',resolve);restarted.kill('SIGINT');});
  await c.cleanup();
 }
})().catch(e=>{console.error(e);process.exitCode=1;});
