/* Prepared pure planner contract and source integration tests; no browser. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const M=require('../static/marker-range.js');
const p={id:'project',version:1,fps:25,markers:[{id:'c',name:'C',time:.8},{id:'a',name:'A',time:.12},{id:'b',name:'B',time:.36}],
  clips:[{id:'clip',trackId:'track',start:0,duration:.8}],exportRange:{}};
const pairs=M.options(p);
assert.deepEqual(pairs.map(x=>[x.start.id,x.end.id]),[['a','b'],['b','c']]);
const snap=M.snapshot(p,pairs[0]);
const reply={projectId:'project',fps:25,startId:'a',endId:'b',startFrame:3,endFrameExclusive:9,timelineEndFrame:20,changed:true};
assert(M.responseOK(reply,snap,pairs[0],20));
for(const patch of [{endFrameExclusive:10},{startId:'c'},{timelineEndFrame:19},{changed:false},{extra:1}])
  assert(!M.responseOK({...reply,...patch},snap,pairs[0],20));
assert.deepEqual(M.options({...p,markers:[...p.markers,{id:'other',time:.12,name:'duplicate'}]}).map(x=>[x.start.id,x.end.id]),[['b','c']]);
assert.deepEqual(M.options({...p,markers:[...p.markers,{id:'a',time:.04,name:'duplicate'}]}),[]);
assert.deepEqual(M.options({...p,version:2}),[]);
const source=fs.readFileSync('static/marker-range.js','utf8'),editor=fs.readFileSync('static/editor.js','utf8');
assert(source.includes('getRevision()===ticket.revision'));
assert(source.includes('JSON.stringify(snapshot(getProject(),ticket.pair))===ticket.raw'));
assert(source.includes('current(ticket)&&responseOK'));
assert(editor.includes('commit:bounds=>{mutate(()=>{project.exportRange=bounds;});refreshMarkers();}'));
assert(!source.includes('exportProject('));
