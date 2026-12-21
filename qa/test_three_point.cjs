const assert=require('node:assert/strict');
const {threePoint}=require('../static/range-edit.js');
const resolve=marks=>threePoint(marks,120,1800);
const result={srcIn:15,srcOut:31,seqIn:40,seqOut:56,length:16};
for(const key of ['srcIn','srcOut','seqIn','seqOut']){
  const marks={srcIn:15,srcOut:31,seqIn:40,seqOut:56};delete marks[key];Object.freeze(marks);
  assert.deepEqual(resolve(marks),{...result,computed:key});
}
assert.equal(resolve({srcIn:0,srcOut:1,seqIn:1799}).seqOut,1800);
assert.equal(resolve({srcIn:119,seqIn:0,seqOut:1}).srcOut,120);
assert.deepEqual(resolve({srcIn:15,srcOut:31,seqIn:40,seqOut:56}),{error:'threeAmbiguous'});
assert.deepEqual(resolve({srcIn:15,srcOut:31,seqIn:40,seqOut:99}),{error:'threeAmbiguous'});
assert.deepEqual(resolve({srcIn:15,seqIn:40}),{error:'threeMissing'});
assert.deepEqual(resolve({srcIn:15.2,srcOut:31,seqIn:40}),{error:'threeWhole'});
assert.deepEqual(resolve({srcIn:'15',srcOut:31,seqIn:40}),{error:'threeWhole'});
assert.deepEqual(resolve({srcIn:NaN,srcOut:31,seqIn:40}),{error:'threeWhole'});
assert.deepEqual(resolve({srcIn:15,srcOut:14,seqIn:40}),{error:'threeOrder'});
assert.deepEqual(resolve({srcIn:15,seqIn:40,seqOut:40}),{error:'threeOrder'});
assert.deepEqual(resolve({srcIn:15,srcOut:31,seqOut:5}),{error:'threeOutside'});
assert.deepEqual(resolve({srcOut:7,seqIn:0,seqOut:12}),{error:'threeOutside'});
assert.deepEqual(resolve({srcIn:110,seqIn:40,seqOut:51}),{error:'threeOutside'});
assert.deepEqual(resolve({srcIn:1,srcOut:11,seqIn:1793}),{error:'threeOutside'});
console.log('PASS CUT-19 four inference formulas, 1-frame boundaries, incomplete/4-point/fractional/reversed/out-of-bounds refusal.');
