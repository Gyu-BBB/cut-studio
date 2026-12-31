// Search and scope rules of the effect browser, and the plan of a selective effect copy.
const assert=require('node:assert/strict');
const B=require('../static/effect-browser.js'),C=require('../static/effect-copy.js');
const items=[
  {id:'video.gaussianBlur',type:'gaussianBlur',kind:'video',names:['가우시안 블러','Gaussian blur'],category:'blur',aliases:'흐림 soft focus',scopes:['source','clip','track','master'],reason:''},
  {id:'audio.eq',type:'eq',kind:'audio',names:['EQ','Equalizer'],category:'tone',aliases:'',scopes:['source','clip','track','master'],reason:''},
  {id:'transition.dissolve',type:'dissolve',kind:'transition',names:['디졸브','Dissolve'],category:'mix',aliases:'',scopes:['clip'],reason:''},
  {id:'video.x',type:'x',kind:'video',names:['없음','Missing'],category:'',aliases:'',scopes:['clip'],reason:'필터가 없어요.'}];
const ids=o=>B.search(items,o).map(i=>i.id);
assert.deepEqual(ids({query:'가우시안블러'}),['video.gaussianBlur']);assert.deepEqual(ids({query:'SOFT blur'}),['video.gaussianBlur']);assert.deepEqual(ids({query:'흐림'}),['video.gaussianBlur']);
assert.deepEqual(ids({kind:'audio'}),['audio.eq']);assert.equal(ids({}).length,4);assert.deepEqual(ids({favorites:new Set(['audio.eq'])}),['audio.eq']);assert.deepEqual(ids({query:'zzz'}),[]);
assert.equal(B.blocked(items[0],'master'),null);assert.ok(B.blocked(items[2],'track'));assert.equal(B.blocked(items[3],'clip')[0],'필터가 없어요.');
assert.deepEqual(B.recentList(['a','b'],'b'),['b','a']);assert.deepEqual(B.strings('[1,"a",null]',9),['a']);assert.deepEqual(B.strings('{',9),[]);

const key=(t,v)=>({t,v,ease:'linear'}),source={id:'s',kind:'video',duration:4,effects:[{type:'a',x:1},{type:'b',x:2}],audioFX:{eq:{enabled:true}},transformKeys:{scale:[key(0,1),key(.5,2)]},motionKeys:[key(0,0),key(1,1)]};
const row=(clip,extra={})=>({clip:{kind:'video',duration:4,...clip},name:clip.id,locked:false,sound:true,...extra});
const three=[row({id:'1'}),row({id:'2',duration:2}),row({id:'3',duration:8,effects:[{type:'z'}]})];
let r=C.plan(source,three,{effects:[1],transform:['scale']});
assert.deepEqual(r.patches.map(p=>p.patch.effects.map(f=>f.type)),[['b'],['b'],['z','b']]);
assert.deepEqual(r.patches[1].patch.transformKeys.scale,source.transformKeys.scale);
assert.notEqual(r.patches[0].patch.effects[0],source.effects[1],'every clip gets its own copy');
r=C.plan(source,three,{effects:[1],transform:['scale'],policy:'time'});
assert.deepEqual(r.patches.map(p=>p.patch.transformKeys.scale[1].t),[.5,1,.25]);
assert.ok(C.plan(source,three,{motion:true,policy:'time'}).reason,'keys that do not fit refuse everything');
assert.ok(C.plan(source,three,{motion:true,policy:'same'}).reason);assert.equal(C.plan(source,three.slice(0,1),{motion:true,policy:'same'}).patches.length,1);
assert.deepEqual(C.plan(source,three,{effects:[0],mode:'replace'}).patches[2].patch.effects.map(f=>f.type),['a']);
assert.ok(C.plan(source,[row({id:'1'},{locked:true})],{effects:[0]}).reason);assert.ok(C.plan(source,[row({id:'1',kind:'audio'})],{effects:[0]}).reason);
assert.ok(C.plan(source,[row({id:'1'},{sound:false})],{units:['eq']}).reason);assert.ok(C.plan(source,[],{effects:[0]}).reason);assert.ok(C.plan(source,three,{}).reason);
assert.ok(C.plan(source,[row({id:'1',effects:Array(7).fill({type:'z'})})],{effects:[0,1]}).reason,'more than eight effects');
console.log('PASS effect browser search and effect copy plans');
