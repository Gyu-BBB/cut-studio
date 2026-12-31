'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {plan}=require('../static/region-lift.js');
const clone=p=>JSON.parse(JSON.stringify(p));
function fixture(fps=30){
 const c=(id,track,start,length,src,kind='video',assetId='video')=>({id,trackId:track,kind,assetId,start:start/fps,duration:length/fps,sourceIn:src/fps,opacity:.75,brightness:.1,fadeIn:0,fadeOut:0,maskShape:'none',maskFeather:0,maskInvert:false,endX:null,endY:null});
 return {version:1,id:'p',fps,width:720,height:720,tracks:[{id:'target',type:'visual',name:'Picture'},{id:'other',type:'audio',name:'Other',locked:true}],assets:[{id:'video',type:'video',duration:20},{id:'audio',type:'audio',duration:20}],clips:[c('left','target',0,15,5),c('inside','target',16,4,30),c('right','target',20,15,40),c('later','target',40,5,70),c('other-audio','other',0,40,10,'audio','audio')],markers:[{id:'keep',name:'Marker',time:5/fps}],exportRange:{in:10/fps,out:30/fps},projectNotes:[{id:'note',frame:5,text:'Keep'}],projectMetadata:{author:'Keep',includeInExport:false}};
}
const shape=(p,fps)=>p.clips.map(c=>[c.id,c.trackId,Math.round(c.start*fps),Math.round(c.duration*fps),Math.round(c.sourceIn*fps)]);
test('five clocks: crossing boundaries, full removal, later gap and other locked track unchanged',()=>{
 for(const fps of [24,25,30,50,60]){const p=fixture(fps),before=clone(p),r=plan(p,'target','new-id');assert.equal(r.error,undefined);
  assert.deepEqual(shape(r,fps),[['left','target',0,10,5],['right','target',30,5,50],['later','target',40,5,70],['other-audio','other',0,40,10]]);
  assert.deepEqual(r.changes.map(c=>[c.id,c.before,c.kept.map(x=>[x.id,x.start,x.end,x.sourceIn])]),[['left',[0,15],[['left',0,10,5]]],['inside',[16,20],[]],['right',[20,35],[['right',30,35,50]]]]);
  assert.deepEqual(r.clips[2],p.clips[3]);assert.deepEqual(r.clips[3],p.clips[4]);assert.equal(r.clips[1].opacity,.75);assert.equal(r.clips[1].brightness,.1);assert.deepEqual(p,before);
 }
});
test('two remaining pieces, original and new stable IDs and source window, exact adjacent non-target',()=>{
 const p=fixture();p.clips=p.clips.filter(c=>!['inside','right'].includes(c.id));p.clips[0].duration=35/30;const r=plan(p,'target','new-id');
 assert.deepEqual(shape(r,30),[['left','target',0,10,5],['new-id','target',30,5,35],['later','target',40,5,70],['other-audio','other',0,40,10]]);
 assert.deepEqual(r.changes[0].kept.map(x=>x.id),['left','new-id']);assert.equal(r.clips[1].opacity,p.clips[0].opacity);assert.deepEqual(r.clips[2],p.clips[1]);
 const exact=fixture();exact.exportRange={in:16/30,out:20/30};assert.deepEqual(plan(exact,'target','new-id').changes.map(c=>c.id),['inside']);
});
test('audio, image, static title basic source rules',()=>{
 const p=fixture();p.tracks[1].locked=false;const r=plan(p,'other','new-id');assert.deepEqual(shape(r,30).slice(-2),[['other-audio','other',0,10,10],['new-id','other',30,10,40]]);
 const img=fixture();img.assets.push({id:'still',type:'image'});img.clips[0]={...img.clips[0],kind:'image',assetId:'still',sourceIn:0};assert.equal(plan(img,'target','new-id').clips[0].sourceIn,0);
 const title=fixture();const c=title.clips[0];delete c.assetId;Object.assign(c,{kind:'text',sourceIn:0,text:'Title',fontSize:20});assert.equal(plan(title,'target','new-id').clips[0].text,'Title');
});
test('strict refusal and input untouched',()=>{
 const cases=[['locked',p=>p.tracks[0].locked=true],['special',p=>p.clips[0].avPeerId='other-audio'],['special',p=>p.clips[4].avPeerId='left'],['special',p=>p.clips[0].ratePercent=200],['special',p=>p.clips[0].transition={fromId:'x'}],['special',p=>p.clips[0].fadeIn=.1],['special',p=>p.clips[0].motionKeys=[]],['special',p=>p.clips[0].unknown=0],['special',p=>p.clips[0].opacity='0.75'],['special',p=>p.clips[0].rotation=181],['special',p=>p.clips[4].trackMatte={}],['special',p=>p.tracks[1].role='caption'],['special',p=>p.clipGroups=[]],['special',p=>p.version=2],['geometry',p=>p.clips[0].start=.5/30],['source',p=>p.assets[0].duration=.1],['overlap',p=>p.clips[1].start=14/30],['range',p=>p.exportRange.out=10.5/30],['range',p=>p.exportRange.out=99/30],['empty',p=>p.exportRange={in:35/30,out:40/30}]];
 for(const [why,edit] of cases){const p=fixture();edit(p);const before=clone(p);assert.deepEqual(plan(p,'target','new-id'),{error:why});assert.deepEqual(p,before);}
 assert.deepEqual(plan(fixture(),'target','left'),{error:'identity'});assert.deepEqual(plan(fixture(),'missing','new-id'),{error:'target'});
});
test('static native allowlist, preview and stale checked one mutation, old range/queue unaffected',()=>{
 const read=n=>fs.readFileSync(path.join(__dirname,'..',n),'utf8'),server=read('server.py'),editor=read('static/editor.js'),html=read('static/index.html'),source=read('static/region-lift.js');
 assert.match(server,/UI_ASSETS = \{'render-queue\.js'[^\n]*'range-edit\.js','region-lift\.js','region-extract\.js','precision-edit\.js'/);assert.match(server,/if route\[1:\] in UI_ASSETS:return self\.file/);
 assert.ok(html.indexOf('/range-edit.js')<html.indexOf('/region-lift.js')&&html.indexOf('/region-lift.js')<html.indexOf('/editor.js'));
 assert.ok(editor.includes("window.CutStudioRangeEdit?.plan({"));assert.ok(editor.includes('renderQueue.start('));
 assert.match(editor,/commit:result=>\{\s*mutate\(\(\)=>\{project\.clips=result\.clips;activeTrack=result\.trackId;if\(!project\.clips\.some\(c=>c\.id===selected\)\)selected=null;releaseAll\(\);\},\['구간 들어내기','Lift range'\]\);refreshMarkers\(\);regionExtract\.refresh\(\);/);
 assert.ok(source.includes('getProject()!==s.p||getRevision()!==s.rev||select.value!==s.target||JSON.stringify(s.p)!==s.base'));assert.ok(source.includes('JSON.stringify(result)!==JSON.stringify(s.plan)'));assert.ok(source.includes("box.closest('dialog').addEventListener('close',()=>clear())"));
 assert.ok(editor.includes("regionLift.refresh();regionExtract.refresh();$('marks-dialog').showModal()"));
});
