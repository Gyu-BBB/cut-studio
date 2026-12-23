'use strict';
const assert=require('node:assert/strict');
const model=require('../static/mask-extent-workbench.js');
const doc=model.create('test','asset',320,180,5,11);
doc.keys=[{t:0,x:.25,y:.25,width:.2,height:.3},{t:10,x:.6,y:.65,width:.5,height:.2}];
assert.equal(model.validate(doc),true);
assert.deepEqual(model.sample(doc,0),{x:.25,y:.25,width:.2,height:.3});
assert.deepEqual(model.sample(doc,10),{x:.6,y:.65,width:.5,height:.2});
const midpoint=model.sample(doc,5);for(const [k,v] of Object.entries({x:.425,y:.45,width:.35,height:.25}))assert.ok(Math.abs(midpoint[k]-v)<1e-12);
const inserted=model.insert(doc,5);assert.deepEqual(inserted.keys[1],{t:5,...midpoint});assert.equal(doc.keys.length,2);
assert.throws(()=>model.insert(inserted,5));assert.throws(()=>model.sample(doc,11));assert.throws(()=>model.insert(doc,0));
for(const invalid of [
 {...doc,schema:'ordinary'}, {...doc,durationFrames:61}, {...doc,width:321},{...doc,sourceInFrame:111},
 {...doc,keys:[{...doc.keys[0],width:.6},doc.keys[1]]},{...doc,keys:[doc.keys[0],{...doc.keys[1],height:.99}]},
 {...doc,keys:[{...doc.keys[0],x:NaN},doc.keys[1]]},{...doc,keys:[{...doc.keys[0],t:1},doc.keys[1]]},
 {...doc,keys:[doc.keys[0],{...doc.keys[1],width:.009}]},{...doc,keys:[doc.keys[0],{...doc.keys[1],height:'0.2'}]},
 {...doc,keys:[{...doc.keys[0],rotation:0},doc.keys[1]]},{...doc,id:'../../ordinary'}])assert.equal(model.validate(invalid),false);
console.log('PASS mask extent workbench exact endpoints, independent linear interpolation, intermediate insertion and bounded schema');
