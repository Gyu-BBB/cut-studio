'use strict';
// Automatic keyframes: what a property change becomes while recording is on or off.
const assert=require('node:assert/strict');
global.window=global;
require('../static/motion.js');require('../static/transform-keys.js');
delete global.window;
const sheet=require('../static/dope-sheet.js'),{convert}=require('../static/auto-keyframe.js');

let clip={id:'c1',kind:'video',start:1,duration:4,x:.5,y:.5,scale:1,rotation:0,opacity:1,volume:1,maskShape:'ellipse',maskX:.5,maskY:.5};
const change=(patch,frame,recording)=>{
  const entry=sheet.describe(clip,{fps:30,asset:{hasAudio:true}}),result=convert(entry,patch,frame,recording,sheet);
  if(!result.error){clip={...clip,...result.patch};for(const k of Object.keys(clip))if(clip[k]===undefined)delete clip[k];}
  return result;
};
// Recording off: the base value changes and no key appears.
change({scale:1.2},10,false);assert.equal(clip.scale,1.2);assert.equal(clip.transformKeys,undefined);
// Recording on at three playhead positions: three keys with the entered values, straight interpolation.
const history=[structuredClone(clip)];
for(const [frame,value] of [[0,1],[60,2],[120,1.2]]){change({scale:value},frame,true);history.push(structuredClone(clip));}
assert.deepEqual(clip.transformKeys.scale,[{t:0,v:1,ease:'linear'},{t:.5,v:2,ease:'linear'},{t:1,v:1.2,ease:'linear'}]);
assert.equal(clip.scale,1.2,'the base value stays');
assert.equal(sheet.valueAt(clip,'scale',.25).v,1.5);assert.equal(sheet.valueAt(clip,'scale',.75).v,1.6);
assert.deepEqual(history.map(c=>c.transformKeys?.scale.length??0),[0,1,2,3],'every change is its own state for undo');
// Off again: a key under the playhead takes the value, elsewhere only the base value changes.
change({scale:3},60,false);assert.equal(clip.transformKeys.scale[1].v,3);assert.equal(clip.transformKeys.scale.length,3);
change({scale:.8},30,false);assert.equal(clip.scale,.8);assert.equal(clip.transformKeys.scale.length,3);
// Position keeps the other axis; several properties of one change are recorded together.
change({x:.2},30,true);assert.deepEqual(clip.motionKeys,[{t:.25,x:.2,y:.5,ease:'linear'}]);
const both=change({x:.9,rotation:15,contrast:1.1},90,true);
assert.deepEqual(both.lanes,['position','rotation']);assert.equal(clip.contrast,1.1);assert.equal(clip.rotation,0);
assert.deepEqual(clip.transformKeys.rotation,[{t:.75,v:15,ease:'linear'}]);assert.equal(clip.motionKeys.length,2);
// Mask centre and volume have their own lists; the mask field itself stays untouched.
change({maskX:.3},0,true);change({volume:.4},60,true);
assert.deepEqual(clip.maskKeys,[{t:0,x:.3,y:.5,ease:'linear'}]);assert.equal(clip.maskX,.5);assert.deepEqual(clip.volumeKeys,[{t:.5,v:.4,ease:'linear'}]);
// Outside the clip nothing is recorded, and other fields never become keys.
const before=structuredClone(clip);assert.equal(change({scale:2},130,true).error,sheet.ERRORS.target);assert.deepEqual(clip,before);
assert.deepEqual(change({fadeIn:.2,endX:null},10,true).patch,{fadeIn:.2,endX:null});
assert.deepEqual(convert(sheet.describe({...clip,kind:'audio'},{fps:30}),{x:.1},0,true,sheet).patch,{x:.1});
console.log('PASS test_auto_keyframe_pure');
