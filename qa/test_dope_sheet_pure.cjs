'use strict';
// Dope sheet plans: box selection, move, spacing, duplicate, paste, values and tracked masks.
const assert=require('node:assert/strict');
global.window=global;
require('../static/motion.js');require('../static/transform-keys.js');
delete global.window;
const sheet=require('../static/dope-sheet.js'),volume=require('../static/effect-keyframes.js');

const FPS=30,key=(t,v,ease='linear')=>({t,v,ease}),point=(t,x,y,ease='linear')=>({t,x,y,ease});
const clip=(more={})=>({id:'c1',kind:'video',start:2,duration:4,x:.5,y:.5,scale:1,rotation:0,opacity:1,brightness:0,volume:1,...more});
const doc=(...clips)=>clips.map(c=>sheet.describe(c,{fps:FPS,asset:{hasAudio:true}}));
const pick=(d,test)=>new Set(sheet.allIds(d).filter(test));
const at=(keys,length=120)=>keys.map(k=>Math.round(k.t*length*1e4)/1e4);
const apply=(source,plan,id='c1')=>sheet.write(structuredClone(source),plan.changes.get(id));

// Five animated properties of one clip move together; values, easing and spacing survive.
const busy=clip({
  motionKeys:[point(.1,.2,.3,'smooth'),point(.3,.6,.7),point(.6,.4,.4)],
  transformKeys:{scale:[key(.1,1),key(.25,1.5,'hold')],rotation:[key(.2,-20)],opacity:[key(.1,.2),key(.5,.9)],softFocus:[key(.15,.4),key(.35,0)]},
  volumeKeys:[key(.1,.5),key(.4,1.2)]
});
const d=doc(busy);
assert.deepEqual(Object.keys(d[0].lanes),['position','scale','rotation','opacity','brightness','saturation','softFocus','volume']);
assert.equal(sheet.allIds(d).length,12);
const all=new Set(sheet.allIds(d)),moved=sheet.move(d,all,12),after=apply(busy,moved);
assert.deepEqual(at(after.motionKeys),[24,48,84]);assert.deepEqual(after.motionKeys.map(k=>[k.x,k.y,k.ease]),busy.motionKeys.map(k=>[k.x,k.y,k.ease]));
for(const lane of ['scale','rotation','opacity','softFocus']){
  assert.deepEqual(after.transformKeys[lane].map(k=>[k.v,k.ease]),busy.transformKeys[lane].map(k=>[k.v,k.ease]));
  assert.deepEqual(at(after.transformKeys[lane]),at(busy.transformKeys[lane]).map(f=>f+12));
}
assert.deepEqual(at(after.volumeKeys),[24,60]);assert.equal(moved.selection.length,12);
// The curve itself is only shifted: same value 12 frames later everywhere between the keys.
for(let f=12;f<=72;f++)for(const lane of ['position','scale','opacity','softFocus','volume'])
  for(const [axis,value] of Object.entries(sheet.valueAt(busy,lane,f/120)))
    assert.ok(Math.abs(sheet.valueAt(after,lane,(f+12)/120)[axis]-value)<1e-6,lane+' '+f);
// The whole selection stops at the clip edge instead of losing its spacing.
assert.equal(sheet.move(d,all,500).delta,48);assert.equal(sheet.move(d,all,-500).delta,-12);
assert.equal(sheet.move(d,all,0).unchanged,true);assert.equal(sheet.move(d,new Set(),5).error,sheet.ERRORS.nothing);

// Box selection: rows by height, keys by their x position.
const rows=[{top:0,bottom:25,keys:[{id:'a',x:10},{id:'b',x:50}]},{top:26,bottom:51,keys:[{id:'c',x:30}]},{top:52,bottom:77,keys:[{id:'d',x:30}]}];
assert.deepEqual(sheet.inBox(rows,{left:20,right:60,top:10,bottom:40}),['b','c']);

// Spacing: stretch around the first key, refuse collapse and refuse leaving the clip.
const scaleIds=pick(d,id=>id.includes('/opacity/'));
assert.deepEqual(at(apply(busy,sheet.scale(d,scaleIds,60+12,.5)).transformKeys.opacity),[12,36]);
assert.equal(sheet.scale(d,scaleIds,72,.001).error,sheet.ERRORS.close);assert.equal(sheet.scale(d,scaleIds,72,4).error,sheet.ERRORS.outside);
assert.equal(sheet.scale(d,scaleIds,72,0).error,sheet.ERRORS.close);

// Duplicate keeps the originals; a key on an occupied frame replaces the one below it.
const twin=sheet.move(d,scaleIds,24,{copy:true});
assert.deepEqual(at(apply(busy,twin).transformKeys.opacity),[12,36,60,84]);
const onTop=sheet.move(d,pick(d,id=>id.endsWith('/opacity/0.1')),48);
assert.equal(onTop.replaced,1);assert.deepEqual(apply(busy,onTop).transformKeys.opacity.map(k=>k.v),[.2]);

