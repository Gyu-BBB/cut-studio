const assert=require('node:assert/strict'),{matches,transfer}=require('../static/asset-tags.js');
const d={tags:[],assignments:{a:['x','y'],b:['x'],c:['y'],d:[]}};
assert.equal(matches(d,'a',['x','y'],'and'),true);
assert.equal(matches(d,'b',['x','y'],'and'),false);
assert.equal(matches(d,'b',['x','y'],'or'),true);
assert.equal(matches(d,'c',['x','y'],'or'),true);
assert.equal(matches(d,'d',['x','y'],'or'),false);
assert.equal(matches(d,'missing',[],'and'),true);
const p={assetTags:d};transfer(p,'a','new');assert.deepEqual(d.assignments.new,['x','y']);assert.equal(Object.hasOwn(d.assignments,'a'),false);
assert.throws(()=>transfer(p,'b','new'));

const {reconcileForm}=require('../static/asset-tags.js');
let project={id:'p',assetTags:{tags:[{id:'a',name:'Alpha',color:'red'},{id:'b',name:'Beta',color:'blue'}],assignments:{}}};
let f=reconcileForm(null,project,'b');assert.equal(f.reset,true);assert.equal(f.binding.name,'Beta');
// Unrelated filter redraw leaves editable name/color draft untouched.
assert.equal(reconcileForm(f.binding,project,'b').reset,false);
// Deletion must bind fallback fields atomically, never stale Beta controls.
project.assetTags.tags=project.assetTags.tags.filter(t=>t.id!=='b');
f=reconcileForm(f.binding,project,'b');assert.equal(f.reset,true);assert.deepEqual([f.binding.id,f.binding.name,f.binding.color],['a','Alpha','red']);
// New tag is selected after creation; same ID with changed name also resets.
project.assetTags.tags.push({id:'c',name:'New',color:'green'});
f=reconcileForm(f.binding,project,'c');assert.equal(f.reset,true);assert.equal(f.binding.name,'New');
project.assetTags.tags[1].name='Renamed';f=reconcileForm(f.binding,project,'c');assert.equal(f.reset,true);assert.equal(f.binding.name,'Renamed');
// Undo/reopen copies can have identical contents, but must reset stale draft.
const reopened=JSON.parse(JSON.stringify(project));assert.equal(reconcileForm(f.binding,reopened,'c').reset,true);
assert.equal(reconcileForm(f.binding,{id:'different'},'c').binding.id,'');
const source=require('node:fs').readFileSync(require('node:path').join(__dirname,'../static/asset-tags.js'),'utf8');
assert.ok(source.includes('chosen=next.binding.id'));
assert.ok(source.includes('if(next.reset){name.value=formBinding.name;color.value=formBinding.color;}'));
assert.ok(source.includes("if(edit.action==='create')chosen=edit.tag.id;commit(result.metadata)"));
