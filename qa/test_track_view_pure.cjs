// Track view settings: 8 and 16 tracks, fold and unfold, saved layout, limits.
'use strict';
const assert=require('node:assert/strict');
const {MIN,MAX,PROJECT_LIMIT,TRACK_LIMIT,parse,format,viewOf,change}=require('../static/track-view.js');
const plain={height:'normal',collapsed:false,thumbs:true,wave:true};

// KDL-CUT-11: eight tracks, each with its own height, folding and picture choices.
{
  const tracks=Array.from({length:8},(_,i)=>'t'+i),heights=['compact','normal','expanded',28,60,61,120,200];
  let prefs=new Map();
  tracks.forEach((id,i)=>{prefs=change(prefs,'project',[id],{height:heights[i]});});
  prefs=change(prefs,'project',tracks,{collapsed:true});
  assert.ok(tracks.every(id=>viewOf(prefs,'project',id).collapsed));
  prefs=change(prefs,'project',tracks,{collapsed:false});
  assert.deepEqual(tracks.map(id=>viewOf(prefs,'project',id).height),heights,'unfolding brings every height back');
  prefs=change(prefs,'project',['t1','t2'],{wave:false});
  prefs=change(prefs,'project',['t2','t3'],{thumbs:false});
  const saved=format(prefs),again=parse(saved);
  assert.equal(format(again),saved,'saving and reading again changes nothing');
  assert.deepEqual(viewOf(again,'project','t2'),{height:'expanded',collapsed:false,thumbs:false,wave:false});
  assert.deepEqual(viewOf(again,'project','t1'),{...plain,wave:false});
  assert.deepEqual(viewOf(again,'other','t2'),plain,'projects are separate');
  assert.equal(change(again,'project',tracks,plain).size,0,'default settings take no space');
}

// KUX-13: three heights among 16 tracks, all tracks at once, and the input is not changed.
{
  const tracks=Array.from({length:16},(_,i)=>'track-'+i),before=new Map();
  const some=change(before,'p',[tracks[0],tracks[7],tracks[15]],{height:90});
  assert.equal(before.size,0);
  assert.deepEqual(tracks.filter(id=>viewOf(some,'p',id).height===90),[tracks[0],tracks[7],tracks[15]]);
  const all=change(some,'p',tracks,{height:'compact'});
  assert.ok(tracks.every(id=>viewOf(all,'p',id).height==='compact'));
  assert.equal(viewOf(some,'p',tracks[1]).height,'normal');
}

// Stored text is not trusted, and the store stays small.
for(const text of [null,'','{','null','{"p":1}','[["p",{}]]','[[1,[]],["bad id",[]],["p"]]','[["p",[["t",null],["t2",7]]]]'])
  assert.deepEqual(viewOf(parse(text),'p','t'),plain);
for(const height of [MIN-1,MAX+1,50.5,'50','huge',null,NaN])assert.equal(viewOf(change(new Map(),'p',['t'],{height}),'p','t').height,'normal');
assert.deepEqual(viewOf(parse('[["p",[["t",{"height":60,"collapsed":"yes","thumbs":0,"extra":1}]]]]'),'p','t'),{...plain,height:60});
{
  let prefs=new Map();
  for(let i=0;i<PROJECT_LIMIT+5;i++)prefs=change(prefs,'p'+i,['t'],{collapsed:true});
  assert.equal(prefs.size,PROJECT_LIMIT);
  assert.equal(viewOf(prefs,'p0','t').collapsed,false);
  assert.equal(viewOf(prefs,'p'+(PROJECT_LIMIT+4),'t').collapsed,true);
  const many=change(new Map(),'p',Array.from({length:TRACK_LIMIT+9},(_,i)=>'t'+i),{wave:false});
  assert.equal(many.get('p').size,TRACK_LIMIT);
  assert.equal(parse(format(many)).get('p').size,TRACK_LIMIT);
}
console.log('PASS track view');
