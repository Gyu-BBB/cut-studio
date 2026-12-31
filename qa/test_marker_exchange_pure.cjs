// KDL-CUT-15: marker JSON there and back, chapter text from 00:00, and interval warnings.
'use strict';
const assert=require('node:assert/strict');
const {serialize,parse,chapters,chapterPlan}=require('../static/guide-exchange.js');
const project=(markers,duration=40,fps=30)=>({version:1,fps,clips:[{start:0,duration}],markers});
const three=[{id:'c',name:'끝',time:20},{id:'a',name:'시작',time:0},{id:'b',name:'중간',time:10}];

// Three markers come back exactly, in every frame rate, also at positions such as 1/fps.
for(const fps of [24,25,30,50,60]){
  const rows=[{id:'a',name:'첫 프레임',time:0},{id:'b',name:'한 프레임',time:1/fps},{id:'c',name:'마지막',time:(fps*20+7)/fps}];
  const text=serialize(project(rows,40,fps)).text;
  assert.deepEqual(parse(text,project([],40,fps)),{before:0,after:3,markers:rows,changed:true});
  assert.equal(parse(text,project(rows,40,fps)).changed,false);
}

// Fields added by other features travel unchanged, in a second format.
{
  const rich=[{...three[0],category:'todo',note:'줄 1\n줄 2',fixed:true},three[1],{...three[2],range:{end:12.5,color:'#ff0000'}}];
  const text=serialize(project(rich)).text;
  assert.equal(JSON.parse(text).format,'cut-studio-markers-v2');
  assert.equal(JSON.parse(serialize(project(three)).text).format,'cut-studio-point-markers-v1');
  assert.deepEqual(parse(text,project(three)).markers,rich);
  assert.equal(parse(text,project(rich)).changed,false);
  const broken=[
    text.replace('"note"','"__proto__"'),text.replace('"note"','"id"'),text.replace('"note"','"Note"'),
    text.replace('cut-studio-markers-v2','cut-studio-point-markers-v1'),
    serialize(project(three)).text.replace('cut-studio-point-markers-v1','cut-studio-markers-v2'),
    text.replace('"details": {','"details": [').replace('}\n    }',']\n    }')
  ];
  for(const raw of broken)assert.deepEqual(parse(raw,project([])),{error:'file'});
  assert.equal(serialize(project([{...three[0],note:'x'.repeat(9000)}])).error,'invalid');
  assert.equal(serialize(project([{...three[0],...Object.fromEntries(Array.from({length:13},(_,i)=>['f'+i,i]))}])).error,'invalid');
}

// Chapter text starts at 00:00 and ascends, whatever the order of the markers.
assert.deepEqual(chapters(project(three)),{text:'00:00 시작\n00:10 중간\n00:20 끝\n'});
assert.deepEqual(chapterPlan(project(three)).rows.map(r=>[r.stamp,r.seconds,r.short,r.fraction,r.last]),
  [['00:00',10,false,false,false],['00:10',10,false,false,false],['00:20',20,false,false,true]]);
assert.equal(chapters(project([three[1],{id:'m',name:'M',time:605},{id:'n',name:'N',time:1500}],1800)).text,'00:00 시작\n10:05 M\n25:00 N\n');

// Every wrong interval is named, not only the first one.
{
  const plan=chapterPlan(project([three[1],{id:'x',name:'너무 가까움',time:7.5},{id:'y',name:'괜찮음',time:12},{id:'z',name:'끝',time:35}]));
  assert.equal(plan.error,undefined);
  assert.deepEqual(plan.rows.filter(r=>r.short).map(r=>[r.name,r.seconds,r.last]),[['시작',7.5,false],['너무 가까움',4.5,false],['끝',5,true]]);
  assert.deepEqual(plan.rows.filter(r=>r.fraction).map(r=>[r.id,r.stamp]),[['x','00:07']]);
  assert.equal(plan.text,'00:00 시작\n00:07 너무 가까움\n00:12 괜찮음\n00:35 끝\n');
}
// Leaving out the marker that is too close solves the warning.
{
  const markers=[...three,{id:'near',name:'메모',time:12}];
  assert.equal(chapters(project(markers)).error,'gap');
  const plan=chapterPlan(project(markers),['near']);
  assert.ok(plan.rows.every(r=>!r.short));
  assert.deepEqual(plan.rows.map(r=>r.chapter),[true,true,false,true]);
  assert.equal(plan.text,chapters(project(three)).text);
}
assert.equal(chapterPlan(project(three),['a']).error,'zero');
assert.equal(chapterPlan(project(three),['b']).error,'count');
assert.equal(chapterPlan(project([])).error,'zero');
assert.equal(chapterPlan(project([...three,{id:'late',name:'뒤',time:50}])).rows.at(-1).seconds,0);
assert.equal(chapterPlan({...project(three),version:2,clipGroups:[]}).error,'invalid');
console.log('PASS marker exchange');
