// The rules of the selection: single clips, ranges, boxes, transitions, groups and locked tracks.
const assert=require('node:assert/strict');
const {rangeIds,boxHits,describe,createSelection}=require('../static/multi-select.js');
const batch=require('../static/clip-batch-move.js'),groups=require('../static/clip-groups.js');

const fps=30,maxFrame=1800*fps;
const track=(id,type='visual',more={})=>({id,name:id,type,muted:false,...more});
const clip=(id,trackId,start,length,more={})=>({id,trackId,kind:trackId[0]==='a'?'audio':'video',assetId:'asset',start:start/fps,duration:length/fps,sourceIn:0,...more});
const copy=value=>JSON.parse(JSON.stringify(value));
// A stand-in for the editor: it owns the primary clip and calls reselect for a plain selection.
function editor(project){
  const state={project,selected:null};
  const selection=createSelection({project:()=>state.project,primary:()=>state.selected,choose:id=>{state.selected=id;},members:id=>groups.selectedIds(state.project,id)});
  return {state,selection,click(id){selection.reselect(id);state.selected=id;}};
}

const five={version:1,fps,assets:[],tracks:[track('v1'),track('v2'),track('v3')],
  clips:[clip('a','v1',0,40),clip('b','v1',30,40,{transition:{kind:'dissolve',fromId:'a',duration:10/fps}}),clip('c','v2',20,30),clip('d','v2',110,30),clip('e','v3',10,20)]};
{ // Three clips that are not next to each other, one taken out again, and a transition.
  const {state,selection,click}=editor(copy(five));
  click('a');assert.deepEqual(selection.ids(),['a']);
  selection.toggle('d');selection.toggle('e');
  assert.deepEqual(selection.ids(),['a','d','e']);assert.equal(state.selected,'a','the primary clip stays');
  selection.toggleTransition('b');assert.deepEqual(selection.transitions(),['b']);
  selection.toggle('a');assert.deepEqual(selection.ids(),['d','e']);assert.equal(state.selected,'d');assert.deepEqual(selection.transitions(),['b']);
  selection.toggleTransition('b');assert.deepEqual(selection.transitions(),[]);
  selection.toggleTransition('b',false);assert.deepEqual([selection.ids(),selection.transitions(),state.selected],[[],['b'],null]);
  click('c');assert.deepEqual([selection.ids(),selection.transitions()],[['c'],[]],'a plain click starts over');
  selection.clear();assert.deepEqual([selection.ids(),state.selected],[[],null]);
}
{ // A box takes what it touches; it can replace, add or toggle.
  const {selection,click}=editor(copy(five)),box=(lanes,from,to)=>boxHits(five,{lanes,from:from/fps,to:to/fps});
  assert.deepEqual(box(['v1'],31,35),{clips:['a','b'],transitions:['b']});
  assert.deepEqual(box(['v1'],45,60),{clips:['b'],transitions:[]});
  assert.deepEqual(box(['v2','v3'],0,20),{clips:['e'],transitions:[]},'touching only an edge does not count');
  assert.deepEqual(box(['v2'],50,110),{clips:[],transitions:[]});
  click('d');selection.box(box(['v1','v3'],0,35));assert.deepEqual([selection.ids(),selection.transitions()],[['a','b','e'],['b']]);
  selection.box(box(['v2'],0,60),'add');assert.deepEqual([selection.ids(),selection.transitions()],[['a','b','c','e'],['b']]);
  selection.box(box(['v1'],0,20),'toggle');assert.deepEqual([selection.ids(),selection.transitions()],[['b','c','e'],['b']]);
}
{ // Locked clips and transitions are refused and named, the others are taken.
  const project=copy(five);project.tracks[0].locked=true;
  const {selection,click}=editor(project);
  click('c');assert.deepEqual(selection.toggle('a'),['a']);assert.deepEqual(selection.ids(),['c']);
  assert.deepEqual(selection.toggleTransition('b'),['b']);assert.deepEqual(selection.transitions(),[]);
  assert.deepEqual(selection.box(boxHits(project,{lanes:['v1','v2','v3'],from:0,to:10})),['a','b']);
  assert.deepEqual([selection.ids(),selection.transitions()],[['c','d','e'],[]]);
  assert.deepEqual(selection.set(['a','e','gone']),['a']);assert.deepEqual(selection.ids(),['e']);
}

// Ten clips on two tracks, and a locked third track.
const ten={version:1,fps,assets:[{id:'asset',kind:'video',duration:600}],tracks:[track('v1'),track('v2'),track('v3','visual',{locked:true})],
  clips:[...[0,40,80,120,160,200].map((at,i)=>clip('x'+i,'v1',at,20)),...[10,60,110,300].map((at,i)=>clip('y'+i,'v2',at,20)),clip('shut','v3',0,50)]};
