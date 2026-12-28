'use strict';
// Prepared deterministic math and owned AudioNode topology mock, no browser.
const assert=require('node:assert/strict'),proofs=[];
function test(name,fn){fn();proofs.push(name);}

const {plan,connect}=require('../static/stereo-balance.js');
const stereo={channels:2,layout:'stereo'};
function mock({failConnect=null,failCreate=null}={}){
  const nodes=[],ctx={};
  function make(kind,count=1){
    if(kind===failCreate)throw Error('synthetic creation failure');
    const node={kind,count,context:ctx,gain:{value:0},connections:[],disconnectCount:0,
      connect(dest,output=0,input=0){
        if(kind===failConnect)throw Error('synthetic link failure');
        this.connections.push([dest,output,input]);
      },
      disconnect(){this.connections=[];this.disconnectCount++;}};
    nodes.push(node);return node;
  }
  ctx.createGain=()=>make('gain');
  ctx.createChannelSplitter=n=>make('split',n);
  ctx.createChannelMerger=n=>make('merge',n);
  return {ctx,nodes,dest:{context:ctx}};
}

test('strict full integer domain and symmetric independent gains',()=>{
  for(let p=-100;p<=100;p++){
    const b=plan(p),mirror=plan(-p);
    assert.equal(b.percent,p);
    assert.equal(Math.max(b.leftPercent,b.rightPercent),100);
    assert.equal(Math.min(b.leftPercent,b.rightPercent),100-Math.abs(p));
    assert.deepEqual([b.leftPercent,b.rightPercent],[mirror.rightPercent,mirror.leftPercent]);
    assert.deepEqual([b.left,b.right],[b.leftPercent/100,b.rightPercent/100]);
  }
  assert.equal(Object.is(plan(-0).percent,0),true);
  for(const bad of [null,true,false,'1',1.5,NaN,Infinity,-101,101,[],{}])assert.throws(()=>plan(bad),/INVALID_STEREO_BALANCE/);
  assert.deepEqual([plan(-50).left*0.5,plan(-50).right*-0.25],[0.5,-0.125]);
  assert.deepEqual([plan(50).left*0.5,plan(50).right*-0.25],[0.25,-0.25]);
});

test('two discrete gain paths, exact output routing and neutral reset',()=>{
  const {ctx,nodes,dest}=mock(),route=connect(ctx,dest,-50,stereo);
  const [input,split,left,right,merge]=nodes;
  assert.equal(route.input,input);
  assert.deepEqual(nodes.map(n=>n.kind),['gain','split','gain','gain','merge']);
  assert.deepEqual([input.channelCount,input.channelCountMode,input.channelInterpretation],[2,'explicit','discrete']);
  for(const n of [left,right])assert.deepEqual([n.channelCount,n.channelCountMode,n.channelInterpretation],[1,'explicit','discrete']);
  assert.equal(split.count,2);assert.equal(merge.count,2);
  assert.deepEqual(input.connections,[[split,0,0]]);
  assert.deepEqual(split.connections,[[left,0,0],[right,1,0]]);
  assert.deepEqual(left.connections,[[merge,0,0]]);
  assert.deepEqual(right.connections,[[merge,0,1]]);
  assert.deepEqual(merge.connections,[[dest,0,0]]);
  assert.deepEqual([left.gain.value,right.gain.value],[1,0.5]);
  assert.deepEqual(route.setBalance(100),plan(100));
  assert.deepEqual([left.gain.value,right.gain.value],[0,1]);
  route.setBalance(0);assert.deepEqual([left.gain.value,right.gain.value],[1,1]);
  assert.throws(()=>route.setBalance('1'),/INVALID_STEREO_BALANCE/);
  assert.deepEqual([left.gain.value,right.gain.value],[1,1]);
  route.close();route.close();assert.ok(nodes.every(n=>n.disconnectCount===1&&n.connections.length===0));
  assert.throws(()=>route.setBalance(0),/STEREO_BALANCE_GRAPH_UNAVAILABLE/);
});

test('unadmitted mono, multichannel and context mismatches never create a fallback',()=>{
  const {ctx,nodes,dest}=mock();
  for(const bad of [null,[],{channels:1,layout:'mono'},{channels:6,layout:'5.1'},{channels:2,layout:'stereo',extra:true},Object.assign(Object.create(stereo),{a:1,b:2})])
    assert.throws(()=>connect(ctx,dest,0,bad),/INVALID_STEREO_BALANCE/);
  assert.throws(()=>connect(ctx,{context:{}},0,stereo),/INVALID_STEREO_BALANCE/);
  assert.equal(nodes.length,0);
});

test('partial graph creation and connection failures disconnect every owned node',()=>{
  for(const setup of [{failCreate:'merge'},{failConnect:'merge'},{failConnect:'split'}]){
    const {ctx,nodes,dest}=mock(setup);
    assert.throws(()=>connect(ctx,dest,0,stereo),/STEREO_BALANCE_GRAPH_UNAVAILABLE/);
    assert.ok(nodes.length>=2&&nodes.every(n=>n.disconnectCount===1&&n.connections.length===0));
  }
});

test('failed second channel update disconnects instead of playing partial balance',()=>{
  const {ctx,nodes,dest}=mock(),route=connect(ctx,dest,0,stereo);
  const right=nodes[3];
  Object.defineProperty(right.gain,'value',{set(){throw Error('synthetic gain failure');}});
  assert.throws(()=>route.setBalance(-50),/STEREO_BALANCE_GRAPH_UNAVAILABLE/);
  assert.ok(nodes.every(n=>n.disconnectCount===1&&n.connections.length===0));
  assert.throws(()=>route.setBalance(0),/STEREO_BALANCE_GRAPH_UNAVAILABLE/);
});

assert.deepEqual(proofs,[
  'strict full integer domain and symmetric independent gains',
  'two discrete gain paths, exact output routing and neutral reset',
  'unadmitted mono, multichannel and context mismatches never create a fallback',
  'partial graph creation and connection failures disconnect every owned node',
  'failed second channel update disconnects instead of playing partial balance'
]);
console.log('CUT_STEREO_BALANCE_NODE_FIVE_PASS');
