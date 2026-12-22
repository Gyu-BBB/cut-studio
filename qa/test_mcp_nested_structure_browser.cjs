const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const img=await p.evaluate(()=>{
   const canvas=document.createElement('canvas');canvas.width=160;canvas.height=90;
   const ctx=canvas.getContext('2d');ctx.fillStyle='cyan';ctx.fillRect(0,0,160,90);
   return canvas.toDataURL().split(',')[1];
  });
  const upload=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':'application/octet-stream','X-Filename':'owned-static-cyan.png'},body:Buffer.from(img,'base64')});
  assert.ok(upload.ok,await upload.clone().text());
  const asset=(await upload.json()).asset;
  const id='nest-native-sdk-browser', secret='PRIVATE_STRUCT_TITLE';
  const nest=(id,startFrame,sourceFrame,lengthFrames)=>({id,startFrame,sourceFrame,lengthFrames,kind:'sequence',sequenceId:'parent-private'});
  const project={id,name:secret,version:1,width:1280,height:720,fps:30,assets:[asset],
   tracks:[{id:'v1',name:'Private track',type:'visual'}],clips:[{id:'opening',kind:'image',assetId:asset.id,trackId:'v1',start:0,duration:2/30}],
   nestedTimeline:{version:1,projectId:id,fps:30,trackId:'v1',instances:[nest('left-private',2,1,2),nest('right-private',7,0,3)],
   children:[{id:'parent-private',durationFrames:3,items:[
    {id:'child-instance-private',kind:'sequence',sequenceId:'child-private',startFrame:0,sourceFrame:0,lengthFrames:3}]},
    {id:'child-private',durationFrames:3,items:[{id:'private-leaf',kind:'media',assetId:asset.id,startFrame:0,sourceFrame:0,lengthFrames:3}]}]}};
  const response=await fetch(c.info+'api/nested-native/save',{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':'application/json'},body:JSON.stringify({project,expectedRevision:null})});
  assert.ok(response.ok,await response.clone().text());const saved=await response.json();
  const file=path.join(c.store,'projects',id+'.cutstudio.json'),before=fs.readFileSync(file);
  const wire=execFileSync(py,['-B','qa/test_mcp_nested_structure.py','--browser-bridge',c.store,id],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8'});
  for(const token of [secret,asset.id,'left-private','child-private',c.store])assert.ok(!wire.includes(token),token);
  const summary=JSON.parse(wire);
  const jobs=[];p.on('request',r=>{if(r.url().includes('/api/nested-native/render'))jobs.push(r.url());});
  await p.goto(c.info+'nested-native-view.html?id='+id,{waitUntil:'networkidle0'});
  await p.waitForSelector('#protected-edit:not([hidden])',{visible:true});
  const actual=await (await fetch(c.info+'api/nested-native/'+id)).json();
  assert.equal(summary.revision,actual.revision);assert.equal(summary.graphRevision,saved.graphRevision);
  assert.equal(summary.graphRevision,actual.graphRevision);
  const placementRows=await p.$$eval('#parent-rows [data-kind=nested]',rows=>rows.map(row=>{
   const n=field=>row.querySelector('[data-field='+field+']').valueAsNumber;
   const s=n('startFrame'),src=n('sourceFrame'),l=n('lengthFrames');
   return {startFrame:s,endFrameExclusive:s+l,sourceInFrame:src,sourceOutFrameExclusive:src+l};
  }));
  assert.deepEqual(placementRows,summary.placements);
  assert.equal(await p.$$eval('#parent-rows [data-kind=ordinary]',rows=>rows.length),summary.ordinaryClipCount);
  assert.equal(await p.$$eval('#child-rows fieldset',rows=>rows.length),summary.childSequenceCount);
  assert.equal(summary.resolvedLeafCount,2);assert.equal(summary.maximumExpandedLeafDepth,2);
  assert.equal(summary.physicalSourcesChecked,false);
  assert.deepEqual(jobs,[]);assert.deepEqual(fs.readFileSync(file),before);assert.deepEqual(c.errors,[]);
  console.log('CUT-17 Mac Chrome true protected save/open: native revisions, placement windows and child counts match official SDK structure; zero render jobs.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