// Copy and paste: same property at the playhead, another property, another clip, relative place.
const board=sheet.copy(d,scaleIds,FPS);assert.equal(board.count,2);
const again=sheet.paste(d,board,{at:60+70,fps:FPS});
assert.deepEqual(at(apply(busy,again).transformKeys.opacity),[12,60,70,118]);
const cross=sheet.paste(d,board,{at:60,active:{clip:'c1',lane:'rotation'},fps:FPS});
assert.deepEqual(apply(busy,cross).transformKeys.rotation.map(k=>k.v),[20,-20,90],'displayed numbers are kept');
const other=clip({id:'c2',start:10,duration:6}),two=doc(other);
const placed=sheet.paste(two,board,{at:330,fps:FPS});
assert.deepEqual(at(apply(other,placed,'c2').transformKeys.opacity,180),[30,78]);
assert.deepEqual(at(apply(other,sheet.paste(two,board,{at:0,relative:true,fps:FPS}),'c2').transformKeys.opacity,180),[12,60]);
assert.equal(sheet.paste(two,board,{at:0,fps:FPS}).error,sheet.ERRORS.target);assert.equal(sheet.paste(two,board,{at:470,fps:FPS}).error,sheet.ERRORS.outside);
assert.equal(sheet.paste(d,board,{at:60,active:{clip:'c1',lane:'position'},fps:FPS}).error,sheet.ERRORS.axes);
assert.equal(sheet.paste(doc(clip({id:'a1',kind:'audio'})),board,{at:60,fps:FPS}).error,sheet.ERRORS.lane);
const loud=sheet.copy(d,pick(d,id=>id.includes('/scale/')),FPS),limited=sheet.paste(d,loud,{at:60,active:{clip:'c1',lane:'softFocus'},fps:FPS});
assert.equal(limited.clipped,1);assert.equal(sheet.paste(d,null,{at:0,fps:FPS}).error,sheet.ERRORS.empty);
// A project with another frame rate keeps the time between keys.
assert.deepEqual(at(sheet.write(clip(),sheet.paste([sheet.describe(clip(),{fps:60})],board,{at:120,fps:60}).changes.get('c1')).transformKeys.opacity,240),[0,96]);

// Values, easing, limits and the 16-key limit.
assert.deepEqual(apply(busy,sheet.setValue(d,scaleIds,'v',35)).transformKeys.opacity.map(k=>k.v),[.35,.35]);
assert.deepEqual(apply(busy,sheet.setValue(d,scaleIds,'v',20,{by:true})).transformKeys.opacity.map(k=>k.v),[.4,1]);
assert.equal(sheet.setValue(d,all,'v',1).error,sheet.ERRORS.mixed);
const curve=clip({transformKeys:{scale:[{...key(0,1,'smooth'),curveA:0,curveB:.5},key(1,2)]}}),cd=doc(curve);
assert.deepEqual(apply(curve,sheet.setEase(cd,new Set(sheet.allIds(cd)),'hold')).transformKeys.scale[0],key(0,1,'hold'));
assert.equal(sheet.setEase(cd,new Set(sheet.allIds(cd)),'bezier').error,sheet.ERRORS.mixed);
const full=clip({transformKeys:{scale:Array.from({length:16},(_,i)=>key(i/20,1))}});
assert.equal(sheet.insert(doc(full),'c1','scale',118).error,sheet.ERRORS.full);
assert.deepEqual(apply(busy,sheet.remove(d,all)).transformKeys,undefined,'removing the last key leaves no empty field');

// Adding a key at the playhead does not change the curve; giving a value records it.
const smooth=clip({transformKeys:{scale:[key(0,1,'smooth'),key(1,2)]}}),sd=doc(smooth),kept=apply(smooth,sheet.insert(sd,'c1','scale',37));
for(let f=0;f<=120;f++)assert.ok(Math.abs(sheet.valueAt(kept,'scale',f/120).v-sheet.valueAt(smooth,'scale',f/120).v)<1e-7,'curve kept at '+f);
assert.equal(apply(smooth,sheet.insert(sd,'c1','scale',37,{v:3})).transformKeys.scale[1].v,3);
assert.equal(sheet.insert(sd,'c1','scale',0).unchanged,true);assert.equal(sheet.insert(sd,'c1','scale',121).error,sheet.ERRORS.target);
const slide=clip({x:.2,endX:.8,endY:.5}),slid=apply(slide,sheet.insert(doc(slide),'c1','position',60,{y:.9}));
assert.deepEqual(slid.motionKeys.map(k=>[k.t,k.x,k.y]),[[0,.2,.5],[.5,.5,.9],[1,.8,.5]],'basic motion is kept as keys');
const everywhere=sheet.insertAll(d,60+90);assert.equal(everywhere.selection.length,6);assert.equal(sheet.insertAll(d,5),null);