const untouched=(before,after,ids)=>before.clips.filter(c=>!ids.includes(c.id)).every(c=>JSON.stringify(c)===JSON.stringify(after.clips.find(x=>x.id===c.id)));
{ // Any five clips: move them, delete them, undo.
  const {state,selection,click}=editor(copy(ten)),five=['x0','x2','x5','y1','y3'];
  click('x2');for(const id of ['y1','x5','x0','y3'])assert.deepEqual(selection.toggle(id),[]);
  assert.deepEqual(selection.ids(),five);assert.deepEqual(selection.toggle('shut'),['shut']);
  const before=copy(state.project),move=batch.planMove(state.project,{ids:selection.ids(),delta:12,maxFrame});
  batch.apply(state.project,move);
  assert.deepEqual(five.map(id=>Math.round(state.project.clips.find(c=>c.id===id).start*fps)),[12,92,212,72,312]);
  assert.ok(untouched(before,state.project,five));assert.deepEqual(selection.ids(),five,'the selection survives the edit');
  state.project=copy(before);
  batch.apply(state.project,batch.planDelete(state.project,{ids:selection.ids()}));state.selected=null;selection.reconcile();
  assert.deepEqual(state.project.clips.map(c=>c.id),['x1','x3','x4','y0','y2','shut']);assert.ok(untouched(before,state.project,five));
  assert.deepEqual(selection.ids(),[]);
  state.project=copy(before);state.selected='x2';selection.reconcile();
  assert.deepEqual(state.project,ten);assert.deepEqual(selection.ids(),['x2']);
}
{ // Three in a row with Shift, from the clip that was clicked last; again Shift changes the same range.
  const {state,selection,click}=editor(copy(ten));
  click('x1');assert.deepEqual(selection.range('x3'),[]);assert.deepEqual(selection.ids(),['x1','x2','x3']);
  selection.range('x4');assert.deepEqual(selection.ids(),['x1','x2','x3','x4']);
  selection.range('x0');assert.deepEqual(selection.ids(),['x0','x1']);assert.equal(state.selected,'x1');
  selection.toggle('x5');selection.range('x4',true);assert.deepEqual(selection.ids(),['x0','x1','x4','x5']);
  // Across tracks a range is the block between both clips.
  assert.deepEqual(rangeIds(ten,'x1','y2'),['x1','x2','y1','y2']);assert.deepEqual(rangeIds(ten,'y2','x1'),['x1','x2','y1','y2']);
  assert.deepEqual(rangeIds(ten,null,'x4'),['x4']);assert.deepEqual(rangeIds(ten,'x4','gone'),[]);
  click('x1');assert.deepEqual(selection.range('shut'),['shut']);assert.deepEqual(selection.ids(),['x1'],'a locked end changes nothing');
}
{ // A group goes in and out as a whole; one member can be opened for single editing.
  const project=copy(ten);project.tracks[2].locked=false;
  groups.applyMetadata(project,groups.create(project,['x1','y1','shut'],'g1'));
  const {state,selection,click}=editor(project);
  click('y1');assert.deepEqual(selection.ids(),['x1','y1','shut']);
  selection.toggle('x0');assert.deepEqual(selection.ids(),['x0','x1','y1','shut']);
  selection.toggle('shut');assert.deepEqual(selection.ids(),['x0']);
  assert.equal(selection.open('x0'),false);assert.equal(selection.open('x1'),true);
  assert.deepEqual([selection.ids(),selection.opened(),state.selected],[['x1'],'x1','x1']);
  selection.reconcile();assert.equal(selection.opened(),'x1','an edit keeps it open');
  assert.equal(selection.close(),true);assert.deepEqual([selection.ids(),selection.opened()],[['x1','y1','shut'],null]);
  selection.open('x1');click('y0');assert.deepEqual([selection.ids(),selection.opened()],[['y0'],null]);
  selection.open('x1');selection.toggle('x0');assert.equal(selection.opened(),null);assert.deepEqual(selection.ids(),['x0','x1','y1','shut']);
  project.tracks[2].locked=true;click('x0');
  assert.deepEqual(selection.toggle('x1').sort(),['shut','x1','y1'],'one locked member keeps its group out');assert.deepEqual(selection.ids(),['x0']);
}
assert.deepEqual(describe(3,1),['클립 3개 · 전환 1개 선택됨','3 clips · 1 transition selected']);
assert.deepEqual(describe(1,0),['클립 1개 선택됨','1 clip selected']);assert.deepEqual(describe(0,0),['선택 없음','No selection']);
console.log('PASS multi-selection rules');
