// Pure rules of the effect scopes and the preview bypass.
const assert=require('node:assert/strict');
const S=require('../static/effect-scopes.js'),B=require('../static/preview-bypass.js');
const clip=(id,start,duration,blendMode)=>({id,trackId:'v',kind:'image',assetId:'a',start,duration,blendMode});
const shape=clips=>S.layerGroups(clips).map(g=>[g.mode,g.clips.map(c=>c.id)]);
// The same cases as qa/test_track_layers_pure.py: preview and export must split a track alike.
assert.deepEqual(shape([clip('a',0,2),clip('b',1,2)]),[['normal',['a','b']]]);
assert.deepEqual(shape([clip('a',0,2),clip('m',1,.5,'multiply'),clip('c',2,1)]),[['normal',['a','c']],['multiply',['m']]]);
assert.deepEqual(shape([clip('a',0,2),clip('m',1,.5,'multiply'),clip('c',1.2,1)]),[['normal',['a']],['multiply',['m']],['normal',['c']]]);
assert.deepEqual(shape([clip('p',0,1,'screen'),clip('q',.5,1,'screen')]),[['screen',['p']],['screen',['q']]]);
assert.deepEqual(shape([clip('p',0,1,'screen'),clip('q',1,1,'screen')]),[['screen',['p','q']]]);
assert.deepEqual(shape([]),[]);

const project=()=>({tracks:[{id:'v',type:'visual'},{id:'w',type:'visual',role:'caption'},{id:'s',type:'audio'}],assets:[{id:'a',type:'image'},{id:'t',type:'audio'},{id:'m',type:'video'}],clips:[clip('c1',0,1)]});
const blur={type:'gaussianBlur',enabled:true,x:3,y:3},p=project();
S.store(p,'master',null,{effects:[blur]});S.store(p,'track','v',{effects:[blur]});S.store(p,'source','a',{effects:[blur]});
assert.equal(S.stackOf(p,'source','a').effects.length,1);assert.equal(S.stackOf(p,'track','v').effects[0],blur);
S.moveSource(p,'a','m');assert.deepEqual(Object.keys(p.binEffects),['m']);S.moveSource(p,'m',null);
S.store(p,'master',null,null);S.store(p,'track','v',null);
assert.deepEqual(p,project(),'an unused scope leaves no data');
assert.equal(S.cleaned({enabled:true,effects:[]}),null);assert.equal(S.cleaned({enabled:false,effects:[]}),null);
assert.deepEqual(S.cleaned({enabled:true,effects:[blur]}),{effects:[blur]});
assert.ok(S.refusal(p,'track','w',{effects:[blur]}));assert.ok(S.refusal(p,'track','s',{effects:[blur]}));assert.equal(S.refusal(p,'track','s',{audioFX:{}}),null);
assert.ok(S.refusal(p,'source','a',{audioFX:{}}));assert.ok(S.refusal(p,'source','a',{effects:[{type:'centeredVignette'}]}));assert.ok(S.refusal(p,'source','zz',{}));
assert.ok(S.refusal(p,'master',null,{effects:Array(9).fill(blur)}));assert.equal(S.refusal(p,'master',null,{effects:Array(8).fill(blur)}),null);
const w=project();S.store(w,'track','s',{audioFX:{}});assert.equal(S.warnings(w,'track','s').length,0);
w.tracks[0].audioSolo=true;assert.equal(S.warnings(w,'track','s').length,1);w.tracks[2].muted=true;assert.equal(S.warnings(w,'track','s').length,1);
S.store(w,'master',null,{enabled:false,audioFX:{}});w.tracks.forEach(t=>{t.muted=true;});assert.equal(S.warnings(w,'master',null).length,2);
assert.deepEqual(S.rounded({a:[1.0000001,.1234567]}),{a:[1,.12346]});

// Bypass: one of two equal effects, one scope, everything; captures never see it.
const state={all:false,off:new Set()},rows=[blur,{type:'photoGray'},{...blur,x:9}];
assert.deepEqual(B.kept(state,'clip','c',rows),rows);
state.off.add(B.key('clip','c','gaussianBlur',1));assert.deepEqual(B.kept(state,'clip','c',rows),rows.slice(0,2));assert.deepEqual(B.kept(state,'clip','d',rows),rows);
state.off.add(B.key('track','v'));assert.deepEqual(B.kept(state,'track','v',rows),[]);
state.all=true;assert.deepEqual(B.kept(state,'clip','d',rows),[]);
assert.deepEqual(B.visible(state,'clip','c',rows,{}),rows,'export ignores the bypass');assert.deepEqual(B.visible(state,'clip','c',rows,{before:true}),[]);
assert.equal(B.place(130),100);assert.equal(B.place(NaN),50);assert.equal(B.moved(50,'ArrowLeft',false),49);assert.equal(B.moved(50,'PageUp',false),60);assert.equal(B.moved(3,'Home',false),0);assert.equal(B.moved(50,'a',false),null);
console.log('PASS effect scopes and preview bypass');
