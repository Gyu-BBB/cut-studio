'use strict';
// Synthetic read-only projection and mounted controls, not a physical browser.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const proofs=[];
function test(name,fn){fn();proofs.push(name);}

const {viewAssets,mount}=require('../static/media-bin.js');
const {build}=require('../static/asset-usage.js'),retime=require('../static/clip-retime.js');
function project(){
  return {version:1,id:'test-project',fps:25,assets:[
    {id:'vid',name:'Zulu',type:'video',duration:12,hasAudio:true},
    {id:'img',name:'Café',type:'image',duration:99},
    {id:'aud',name:'Alpha',type:'audio',duration:8},
    {id:'vid2',name:'CAFÉ',type:'video',duration:8},
    {id:'img2',name:'Beta',type:'image'}],
    tracks:[{id:'v',name:'Visual',type:'visual'},{id:'a',name:'Audio',type:'audio'}],
    mediaBin:{folders:[{id:'f',name:'Folder'}],assignments:{img:'f',vid2:'f',vid:'f'}},
    clips:[{id:'c',trackId:'v',kind:'image',assetId:'img',start:0,duration:2},
           {id:'detached',trackId:'a',kind:'audio',assetId:'vid',audioFromVideo:true,start:0,duration:1,sourceIn:1}]};
}
const graph=p=>build(p,retime);
const ids=x=>x.assets.map(a=>a.id);

test('combined folder, name, type and validated direct usage filters',()=>{
  const p=project(),g=graph(p);assert.ok(g);const before=JSON.stringify(p);
  assert.deepEqual(ids(viewAssets(p,{folder:'f',query:'CAFE\u0301',type:'video',usage:'unused'},g)),['vid2']);
  assert.deepEqual(ids(viewAssets(p,{folder:'f',query:'CAFE\u0301',type:'image',usage:'used'},g)),['img']);
  assert.deepEqual(ids(viewAssets(p,{usage:'used'},g)),['vid','img']); // includes only audio-from-video use
  assert.deepEqual(ids(viewAssets(p,{folder:'unfiled',usage:'unused'},g)),['aud','img2']);
  assert.equal(JSON.stringify(p),before);
});

test('stable name and duration ordering, untouched stored order',()=>{
  const p=project(),g=graph(p),before=JSON.stringify(p);
  assert.deepEqual(ids(viewAssets(p,{},g)),['vid','img','aud','vid2','img2']);
  assert.deepEqual(ids(viewAssets(p,{sort:'nameAsc'},g)),['aud','img2','img','vid2','vid']);
  assert.deepEqual(ids(viewAssets(p,{sort:'nameDesc'},g)),['vid','img','vid2','img2','aud']);
  assert.deepEqual(ids(viewAssets(p,{sort:'durationDesc'},g)),['vid','aud','vid2','img','img2']);
  assert.equal(JSON.stringify(p),before);
});

test('unknown or unsupported direct usage never labels source unused',()=>{
  const p=project(),g=graph(p);
  for(const bad of [null,{...g,projectId:'wrong'},{...g,fps:60},{...g,rows:new Map()}]){
    const v=viewAssets(p,{usage:'unused',type:'video'},bad);
    assert.equal(v.usageAvailable,false);assert.deepEqual(ids(v),['vid','vid2']);
  }
  for(const q of [{...p,version:2},{...p,nestedTimeline:{}},{...p,clipGroups:[]}]){
    const v=viewAssets(q,{usage:'unused'},g);
    assert.equal(v.usageAvailable,false);assert.deepEqual(ids(v),ids(viewAssets(p,{},g)));
  }
  p.clips[0].assetId='missing';assert.equal(graph(p),null);
  assert.deepEqual(ids(viewAssets(p,{usage:'used'},graph(p))),ids(viewAssets(p)));
});

test('clip add/remove and restored snapshot use current graph, never persist view state',()=>{
  const p=project(),before=JSON.stringify(p);
  p.clips=p.clips.filter(c=>c.id!=='c');
  assert.deepEqual(ids(viewAssets(p,{usage:'unused'},graph(p))),['img','aud','vid2','img2']);
  p.clips.push({id:'new',trackId:'v',kind:'video',assetId:'vid2',start:0,sourceIn:0,duration:1});
  assert.deepEqual(ids(viewAssets(p,{usage:'used'},graph(p))),['vid','vid2']);
  const restored=JSON.parse(before);
  assert.deepEqual(ids(viewAssets(restored,{usage:'used'},graph(restored))),['vid','img']);
});

