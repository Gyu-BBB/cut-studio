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
