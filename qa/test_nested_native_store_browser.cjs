const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',py='/opt/homebrew/bin/python3';
(async()=>{
 const c=await launch(),p=c.page;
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
  async function render(revision,expected){
    const {id:item}=await json(store+'render',{id,expectedRevision:revision},202);
    for(let i=0;i<180;i++){
      const r=await json('api/render/'+item);
      assert.notEqual(r.state,'failed',r.error);
      if(r.state!=='complete'){await new Promise(r=>setTimeout(r,150));continue;}
      const source=path.join(c.store,'exports',r.filename);
      const raw=execFileSync(ff,['-v','error','-i',source,'-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','-']);
      assert.equal(raw.length,12*12);
      for(const [f,rgb] of expected)
        assert.ok(rgb.every((v,i)=>Math.abs(v-raw[f*12+i])<=5),JSON.stringify({f,rgb,got:[...raw.subarray(f*12,f*12+3)]}));
      const audio=execFileSync(ff,['-v','error','-i',source,'-map','0:a:0','-c:a','pcm_s16le','-f','s16le','-']);
      assert.ok(audio.length>19000);
      assert.ok(audio.subarray(8000,16000).some(v=>v!==0));
      return audio;
    }
    throw Error('render timeout');
  }
  const originalAudio=await render(before.revision,[[0,colors[0]],[2,colors[1]],[4,[0,0,0]],[7,colors[1]],[11,colors[3]]]);
  const next=structuredClone(project);
  next.nestedTimeline.children[0].items[0].assetId=assets[2].id;
  next.nestedTimeline.instances[0].startFrame=3;
  await json(store+'save',{project:next,expectedRevision:null},400);
  assert.deepEqual(fs.readFileSync(projectFile),originalBytes);
  const after=await json(store+'save',{project:next,expectedRevision:before.revision});
  await json(store+'render',{id,expectedRevision:before.revision},400);
  await p.reload({waitUntil:'networkidle0'});
  const reopened=await json(store+id);
  assert.deepEqual(reopened.project,next);assert.equal(reopened.revision,after.revision);
  assert.notEqual(reopened.graphRevision,before.graphRevision);
  const bytes=fs.readFileSync(projectFile);
  const newAudio=await render(after.revision,[[0,colors[0]],[2,[0,0,0]],[3,colors[2]],[4,colors[2]],[5,[0,0,0]],[7,colors[2]],[11,colors[3]]]);
  assert.deepEqual(newAudio,originalAudio);
  const unsafe=structuredClone(next);
  unsafe.nestedTimeline.children[0].items[0].assetId=assets[4].id;
  await json(store+'save',{project:unsafe,expectedRevision:after.revision},400);
  assert.deepEqual(fs.readFileSync(projectFile),bytes);
  assert.deepEqual(c.errors,[]);
  console.log('Native nested save/reopen and actual H.264: independent placements, shared child, exact sampled gaps/end and identical decoded program audio, unsupported paths refused.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
