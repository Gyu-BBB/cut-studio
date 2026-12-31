'use strict';
// Replace a source for all three instances or one of them; refuse a short file or another clock.
const test=require('node:test'),assert=require('node:assert/strict');
const {plan,together,sourceEnd,commit}=require('../static/asset-replace.js');
const asset=(id,more={})=>({id,name:id+'.mp4',type:'video',width:1920,height:1080,duration:4,hasAudio:true,...more});
const facts=(more={})=>({type:'video',duration:4,width:1920,height:1080,hasAudio:true,rate:'25/1',sampleRate:48000,...more});
function fixture(){
  const recipe=[{sourceIn:.4,effects:[{type:'gaussianBlur',enabled:true,radius:3}],opacity:.6},{sourceIn:1,ratePercent:50,x:.2,transformKeys:[{frame:0,scale:1}]},{sourceIn:0,fadeIn:.2,fadeOut:.8,crop:{left:.1}}];
  return {version:1,id:'p',name:'P',fps:25,width:1920,height:1080,assets:[asset('old'),asset('bin')],
    tracks:[{id:'v1',name:'V1',type:'visual'},{id:'v2',name:'V2',type:'visual'}],
    clips:recipe.map((r,i)=>({id:'c'+i,assetId:'old',kind:'video',trackId:i<2?'v1':'v2',start:i*3,duration:2,...r})),
    mediaBin:{folders:[{id:'f',name:'F'}],assignments:{old:'f'}},sequences:[{id:'s',clips:[{assetId:'old',sourceIn:0,duration:1}]}],matte:{assetId:'old'},notes:'old'};
}
const recipes=p=>p.clips.map(({assetId,...rest})=>rest);
const run=(more={})=>{const project=more.project??fixture();return [project,plan({project,oldId:'old',asset:asset('new'),facts:{before:facts(),after:facts()},...more,project})];};

