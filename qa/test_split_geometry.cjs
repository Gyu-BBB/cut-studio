const assert=require('node:assert/strict');
const fixture=require('./fixtures/split_geometry_cases.json');
const {splitGeometry}=require('../static/range-edit.js');
for(const q of fixture){
  const p=splitGeometry({kind:q.kind,start:q.start/q.fps,duration:q.length/q.fps,sourceIn:q.source/q.fps},q.at,q.fps);
  if(!q.expect){assert.equal(p,null);continue;}
  assert.deepEqual([p.start,p.atFrame,p.sourceInFrame,p.rightSourceInFrame],q.expect.left);
  assert.deepEqual([p.atFrame,p.end,p.rightSourceInFrame,p.rightSourceInFrame+p.rightFrames],q.expect.right);
}
assert.equal(splitGeometry(null,10,30),null);
assert.equal(splitGeometry({kind:'video',start:0,duration:0,sourceIn:0},1,30),null);
assert.equal(splitGeometry({kind:'video',start:0,duration:1,sourceIn:0},15.3,30),null);
console.log('PASS browser geometry helper on the same frame fixtures as Python split preflight.');
