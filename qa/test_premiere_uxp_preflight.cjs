const test=require('node:test'),assert=require('node:assert/strict');
const {parseManifest,inspectSelectedMedia,readManifest}=require('../native/premiere-cut-handoff/preflight.js');
const T=8467200000;
function manifest(){
 return {schema:'cut-studio-premiere-picture-cuts-v1',ticksPerSecond:254016000000,ticksPerFrame:T,width:1280,height:720,
  exclusions:['audio','captions','markers','effects','transforms','color','source-paths'],
  sources:[{id:'src1',name:'한글.mov'},{id:'src2',name:'test.mp4'}],
  cuts:[{sourceId:'src1',start:2*T,end:7*T,sourceIn:10*T,sourceOut:15*T},
   {sourceId:'src2',start:11*T,end:19*T,sourceIn:5*T,sourceOut:13*T}]};
}
function item(name,frames=30,fps=30,start=0){
 return {getMediaFilePath:()=>'/private-not-read/'+name,isOffline:()=>false,isSequence:()=>false,
  isMulticamClip:()=>false,isMergedClip:()=>false,getFootageInterpretation:()=>({getFrameRate:()=>fps}),
  getMedia:()=>({getStart:()=>({ticks:String(start)}),getDuration:()=>({ticks:String(frames*T)})})};
}
function host(selected,width=1280){
 const project={getActiveSequence:()=>({getFrameSize:()=>({width,height:720}),
  getSettings:()=>({getVideoFrameRate:()=>({ticksPerFrame:T})})}),
  executeTransaction:()=>assert.fail('no mutation'),importFiles:()=>assert.fail('no import')};
 return {Project:{getActiveProject:()=>project},ProjectUtils:{getSelection:p=>{
  assert.equal(p,project);return {getItems:()=>selected};}},ClipProjectItem:{cast:x=>x}};
}
test('explicit selected imported media match by basename with verified source end and target clock',async()=>{
 const result=await inspectSelectedMedia(JSON.stringify(manifest()),host([item('test.mp4',20),item('한글.mov',18)]));
 assert.deepEqual(result,{sources:[{source:'한글.mov',requiredEndFrame:15,availableFrames:18},
  {source:'test.mp4',requiredEndFrame:13,availableFrames:20}],cuts:2,lastFrame:19,fps:30,width:1280,height:720});
 assert.doesNotMatch(JSON.stringify(result),/private/);
});
test('missing, wrong, duplicate, out of range, nonzero, mixed rate or wrong target refuses',async()=>{
 const doc=JSON.stringify(manifest());
 for(const selection of [[item('한글.mov')],[item('한글.mov'),item('other.mp4')],[item('한글.mov'),item('한글.mov')],
   [item('한글.mov',14),item('test.mp4')],[item('한글.mov',20,60),item('test.mp4')],
   [item('한글.mov',20,30,T),item('test.mp4')]]){
  await assert.rejects(inspectSelectedMedia(doc,host(selection)));
 }
 await assert.rejects(inspectSelectedMedia(doc,host([item('한글.mov'),item('test.mp4')],720)),/해상도/);
});
test('versioned shape excludes path fields or basename paths and refuses non-frame cuts',()=>{
 for(const edit of [d=>d.path='/somewhere',d=>d.sources[0].name='../한글.mov',d=>d.cuts[0].sourceOut+=1]){
  const d=manifest();edit(d);assert.throws(()=>parseManifest(JSON.stringify(d)));
 }
});
test('picker cancellation/size failure never triggers read; byte count matches explicit selected file',async()=>{
 const data=new TextEncoder().encode(JSON.stringify(manifest()));
 const format=Symbol('binary');
 const file={isFile:true,name:'example.json',getMetadata:()=>({size:data.length}),read:({format:chosen})=>{
  assert.equal(chosen,format);return data.buffer;
 }};
 const choose=f=>({getFileForOpening:opts=>{assert.deepEqual(opts,{types:['json'],allowMultiple:false});return f;}});
 assert.equal(await readManifest(choose(null),{binary:format}),null);
 await assert.rejects(readManifest(choose({...file,getMetadata:()=>({size:999999}),read:()=>assert.fail('no read')}),{binary:format}));
 assert.equal(await readManifest(choose(file),{binary:format}),JSON.stringify(manifest()));
});