test('a same-length source replaces all three instances and every other use; the recipe stays',()=>{
  const [p,r]=run(),before=JSON.stringify(p),next={...p,...r.fields};
  assert.deepEqual(r.errors,[]);assert.equal(r.clips,3);assert.deepEqual(next.clips.map(c=>c.assetId),['new','new','new']);assert.deepEqual(recipes(next),recipes(p));
  assert.deepEqual(next.assets.map(a=>a.id),['new','bin']);assert.deepEqual(next.mediaBin.assignments,{new:'f'});
  assert.equal(next.sequences[0].clips[0].assetId,'new');assert.equal(next.matte.assetId,'new');assert.equal(JSON.stringify(p),before);
});
test('one instance changes alone; the old source stays registered',()=>{
  const [p,r]=run({clipIds:['c1']}),next={...p,...r.fields};
  assert.deepEqual(next.clips.map(c=>c.assetId),['old','new','old']);assert.deepEqual(recipes(next),recipes(p));
  assert.deepEqual(next.assets.map(a=>a.id),['old','new','bin']);assert.deepEqual(next.mediaBin.assignments,{old:'f',new:'f'});assert.equal(next.matte.assetId,'old');
});
test('a source that is already in the bin is used as it is',()=>{
  const [p,r]=run({asset:asset('bin')}),next={...p,...r.fields};
  assert.ok(next.clips.every(c=>c.assetId==='bin'));assert.equal(next.assets,p.assets);assert.equal(next.mediaBin,p.mediaBin);
});
test('too short, another clock, another type or missing sound is refused with a reason and changes nothing',()=>{
  const refused=(more,expected)=>{const [,r]=run(more);assert.equal(r.fields,null);assert.deepEqual([...new Set(r.errors.map(e=>e.id))],expected);return r.errors;};
  const short=asset('new',{duration:2}),shortFacts={before:facts(),after:facts({duration:2})};
  assert.deepEqual(refused({asset:short,facts:shortFacts},['short']).map(e=>[e.clipId,e.frames]),[['c0',10]]);
  refused({facts:{before:facts(),after:facts({rate:'30/1'})}},['rate']);
  refused({facts:{before:facts({rate:'30000/1001'}),after:facts({rate:'30/1'})}},['rate']);
  assert.deepEqual(run({facts:{before:facts({rate:'25/1'}),after:facts({rate:'2500/100'})}})[1].errors,[]);
  refused({asset:asset('new',{type:'image'}),facts:{before:facts(),after:facts({type:'image',rate:null})}},['type']);
  const sound=fixture();sound.clips[2].kind='audio';refused({project:sound,facts:{before:facts(),after:facts({hasAudio:false})}},['sound']);
  const locked=fixture();locked.tracks[1].locked=true;assert.deepEqual(refused({project:locked},['locked']).map(e=>e.clipId),['c2']);
  const nested=fixture();nested.sequences[0].clips[0].duration=9;refused({project:nested},['elsewhere']);
  refused({clipIds:['missing']},['selection']);refused({asset:asset('old')},['selection']);
});
test('clamp shortens only the clips that do not fit and keeps fades inside them',()=>{
  const project=fixture();project.clips[2]={...project.clips[2],sourceIn:1.5};delete project.clips[1].transformKeys;
  const short={asset:asset('new',{duration:2}),facts:{before:facts(),after:facts({duration:2})},mode:'clamp',project};
  const [p,r]=run(short),next={...p,...r.fields};
  assert.deepEqual(r.errors,[]);assert.deepEqual(r.changes,[{clipId:'c0',before:50,after:40},{clipId:'c2',before:50,after:12}]);
  assert.deepEqual(next.clips.map(c=>[c.start,c.duration]),[[0,1.6],[3,2],[6,.48]]);assert.deepEqual([next.clips[2].fadeIn,next.clips[2].fadeOut],[.2,.24]);
  const keyed=fixture();keyed.clips[0].transformKeys=[{frame:0}];assert.deepEqual(run({...short,project:keyed})[1].errors.map(e=>[e.id,e.clipId]),[['timed','c0']]);
  const outside=fixture();outside.clips[0].sourceIn=2.5;assert.deepEqual(run({...short,project:outside})[1].errors.map(e=>e.id),['outside']);
});
test('linked sound and group members follow the clip',()=>{
  const p=fixture();p.clips[0].avPeerId='c2';p.clips[2].avPeerId='c0';p.clipGroups=[{id:'g',members:[{clipId:'c0',assetId:'old'},{clipId:'c1',assetId:'old'}]}];
  assert.deepEqual(together(p,'c0'),['c0','c2']);assert.deepEqual(run({project:p,clipIds:['c0']})[1].errors.map(e=>e.id),['linked']);
  const next={...p,...run({project:p,clipIds:together(p,'c0')})[1].fields};
  assert.deepEqual(next.clips.map(c=>c.assetId),['new','old','new']);assert.deepEqual(next.clipGroups[0].members.map(m=>m.assetId),['new','old']);
});
test('the edit is one undo step; grouped projects take it as a permitted group change',()=>{
  const calls=[],host=version=>({project:{version},mutate(step,label){calls.push(['mutate',label]);step();},mutateGrouped(step,allow,label){calls.push(['grouped',allow,label]);step();}});
  const plain=host(1),grouped=host(2);commit(plain,{clips:[1]},'L');commit(grouped,{clips:[2]},'L');
  assert.deepEqual(calls,[['mutate','L'],['grouped',true,'L']]);assert.deepEqual([plain.project.clips,grouped.project.clips],[[1],[2]]);
});
test('source range in project frames',()=>{
  assert.equal(sourceEnd({sourceIn:.4,duration:2},25),60);assert.equal(sourceEnd({sourceIn:1,duration:2,ratePercent:50},25),50);assert.equal(sourceEnd({sourceIn:0,duration:9,freezeAt:1},25),26);
});