test('mounted controls combine, relocalize, disable unknown usage, reset on project switch without commit',()=>{
  class Element{
    constructor(tag,parent=null){this.tag=tag;this.parentElement=parent;this.children=[];this.dataset={};this.listeners={};this.attrs={};this.value='';this.textContent='';this.open=false;this.hidden=false;this.disabled=false;this.classList={toggle(){}};}
    append(...nodes){for(const n of nodes){n.parentElement=this;this.children.push(n);}}
    insertBefore(node,old){node.parentElement=this;this.children.splice(this.children.indexOf(old),0,node);}
    replaceChildren(...nodes){this.children=[];this.append(...nodes);}
    setAttribute(key,value){this.attrs[key]=value;}
    addEventListener(key,fn){this.listeners[key]=fn;}
    emit(key){this.listeners[key]?.({preventDefault(){}});}
    close(){this.open=false;}
  }
  const body=new Element('body'),parent=new Element('div'),list=new Element('div');body.append(parent);parent.append(list);list.id='asset-list';
  const find=(node,id)=>node.id===id?node:node.children.map(n=>find(n,id)).find(Boolean);
  const doc={body,documentElement:{lang:'ko'},createElement:tag=>new Element(tag),getElementById:id=>find(body,id)};
  const handlers={};global.document=doc;global.window={addEventListener:(k,v)=>{handlers[k]=v;}};
  let p=project(),api,last,commits=0;
  const get=id=>doc.getElementById(id), refresh=()=>{last=api.visible(p);};
  try{
    api=mount({getProject:()=>p,getUsageGraph:graph,refresh,commit(){commits++;}});refresh();
    const change=(id,value)=>{const n=get(id);n.value=value;n.emit('change');};
    assert.deepEqual(last.map(a=>a.id),p.assets.map(a=>a.id));
    assert.equal(get('media-bin-secondary-sort').disabled,true);
    change('media-bin-sort','typeAsc');assert.equal(get('media-bin-secondary-sort').disabled,false);
    change('media-bin-secondary-sort','nameAsc');
    assert.deepEqual(last.map(a=>a.id),['vid2','vid','aud','img2','img']);
    change('media-bin-sort','durationAsc');assert.equal(get('media-bin-secondary-sort').value,'nameAsc');
    assert.deepEqual(last.map(a=>a.id),['aud','vid2','vid','img2','img']);
    change('media-bin-sort','nameDesc');assert.equal(get('media-bin-secondary-sort').value,'original');
    change('media-bin-secondary-sort','nameAsc');assert.equal(get('media-bin-secondary-sort').value,'original');
    change('media-bin-sort','original');assert.equal(get('media-bin-secondary-sort').disabled,true);
    change('media-bin-folder','f');change('media-bin-type','video');change('media-bin-usage','unused');
    assert.deepEqual(last.map(a=>a.id),['vid2']);
    assert.equal(get('media-bin-count').textContent,'1 / 5개 표시');
    change('media-bin-sort','nameDesc');assert.equal(get('media-bin-sort').value,'nameDesc');
    doc.documentElement.lang='en';handlers['cutstudio:language']();refresh();
    assert.equal(get('media-bin-sort').attrs['aria-label'],'Sort media');
    assert.equal(get('media-bin-secondary-sort').attrs['aria-label'],'Secondary media sort');
    assert.equal(get('media-bin-usage').value,'unused');
    p.clips[0].assetId='missing';refresh();
    assert.equal(get('media-bin-usage').disabled,true);
    assert.equal(get('media-bin-usage').value,'all');
    assert.equal(get('media-bin-filter-status').hidden,false);
    assert.deepEqual(last.map(a=>a.id),['vid','vid2']);
    p=project();p.id='other';refresh();
    assert.equal(get('media-bin-usage').disabled,false);
    assert.equal(get('media-bin-folder').value,'all');
    assert.equal(get('media-bin-type').value,'all');
    assert.equal(get('media-bin-sort').value,'original');
    assert.equal(get('media-bin-secondary-sort').value,'original');assert.equal(get('media-bin-secondary-sort').disabled,true);
    assert.deepEqual(last.map(a=>a.id),p.assets.map(a=>a.id));
    assert.equal(commits,0);
  }finally{delete global.document;delete global.window;}
});

