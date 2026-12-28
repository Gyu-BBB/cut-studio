'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),proofs=[];
function test(name,fn){fn();proofs.push(name);}
const H=require('../static/timeline-track-height.js');

test('three explicit values, stable track IDs, isolated projects, stale binding and deletion',()=>{
  const model=H.create(),ids=Object.freeze(['a','b','c']);
  const original=model.bind('P',ids);
  assert.equal(original.get('a'),'normal');
  assert.equal(original.set('a','compact'),true);
  assert.equal(original.set('b','expanded'),true);
  assert.equal(original.set('c','999px'),false);
  assert.equal(original.set('foreign','expanded'),false);
  let now=model.bind('P',['b','c','a']);
  assert.deepEqual(['a','b','c'].map(now.get),['compact','expanded','normal']);
  assert.equal(original.set('a','expanded'),false);
  assert.equal(original.get('b'),'normal');
  const other=model.bind('Q',['a','b']);
  assert.equal(other.get('a'),'normal');
  assert.equal(other.set('a','expanded'),true);
  now=model.bind('P',['a','c']);
  assert.equal(now.get('a'),'compact');
  assert.equal(now.set('b','compact'),false);
  now=model.bind('P',['b','c','a']);
  assert.equal(now.get('b'),'normal');
  assert.equal(now.set('a','normal'),true);
  assert.equal(model.bind('P',ids).get('a'),'normal');
  assert.deepEqual(ids,['a','b','c']);
});

test('track/project bounds, invalid IDs, LRU session-only reset, Map keys',()=>{
  const model=H.create();
  const begin=model.bind('p0',['__proto__','constructor']);
  assert.equal(begin.set('__proto__','expanded'),true);
  assert.equal(begin.get('constructor'),'normal');
  for(const bad of [null,'',{},'x'.repeat(129),'a\u0000b'])assert.equal(model.bind(bad,['a']),null);
  assert.equal(begin.set('__proto__','compact'),false);
  for(const bad of [null,['a','a'],Array.from({length:17},(_,i)=>String(i)),['']])assert.equal(model.bind('p0',bad),null);
  assert.equal(model.bind('p0',['__proto__']).get('__proto__'),'expanded');
  for(let i=1;i<=H.CAP_PROJECTS;i++)model.bind('p'+i,['x']).set('x','compact');
  assert.equal(model.bind('p0',['__proto__']).get('__proto__'),'normal');
  assert.equal(H.create().bind('p8',['x']).get('x'),'normal');
});

function node(tag,ownerDocument){
  const listeners=new Map();
  return {tag,ownerDocument,children:[],dataset:{},attrs:{},isConnected:true,value:'',
    setAttribute(k,v){this.attrs[k]=v;},append(child){this.children.push(child);},
    addEventListener(k,fn){listeners.set(k,fn);},
    emit(k,extra={}){let stopped=false;listeners.get(k)?.({...extra,stopPropagation(){stopped=true;}});return stopped;}
  };
}
test('host-native select wiring, KR/EN, no forwarding, boundary and stale controls',()=>{
  const doc={createElement(tag){return node(tag,doc);}},head=node('div',doc),row=node('div',doc);
  const model=H.create();let allowed=true;
  const binding=model.bind('P',['track']);
  const select=H.mount(head,row,binding,'track','Audio <literal>','ko',()=>allowed);
  assert.equal(select.tag,'select');assert.equal(select.attrs['aria-label'],'Audio <literal> · 트랙 높이');
  assert.deepEqual(select.children.map(o=>[o.value,o.textContent]),[['compact','좁게'],['normal','기본'],['expanded','넓게']]);
  assert.equal(select.value,'normal');assert.equal(row.dataset.trackHeight,'normal');
  for(const event of ['pointerdown','click','keydown'])assert.equal(select.emit(event),true);
  select.value='expanded';select.emit('change');
  assert.equal(row.dataset.trackHeight,'expanded');assert.equal(binding.get('track'),'expanded');
  allowed=false;select.value='compact';select.emit('change');assert.equal(select.value,'expanded');
  allowed=true;select.value='invalid';select.emit('change');assert.equal(select.value,'expanded');
  row.isConnected=false;select.value='compact';select.emit('change');assert.equal(binding.get('track'),'expanded');
  const next=model.bind('P',['track']);row.isConnected=true;
  select.value='compact';select.emit('change');assert.equal(next.get('track'),'expanded');
  const en=H.mount(node('div',doc),node('div',doc),next,'track','V1','en',()=>true);
  assert.equal(en.attrs['aria-label'],'V1 · Track height');
  assert.deepEqual(en.children.map(o=>o.textContent),['S','M','L']);
  assert.deepEqual(en.children.map(o=>o.attrs['aria-label']),['Small','Normal','Large']);
  assert.match(en.title,/S = Small, M = Normal, L = Large/);
  assert.equal(H.mount(head,row,null,'track','V1','en',()=>true),null);
});
test('editor registers before editor, uses stable IDs and does not redraw on select change',()=>{
  const root=path.join(__dirname,'..','static'),read=n=>fs.readFileSync(path.join(root,n),'utf8');
  const index=read('index.html'),editor=read('editor.js'),css=read('styles.css'),component=read('timeline-track-height.js');
  assert.ok(index.indexOf('/timeline-track-height.js')>0&&index.indexOf('/timeline-track-height.js')<index.indexOf('/editor.js'));
  assert.match(editor,/trackHeightView\?\.bind\(heightProject,project\.tracks\.map\(t=>t\.id\)\)/);
  assert.match(editor,/\(\)=>!drag&&!timelineScrubbing&&!root\.querySelector\('\.tl-line\.is-drop'\)&&project\.id===heightProject&&project\.tracks\.some\(track=>track\.id===t\.id\)/);
  assert.match(css,/\.tl-track\{height:52px/);
  assert.match(css,/\.tl-track\{height:39px/);
  assert.match(css,/data-track-height="compact"\]\{height:34px\}/);
  assert.match(css,/data-track-height="expanded"\]\{height:92px\}/);
  assert.doesNotMatch(component,/\b(?:fetch|localStorage|sessionStorage|XMLHttpRequest|renderTimeline|mutate)\b/);
});

assert.deepEqual(proofs,[
  'three explicit values, stable track IDs, isolated projects, stale binding and deletion',
  'track/project bounds, invalid IDs, LRU session-only reset, Map keys',
  'host-native select wiring, KR/EN, no forwarding, boundary and stale controls',
  'editor registers before editor, uses stable IDs and does not redraw on select change'
]);
console.log('CUT_TIMELINE_TRACK_HEIGHT_NODE_FOUR_PASS');
