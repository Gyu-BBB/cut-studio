'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {plan}=require('../static/region-extract.js');const clone=p=>JSON.parse(JSON.stringify(p));
function fixture(fps=30){
 const c=(id,track,start,length,src,kind='video',assetId='video')=>({id,trackId:track,kind,assetId,start:start/fps,duration:length/fps,sourceIn:src/fps,opacity:.75,brightness:.1,fadeIn:0,fadeOut:0,maskShape:'none',maskFeather:0,maskInvert:false,endX:null,endY:null});
 return {version:1,id:'p',fps,width:720,height:720,tracks:[{id:'v',type:'visual',name:'Picture'},{id:'a',type:'audio',name:'Audio'},{id:'other',type:'visual',name:'Other',locked:true,syncRipple:true}],assets:[{id:'video',type:'video',duration:20},{id:'audio',type:'audio',duration:20}],clips:[c('left','v',0,15,5),c('inside','v',16,4,30),c('right','v',20,15,40),c('later','v',40,5,70),c('audio-span','a',2,35,10,'audio','audio'),c('audio-later','a',45,5,60,'audio','audio'),c('other-video','other',0,40,10)],markers:[{id:'keep',name:'Marker',time:5/fps}],exportRange:{in:10/fps,out:30/fps},projectNotes:[{id:'note',frame:5,text:'Keep'}],projectMetadata:{author:'Keep',includeInExport:false}};
}
const shape=(p,fps)=>p.clips.map(c=>[c.id,c.trackId,Math.round(c.start*fps),Math.round(c.duration*fps),Math.round(c.sourceIn*fps)]);
const ids={v:'new-v',a:'new-a'};
test('five clocks: active checked video/audio, crossing and contained clips, later −20, untouched locked sync other',()=>{
 for(const fps of [24,25,30,50,60]){const p=fixture(fps),before=clone(p),r=plan(p,['v','a'],ids);assert.equal(r.error,undefined);assert.equal(r.length,20);
  assert.deepEqual(shape(r,fps),[['left','v',0,10,5],['right','v',10,5,50],['later','v',20,5,70],['audio-span','a',2,8,10],['new-a','a',10,7,38],['audio-later','a',25,5,60],['other-video','other',0,40,10]]);
  assert.deepEqual(r.changes.find(c=>c.id==='inside').kept,[]);assert.deepEqual(r.changes.find(c=>c.id==='audio-span').kept,[{id:'audio-span',start:2,end:10,sourceIn:10},{id:'new-a',start:10,end:17,sourceIn:38}]);
  assert.deepEqual(r.clips.at(-1),p.clips.at(-1));assert.equal(r.clips[1].opacity,.75);assert.deepEqual(p,before);
 }
});
test('two independent splits require distinct new IDs; selected one only never auto-includes sync tracks',()=>{
 const p=fixture();p.clips=p.clips.filter(c=>!['inside','right'].includes(c.id));p.clips[0].duration=35/30;const r=plan(p,['v','a'],ids);
 assert.deepEqual(r.changes.find(c=>c.id==='left').kept.map(x=>x.id),['left','new-v']);assert.deepEqual(r.changes.find(c=>c.id==='audio-span').kept.map(x=>x.id),['audio-span','new-a']);
 const one=plan(p,['v'],{v:'new-v'});assert.deepEqual(one.clips.filter(c=>c.trackId==='a'),p.clips.filter(c=>c.trackId==='a'));assert.deepEqual(one.clips.at(-1),p.clips.at(-1));
 assert.deepEqual(plan(p,['v','a'],{v:'same',a:'same'}),{error:'identity'});
});
test('exact boundaries, closing an empty gap only, tail-derived extent without explicit blank schema',()=>{
 const p=fixture();p.exportRange={in:35/30,out:40/30};const r=plan(p,['v'],{v:'new-v'});assert.deepEqual(r.changes.map(x=>x.id),['later']);assert.equal(Math.round(r.clips.find(c=>c.id==='later').start*30),35);
 p.exportRange={in:40/30,out:45/30};const tail=plan(p,['v'],{v:'new-v'});assert.deepEqual(tail.changes,[{id:'later',trackId:'v',before:[40,45],kept:[]}]);assert.equal(Math.max(...tail.clips.filter(c=>c.trackId==='v').map(c=>Math.round((c.start+c.duration)*30))),35);
 const q=fixture();q.exportRange={in:16/30,out:20/30};const exact=plan(q,['v'],{v:'new-v'});assert.deepEqual(exact.changes.map(x=>[x.id,x.kept.map(k=>k.start)]),[['inside',[]],['right',[16]],['later',[36]]]);
});
test('atomic refusals and untouched input',()=>{
 const cases=[['locked',p=>p.tracks[1].locked=true],['special',p=>p.clips[0].avPeerId='audio-span'],['special',p=>p.clips.at(-1).avPeerId='left'],['special',p=>p.clips[0].ratePercent=200],['special',p=>p.clips[0].transition={fromId:'x'}],['special',p=>p.clips[0].fadeIn=.1],['special',p=>p.clips[0].motionKeys=[]],['special',p=>p.clips[0].unknown=0],['special',p=>p.clips[0].opacity='0.75'],['special',p=>p.clips.at(-1).trackMatte={}],['special',p=>p.tracks[2].role='caption'],['special',p=>p.clipGroups=[]],['special',p=>p.version=2],['geometry',p=>p.clips[0].start=.5/30],['source',p=>p.assets[0].duration=.1],['overlap',p=>p.clips[1].start=14/30],['range',p=>p.exportRange.out=10.5/30],['range',p=>p.exportRange.out=99/30],['range',p=>p.exportRange={in:50/30,out:50/30+1/30}]];
 for(const [why,edit] of cases){const p=fixture();edit(p);const before=clone(p);assert.deepEqual(plan(p,['v','a'],ids),{error:why});assert.deepEqual(p,before);}
 const empty=fixture();empty.exportRange={in:45/30,out:50/30};assert.deepEqual(plan(empty,['v'],{v:'new-v'}),{error:'empty'});
 assert.deepEqual(plan(fixture(),['v','a'],{v:'left',a:'new-a'}),{error:'identity'});assert.deepEqual(plan(fixture(),['v','v'],{v:'new-v'}),{error:'target'});assert.deepEqual(plan(fixture(),['v','other'],{v:'new-v',other:'new-other'}),{error:'locked'});
});
test('static served UI queue-first, existing range and no implicit Lift dependency',()=>{
 const read=n=>fs.readFileSync(path.join(__dirname,'..',n),'utf8'),server=read('server.py'),editor=read('static/editor.js'),html=read('static/index.html'),source=read('static/region-extract.js');
 assert.match(server,/UI_ASSETS = \{'render-queue\.js'[^\n]*'range-edit\.js','region-lift\.js','region-extract\.js','precision-edit\.js'/);assert.match(server,/if route\[1:\] in UI_ASSETS:return self\.file/);
 assert.ok(html.indexOf('/range-edit.js')<html.indexOf('/region-extract.js')&&html.indexOf('/region-extract.js')<html.indexOf('/editor.js'));
 assert.ok(editor.includes('window.CutStudioRangeEdit?.plan({'));assert.ok(editor.includes('renderQueue.start('));
 assert.match(editor,/commit:result=>\{\s*mutate\(\(\)=>\{project\.clips=result\.clips;if\(!project\.clips\.some\(c=>c\.id===selected\)\)selected=null;releaseAll\(\);\s*features\.emit\('ripple',[^;]+\);\},\s*\{'insert-gap':[^;]+\);refreshMarkers\(\);regionLift\.refresh\(\);/);
 assert.ok(source.includes('JSON.stringify(selected())!==JSON.stringify(s.trackIds)'));assert.ok(source.includes('JSON.stringify(s.p)!==s.base'));assert.ok(source.includes('JSON.stringify(result)!==JSON.stringify(s.plan)'));assert.doesNotMatch(source,/CutStudioRegionLift|syncRipple.*targets/);
 assert.ok(editor.includes("regionLift.refresh();regionExtract.refresh();$('marks-dialog').showModal()"));
});