test('actual extracted pendingProxyIds handles sort, visibility and owner reset',()=>{
  const editor=fs.readFileSync(path.join(__dirname,'../static/editor.js'),'utf8');
  const start='  function pendingProxyIds(){',end='  function refreshProxyBatch(){';
  assert.equal(editor.split(start).length,2);assert.equal(editor.split(end).length,2);
  const a=editor.indexOf(start),b=editor.indexOf(end,a);
  assert.ok(a>=0&&b>a&&b-a<1024);
  const src=editor.slice(a,b);
  const p={id:'original',assets:[
    {id:'one',type:'video'},{id:'two',type:'video'},{id:'three',type:'video'},
    {id:'ready',type:'video',proxyUrl:'fixture-only'}, {id:'busy',type:'video'}, {id:'audio',type:'audio'}]};
  let visible=[...p.assets].reverse();
  const sandbox={project:p,proxyPickOwner:p.id,proxyPicks:new Set(p.assets.map(a=>a.id)),
    proxies:new Set(['busy']),visibleAssets:()=>visible};
  vm.createContext(sandbox);
  const fn=vm.runInContext(src+'\n;pendingProxyIds',sandbox,{timeout:1000});
  assert.equal(typeof fn,'function');
  assert.deepEqual(Array.from(fn()),['one','two','three']);
  visible=[p.assets[2],p.assets[0],p.assets[3],p.assets[4]];
  assert.deepEqual(Array.from(fn()),['one','three']);
  sandbox.project={id:'different',assets:[p.assets[0],p.assets[2]]};
  assert.deepEqual(Array.from(fn()),[]);
  assert.equal(sandbox.proxyPickOwner,'different');assert.equal(sandbox.proxyPicks.size,0);
  sandbox.proxyPicks.add('three');sandbox.proxyPicks.add('one');
  assert.deepEqual(Array.from(fn()),['one','three']);
});
test('two-level sorting, distinct key families, stable ties and untimed ordering',()=>{
  const p=project(),g=graph(p),before=JSON.stringify(p);
  assert.deepEqual(ids(viewAssets(p,{sort:'typeAsc',secondary:'nameAsc'},g)),['vid2','vid','aud','img2','img']);
  assert.deepEqual(ids(viewAssets(p,{sort:'durationAsc',secondary:'nameDesc'},g)),['vid2','aud','vid','img','img2']);
  assert.deepEqual(ids(viewAssets(p,{sort:'durationDesc',secondary:'nameAsc'},g)),['vid','aud','vid2','img2','img']);
  assert.deepEqual(ids(viewAssets(p,{sort:'nameAsc',secondary:'typeAsc'},g)),['aud','img2','vid2','img','vid']);
  assert.deepEqual(ids(viewAssets(p,{sort:'nameAsc',secondary:'nameDesc'},g)),['aud','img2','img','vid2','vid']);
  assert.deepEqual(ids(viewAssets(p,{sort:'original',secondary:'typeAsc'},g)),p.assets.map(a=>a.id));
  assert.deepEqual(ids(viewAssets(p,{sort:'bogus',secondary:'nameAsc'},g)),p.assets.map(a=>a.id));
  assert.deepEqual(ids(viewAssets(p,{folder:'f',query:'cafe\u0301',type:'video',usage:'unused',sort:'typeAsc',secondary:'durationDesc'},g)),['vid2']);
  assert.equal(JSON.stringify(p),before);
  // Distinct criteria tie: retain original order rather than reorder the bin.
  const q={...p,assets:[{id:'a',type:'video',name:'same',duration:2},{id:'b',type:'video',name:'SAME',duration:2}]};
  assert.deepEqual(ids(viewAssets(q,{sort:'nameAsc',secondary:'durationDesc'})),['a','b']);
});
assert.deepEqual(proofs,[
  'combined folder, name, type and validated direct usage filters',
  'stable name and duration ordering, untouched stored order',
  'unknown or unsupported direct usage never labels source unused',
  'clip add/remove and restored snapshot use current graph, never persist view state',
  'mounted controls combine, relocalize, disable unknown usage, reset on project switch without commit',
  'actual extracted pendingProxyIds handles sort, visibility and owner reset',
  'two-level sorting, distinct key families, stable ties and untimed ordering'
]);
console.log('CUT_MEDIA_BIN_SECONDARY_SORT_PASS');