// Tracked masks: rotation and size rows follow their keys, the first key is protected.
const tracked=clip({maskShape:'ellipse',maskKeys:[point(0,.4,.4),point(.5,.5,.5),point(1,.6,.6)],
  maskSimilarity:[{t:0,angle:0,scale:1},{t:.5,angle:10,scale:1.2},{t:1,angle:20,scale:1.4}]}),td=doc(tracked);
const middle=apply(tracked,sheet.move(td,pick(td,id=>id.endsWith('/mask/0.5')),6));
assert.deepEqual(middle.maskSimilarity.map(r=>[r.t,r.angle]),[[0,0],[.55,10],[1,20]]);assert.deepEqual(Object.keys(middle.maskKeys[1]).sort(),['ease','t','x','y']);
assert.equal(sheet.remove(td,pick(td,id=>id.endsWith('/mask/0'))).error,sheet.ERRORS.similarity);
assert.deepEqual(apply(tracked,sheet.insert(td,'c1','mask',30)).maskSimilarity.map(r=>r.angle),[0,5,10,20]);
const cleared=apply(tracked,sheet.remove(td,new Set(sheet.allIds(td))));assert.ok(!('maskKeys' in cleared)&&!('maskSimilarity' in cleared));
const polygon={...tracked,maskShape:'polygon',maskSimilarity:null},pd=doc(polygon);
assert.equal(sheet.remove(pd,pick(pd,id=>id.endsWith('/mask/0'))).error,sheet.ERRORS.polygon);
const plain=sheet.paste(doc(clip({id:'c1',maskShape:'ellipse'})),sheet.copy(td,new Set(sheet.allIds(td)),FPS),{at:60,fps:FPS});
assert.deepEqual(Object.keys(plain.changes.get('c1').lanes.mask[0]).sort(),['ease','t','x','y']);assert.ok(!('similarity' in plain.changes.get('c1')));

// Locked clips and clips whose speed setting excludes keys refuse the edit.
const lockedDoc=[sheet.describe(busy,{fps:FPS,locked:sheet.ERRORS.locked})];
assert.equal(sheet.move(lockedDoc,new Set(sheet.allIds(lockedDoc)),3).error,sheet.ERRORS.locked);
assert.equal(sheet.insert(doc(clip({reverseVideo:true})),'c1','volume',3).error,sheet.ERRORS.sound);
assert.equal(sheet.insert(doc(clip({speedCurve:'linear-150-50'})),'c1','scale',3).error,sheet.ERRORS.retime);

// Snapping and key navigation.
assert.deepEqual(sheet.snap(41.6,[40,45],2),{frame:40,target:40});assert.deepEqual(sheet.snap(41.6,[45],2),{frame:42,target:null});
assert.equal(sheet.neighbour(d,60,1),72);assert.equal(sheet.neighbour(d,72,-1),null);assert.equal(sheet.neighbour(d,72,1,'rotation'),84);

// Volume keys: strict shape, sampling and a split that keeps the curve.
const sound=[key(0,.2,'smooth'),key(.5,1.8),key(1,0)],[left,right]=volume.split(sound,.25);
assert.deepEqual(volume.normalize([...sound].reverse()),sound);assert.deepEqual(volume.normalize([key(.5,9)]),[key(.5,2)]);
for(let f=0;f<=100;f++){
  const u=f/100,half=u<=.25?volume.sample(left,u/.25):volume.sample(right,(u-.25)/.75);
  assert.ok(Math.abs(half-volume.sample(sound,u))<1e-6,'split at '+u);
}
assert.equal(volume.supported({reverseVideo:true}),false);
// A trim that would stretch the volume keys is refused like the other keys, and so is a speed curve.
{
  const range=require('../static/range-edit.js'),precision=require('../static/precision-edit.js'),retime=require('../static/clip-retime.js');
  const tracks=[{id:'a',type:'audio'}],assets=[{id:'s',duration:60}],plain={id:'c',kind:'audio',trackId:'a',assetId:'s',start:0,duration:4,sourceIn:10};
  const keyed={...plain,volumeKeys:[key(0,1),key(1,0)]},result=(clip,extra={})=>[
    range.plan({clips:[clip],targetId:'a',mode:'overwrite',start:30,length:30,fps:30,maxFrame:9000,newId:()=>'n'}).error,
    precision.plan({clips:[clip],tracks,assets,clipId:'c',mode:'slip',delta:3,fps:30,maxFrame:9000}).error];
  assert.deepEqual(result(plain),[undefined,undefined]);assert.ok(result(keyed).every(Boolean),String(result(keyed)));
  assert.equal(retime.curveConflict(plain),false);assert.equal(retime.curveConflict(keyed),true);
}
console.log('PASS test_dope_sheet_pure');
