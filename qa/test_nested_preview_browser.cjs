const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg', py='/opt/homebrew/bin/python3', w=1280,h=720;
const wait=()=>new Promise(r=>setTimeout(r,100));
(async()=>{
 const c=await launch(),p=c.page,headers={'X-Cut-Studio':'local','Content-Type':'application/json'};
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function post(route,body){
   return fetch(c.info+route,{method:'POST',headers,body:JSON.stringify(body)});
  }
  async function upload(name,bytes){
    const r=await fetch(c.info+'api/assets',{method:'POST',headers:{...headers,'Content-Type':'application/octet-stream','X-Filename':name},body:bytes});
    assert.ok(r.ok,await r.clone().text());return (await r.json()).asset;
  }
  const colors=[[32,163,84],[208,32,64],[24,89,208],[228,182,27]], assets=[], original=[];
  for(const [i,color] of colors.entries()){
    const b64=await p.evaluate(rgb=>{
      const e=document.createElement('canvas');e.width=320;e.height=180;
      const g=e.getContext('2d');g.fillStyle='rgb('+rgb.join(',')+')';g.fillRect(0,0,320,180);return e.toDataURL().split(',')[1];
    },color);
    const b=Buffer.from(b64,'base64');original.push(b);assets.push(await upload('nest-'+i+'.png',b));
  }
  const existing={version:1,id:'nest-test-unrelated',name:'Unrelated work',width:w,height:h,fps:30,
    tracks:[{id:'v',name:'Base',type:'visual'}],assets:[assets[0]],clips:[{id:'x',trackId:'v',kind:'image',assetId:assets[0].id,start:0,duration:.5}]};
  assert.ok((await post('api/save',existing)).ok);
  const projectDir=path.join(c.store,'projects'),unrelated=path.join(projectDir,existing.id+'.cutstudio.json'),originalProject=fs.readFileSync(unrelated);
  const cut=(id,asset,start,length)=>({id,kind:'media',assetId:asset.id,startFrame:start,sourceFrame:0,lengthFrames:length});
  const nest=(id,start)=>({id,kind:'sequence',sequenceId:'child',startFrame:start,sourceFrame:0,lengthFrames:3});
  const graph={version:1,fps:30,rootId:'root',nodes:[
    {id:'root',durationFrames:12,items:[cut('intro',assets[0],0,2),nest('left',2),nest('right',7),cut('outro',assets[3],10,2)]},
    {id:'child',durationFrames:3,items:[cut('interior',assets[1],0,3)]}
  ]};
  const recipe={graph,width:w,height:h,assetIds:assets.map(a=>a.id)};
  const oldRecipe=path.join(c.store,'nested-before.json'),newRecipe=path.join(c.store,'nested-after.json');
  fs.writeFileSync(oldRecipe,JSON.stringify(recipe));
  const projectFiles=()=>fs.readdirSync(projectDir).filter(x=>x.endsWith('.cutstudio.json')).sort();
  async function snapshot(raw){
    const files=projectFiles();
    const r=await post('api/nested-preview',raw);
    assert.ok(r.ok,await r.clone().text());
    const payload=await r.json();assert.equal(payload.previewOnly,true);
    assert.deepEqual(projectFiles(),files);assert.deepEqual(fs.readFileSync(unrelated),originalProject);
    return payload;
  }
  const before=await snapshot(JSON.parse(fs.readFileSync(oldRecipe)));
  assert.equal((await snapshot(JSON.parse(fs.readFileSync(oldRecipe)))).project.id,before.project.id);
  assert.equal(before.project.tracks[0].locked,true);
  assert.deepEqual(before.project.clips.map(c=>Math.round(c.start*30)),[0,2,7,10]);
  assert.notEqual(before.project.clips[1].id,before.project.clips[2].id);
  // Use the existing ordinary snapshot save only inside this QA workspace.
  async function open(project){
    const save=await post('api/save',project);assert.ok(save.ok,await save.clone().text());
    await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),project.id);await p.reload({waitUntil:'networkidle0'});
    await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{timeout:7000},project.name);
  }
  const points=[0,2,5,7,10,11],black=[0,0,0],rgbBefore=[colors[0],colors[1],black,colors[1],colors[3],colors[3]];
  const rgbAfter=[colors[0],colors[2],black,colors[2],colors[3],colors[3]];
  function near(got,want,tol,label){
    assert.ok(got.every((p,i)=>p.every((v,j)=>Math.abs(v-want[i][j])<=tol)),JSON.stringify({label,got,want}));
  }
  async function sampleBrowser(expected){
    const observed=[];
    for(const [i,frame] of points.entries()){
      await p.click('#seek-start');await p.evaluate(()=>document.activeElement.blur());
      for(let j=0;j<frame;j++)await p.keyboard.press('ArrowRight');
      await p.waitForFunction(rgb=>{
        const g=document.querySelector('#viewer-canvas').getContext('2d');
        const a=g.getImageData(640,360,1,1).data;
        return rgb.every((v,k)=>Math.abs(v-a[k])<=1);
      },{timeout:4500},expected[i]);
      observed.push(await p.$eval('#viewer-canvas',canvas=>[...canvas.getContext('2d').getImageData(640,360,1,1).data].slice(0,3)));
    }
    near(observed,expected,1,'browser preview');return observed;
  }
  async function render(project){
    const start=await post('api/render',project);assert.equal(start.status,202,await start.clone().text());
    const {id}=await start.json();
    for(let i=0;i<150;i++){
      const r=await (await fetch(c.info+'api/render/'+id)).json();
      assert.notEqual(r.state,'failed',r.error);
      if(r.state==='complete'){
        const output=path.join(c.store,'exports',r.filename);
        const raw=execFileSync(ff,['-v','error','-i',output,'-frames:v','12','-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','-']);
        assert.equal(raw.length,12*2*2*3);
        return points.map(f=>[...raw.subarray(f*12,f*12+3)]);
      }
      await wait();
    }
    throw Error('render did not complete');
  }
  await open(before.project);const viewerBefore=await sampleBrowser(rgbBefore);
  const aviBefore=await render(before.project);near(aviBefore,viewerBefore,5,'pre-edit MP4');
  const beforePath=path.join(projectDir,before.project.id+'.cutstudio.json'),snapshotBytes=fs.readFileSync(beforePath);
  // Modify the shared child once through the pure revision-checked model,
  // writing only a new synthetic graph artifact in this QA workspace.
  execFileSync(py,['-c',[
    'import json,sys,pathlib',
    'import nested_sequences as ns',
    'old,new,asset,revision=sys.argv[1:]',
    'd=json.loads(pathlib.Path(old).read_text())',
    'caps={k:d["graph"]["fps"]*60 for k in d["assetIds"]}',
    'before=ns.parse(d["graph"],caps)',
    'child=before.nodes["child"].document()',
    'child["items"][0]["assetId"]=asset',
    'd["graph"]=ns.replace_child(before,child,revision,caps).document()',
    'pathlib.Path(new).write_text(json.dumps(d))'
  ].join(';'),oldRecipe,newRecipe,assets[2].id,before.graphRevision],{env:{...process.env,PYTHONPATH:'.'}});
  assert.deepEqual(JSON.parse(fs.readFileSync(oldRecipe)),recipe);
  const after=await snapshot(JSON.parse(fs.readFileSync(newRecipe)));
  assert.notEqual(after.graphRevision,before.graphRevision);assert.notEqual(after.project.id,before.project.id);
  assert.deepEqual(after.project.clips.map(c=>[c.id,c.start,c.duration]),before.project.clips.map(c=>[c.id,c.start,c.duration]));
  assert.deepEqual(after.project.clips.map(c=>c.assetId),[assets[0].id,assets[2].id,assets[2].id,assets[3].id]);
  await open(after.project);const viewerAfter=await sampleBrowser(rgbAfter);
  const aviAfter=await render(after.project);near(aviAfter,viewerAfter,5,'updated MP4');
  for(const i of [0,2,4,5])assert.deepEqual(viewerAfter[i],viewerBefore[i]);
  assert.deepEqual(fs.readFileSync(beforePath),snapshotBytes);assert.deepEqual(fs.readFileSync(unrelated),originalProject);
  for(let i=0;i<assets.length;i++)assert.deepEqual(fs.readFileSync(path.join(c.store,'media',assets[i].id+'.png')),original[i]);
  const wav=path.join(c.store,'not-supported.wav');
  execFileSync(ff,['-v','error','-f','lavfi','-i','sine=frequency=400:sample_rate=48000','-t','0.2',wav]);
  const audio=await upload('not-supported.wav',fs.readFileSync(wav));
  const rejected=await post('api/nested-preview',{...recipe,assetIds:[...recipe.assetIds,audio.id]});
  assert.equal(rejected.status,400);assert.match((await rejected.json()).error,/오디오/);
  assert.deepEqual(c.errors,[]);
  console.log('CUT-17 read-only projection Mac Chrome/H.264: child updates both fixed parent instances; unchanged original recipe, prior snapshots, and source bytes.',{aviBefore,aviAfter});
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
