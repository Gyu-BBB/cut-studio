'use strict';
const assert=require('node:assert/strict'), n=require('../static/project-notes.js');
assert.equal(n.timecode(25,75),'00:03:00');
assert.equal(n.timecode(25,149),'00:05:24');
assert.equal(n.timecode(25,250),'00:10:00');
assert.equal(n.timecode(25,45000),'30:00:00');
assert.equal(n.timecode(25,45001),'—');
assert.equal(n.extent({fps:25,projectNotes:[{frame:75},{frame:149},{frame:250}]}),10);
assert.equal(n.extent({fps:25,projectNotes:[{frame:45001},{frame:'wrong'}]}),0);
assert.equal(n.extent({fps:25}),0);
// Three times written in one note are links to exact frames; anything else stays text.
const linked='00:03:00 - 도입\n본론 00:05:24 초점 확인 00:10:00\n1:2:3 00:03:25 00:61:00 100:00:00 31:00:00 00:01:02:03';
assert.deepEqual(n.links(linked,25).map(l=>[l.text,l.frame,l.words]),[['00:03:00',75,'도입'],['00:05:24',149,'초점 확인'],['00:10:00',250,'']]);
assert.deepEqual(n.links('00:59:29 끝',30).map(l=>[l.frame,l.words]),[[1799,'끝']]);assert.deepEqual(n.links(undefined,25),[]);
const pick=(part,frame=7)=>n.markerFrom(linked,linked.indexOf(part),linked.indexOf(part)+part.length,25,frame);
assert.deepEqual(pick('00:03:00 - 도입'),{label:'도입',frame:75});assert.deepEqual(pick('도입'),{label:'도입',frame:75});
assert.deepEqual(pick('본론'),{label:'본론',frame:149});assert.deepEqual(pick('초점 확인'),{label:'초점 확인',frame:149});
assert.deepEqual(pick('본론 00:05:24 초점 확인 00:10:00'),{label:'초점 확인',frame:149});assert.deepEqual(pick('확인 00:10:00'),{label:'확인',frame:250});
assert.deepEqual(pick('1:2:3'),{label:'1:2:3',frame:7});assert.deepEqual(n.markerFrom(linked,0,0,25,7),{label:'도입',frame:75});
assert.deepEqual(n.markerFrom('첫 줄\n00:03:00 둘째',0,0,25,7),{label:'첫 줄',frame:7});
assert.equal(n.selectedLabel('첫 장면\nTake 1',5,11),'Take 1');
assert.equal(n.selectedLabel('hello\nnext',0,0),'hello');
assert.equal(n.selectedLabel('x'.repeat(90),0,90),'x'.repeat(90)); // never silently truncate explicit selection
assert.equal(n.selectedLabel('x'.repeat(90),0,0),'x'.repeat(80));
assert.equal(n.selectedLabel('x',0,2),'');
assert.equal(n.selectedLabel('hello world',5,6),'');
for(const open of [false,true])for(const pending of [false,true])for(const draft of [false,true]){
  assert.equal(n.needsCloseWarning(open,pending,draft),open&&(pending||draft));
}
console.log('Project notes display helpers: exact linked time, extent, plain selection and draft close warning.');
