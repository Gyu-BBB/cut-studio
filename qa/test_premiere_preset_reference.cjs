'use strict';
// Pure in-memory tree and mounted callback tests. No XML fixture paths,
// browser launch, external libraries, native host or effect execution.
const test=require('node:test');
const assert=require('node:assert/strict');
global.window={};require('../static/premiere-preset-inspect.js');
const api=window.CutStudioPremierePreset;
const N=(tag,attrs={},children=[],text='')=>({tagName:tag,namespaceURI:null,
  attributes:Object.keys(attrs),children,textContent:text+children.map(n=>n.textContent).join(''),
  getAttribute:key=>Object.hasOwn(attrs,key)?attrs[key]:null,
  hasAttribute:key=>Object.hasOwn(attrs,key)});
const V=(tag,value)=>N(tag,{},[],value);
const R=(tag,key,index)=>N(tag,{ObjectRef:String(key),...(index===undefined?{}:{Index:String(index)})});
const classes={Tree:'177f2841-dd5b-43bd-9d9a-79e231bd47dd',BinTreeItem:'5e0f46fa-384f-4c09-bc53-0b8e2b7005b5',
  TreeItem:'025f59ac-1f29-42c0-9897-ada1059bd547',FilterPresetItem:'e56c9ba0-91cb-4f21-9174-c1b52448c6c9',
  FilterPreset:'ee52a7d2-069e-47f7-aa30-e3e3286b65a3',VideoFilterComponent:'d10da199-beea-4dd1-b941-ed3a78766d50'};
function document(opts={}){
  const q=x=>x+(opts.renumber||0);
  const obj=(tag,idx,version,children,extra={})=>N(tag,{ObjectID:String(q(idx)),Version:version,
      ...(classes[tag]?{ClassID:classes[tag]}:{}),...extra},children);
  const ref=(tag,idx,i)=>R(tag,q(idx),i);
  const label=n=>N('TreeItemBase',{},[V('Name',n)]);
  const base=opts.nested?8:3;
  const effectKind=opts.unsupportedEffect?'AudioFilterComponent':'VideoFilterComponent';
  const paramKind=opts.point?'PointComponentParam':'VideoComponentParam';
  const children=[ref('Tree',1),obj('Tree',1,'1',[ref('RootBin',2)]),
    obj('BinTreeItem',2,'4',[label('Root'),N('Items',{},[ref('Item',opts.cycle?2:base,0)])]),
    obj('TreeItem',3,'3',[N('TreeItemBase',{},[V('Name','Reference preset'),ref('Data',4)])]),
    obj('FilterPresetItem',4,'2',[N('FilterPresets',{},(opts.secondEffect?(opts.reverseEffects?[10,5]:[5,10]):[5]).map((id,i)=>ref('FilterPreset',id,i)))]),
    obj('FilterPreset',5,'3',[ref('Component',6),V('FilterMatchName','AE.ADBE Motion'),V('Type',opts.timing||'2'),
      V('AnchorInPoint','0'),V('AnchorOutPoint',opts.anchor||'254016000000')]),
    obj(effectKind,6,'7',[V('MatchName','AE.ADBE Motion'),...(opts.opaque?[V('PremiereFilterPrivateData',opts.opaque)]:[]),
      N('Component',{},[N('Params',{},(opts.secondParam?(opts.reverseParams?[12,7]:[7,12]):[opts.dangling?999:7]).map((id,i)=>ref('Param',id,i))),V('DisplayName','Motion'),V('Bypass','false')])]),
    obj(paramKind,7,opts.badVersion?'8':opts.point?'3':'9',[V('Name','Rotation'),V('UnitsString','°'),
      V('CurrentValue',opts.value??(opts.point?'1.2,3.4':'30.')),V('IsTimeVarying',opts.point?'false':'true'),
      ...(opts.point?[]:[V('Keyframes',opts.keyframes??'0,0.,5,0,0,1,0,1;254016000000,30.,5,0,0,1,0,1;')]),
      ...(opts.unknown?[V('UnknownPrivateField',opts.unknown)]:[])],opts.unknownAttr?{PrivateKey:opts.unknownAttr}:{})];
  if(opts.nested)children.push(obj('BinTreeItem',8,'4',[label('Folder'),N('Items',{},[ref('Item',3,0)])]));
  if(opts.secondEffect){
    children.push(obj('FilterPreset',10,'3',[ref('Component',11),V('FilterMatchName','AE.ADBE Spherize'),V('Type','2'),V('AnchorInPoint','0'),V('AnchorOutPoint','254016000000')]),
      obj('VideoFilterComponent',11,'7',[V('MatchName','AE.ADBE Spherize'),N('Component',{},[N('Params',{},[ref('Param',opts.shareParameter?7:13,0)]),V('DisplayName','Spherize'),V('Bypass','false')])]))
    if(!opts.shareParameter)children.push(obj('VideoComponentParam',13,'9',[V('Name','Rotation'),V('UnitsString','°'),V('CurrentValue',opts.value??'30.'),V('IsTimeVarying','true'),V('Keyframes',opts.keyframes??'0,0.,5,0,0,1,0,1;254016000000,30.,5,0,0,1,0,1;')]));
  }
  if(opts.secondParam)children.push(obj('VideoComponentParam',12,'9',[V('Name','Scale'),V('UnitsString','%'),V('CurrentValue','100'),V('IsTimeVarying','false')]));
  if(opts.unused)children.push(obj('Unused',9,'1',[V('Name',opts.unused)]));
  if(opts.duplicate)children.push(obj('Unused',7,'1',[]));
  return N('PremiereData',{Version:'3'},children);
}
const diffBy=(r,suffix)=>r.differences.find(d=>d.field.endsWith(suffix));
const assertNoEquivalence=x=>{
  assert.equal(x.wholePresetEquivalenceVerified,false);assert.equal(x.recordedFieldsOnly,true);
  assert.equal(x.rawUnitsUnverified,true);assert.equal(x.applied,false);
};

test('original inspector and approved count-only result remain unchanged',()=>{
  const plan=api.parseTree(document({opaque:'PRIVATE_OPAQUE',unused:'IGNORED_LABEL'}));
  const fx=plan.presets[0].effects[0];assert.equal(fx.matchName,'AE.ADBE Motion');
  assert.deepEqual(fx.parameters[0].keyframes,[{ticks:'0',seconds:0,value:0},{ticks:'254016000000',seconds:1,value:30}]);
  assert.deepEqual(api.summarize(plan),{kind:'approved_premiere_preset_diagnostic',presetCount:1,knownMotionCount:1,
    knownSpherizeCount:0,otherVideoEffectCount:0,unsupportedEffectCount:0,parameterCount:1,animatedParameterCount:1,
    unsupportedParameterCount:0,opaqueEffectCount:1,rawUnitsUnverified:true,applied:false});
  assert.doesNotMatch(JSON.stringify(plan),/PRIVATE_OPAQUE|IGNORED_LABEL/);
});

test('exact decimals, all scalar key tokens and non-safe-integer ticks differ lexically',()=>{
  const a='0.123456789012345678',b='0.123456789012345679';assert.equal(Number(a),Number(b));
  const first=document({value:a,anchor:'9007199254740992',timing:'002',keyframes:'0,0.,5,0,0,1,0,1;254016000000,30.,5,0,0,1,0,1;'});
  const last=document({value:b,anchor:'9007199254740993',timing:'2',keyframes:'0,0.,5,0,0,1,0,2;254016000000,30.,5,0,0,1,0,1;'});
  const prior=JSON.stringify(api.parseTree(first)),r=api.compareTrees(first,last);
  assert.equal(r.status,'recorded-different');assert.equal(r.differenceCount,4);assert.equal(r.unrepresentedContent,false);
  assert.deepEqual(diffBy(r,'/current').before.value,a);assert.deepEqual(diffBy(r,'/current').after.value,b);
  assert.deepEqual(diffBy(r,'/keys/0').before.value,['0','0.','5','0','0','1','0','1']);
  assert.deepEqual(diffBy(r,'/keys/0').after.value,['0','0.','5','0','0','1','0','2']);
  assert.equal(diffBy(r,'/anchor-out').after.value,'9007199254740993');assert.equal(diffBy(r,'/timing-code').before.value,'002');
  assert.equal(JSON.stringify(api.parseTree(first)),prior);assertNoEquivalence(r);
});

test('ordered folder hierarchy and exact point lexical coordinates',()=>{
  const first=document(),nested=document({nested:true});
  assert.deepEqual(api.parseTree(first),api.parseTree(nested));
  const r=api.compareTrees(first,nested);assert.equal(r.status,'recorded-different');assert.ok(r.differenceCount>0);assertNoEquivalence(r);
  const renamedIds=api.compareTrees(first,document({renumber:100}));assert.equal(renamedIds.status,'recorded-match');
  assert.equal(renamedIds.differenceCount,0);assertNoEquivalence(renamedIds);
  const point=api.compareTrees(document({point:true,value:'1.2300,4'}),document({point:true,value:'1.23,4'}));
  assert.equal(point.differenceCount,1);assert.deepEqual(diffBy(point,'/current').before.value,['1.2300','4']);
  assert.deepEqual(diffBy(point,'/current').after.value,['1.23','4']);assertNoEquivalence(point);
});

test('effect and parameter ordering plus shared reference topology are not flattened',()=>{
  for(const [before,after,suffix] of [
    [{secondEffect:true},{secondEffect:true,reverseEffects:true},'/match'],
    [{secondParam:true},{secondParam:true,reverseParams:true},'/name'],
    [{secondEffect:true},{secondEffect:true,shareParameter:true},'/reference']]){
    const q=api.compareTrees(document(before),document(after));assert.equal(q.status,'recorded-different');
    assert.ok(diffBy(q,suffix));assertNoEquivalence(q);
  }
});

test('unsupported or private contents always make equal recorded fields inconclusive',()=>{
  const examples=[{opaque:'PRIVATE_PAYLOAD'},{unused:'PRIVATE_PAYLOAD'},{unknown:'PRIVATE_PAYLOAD'},
    {unknownAttr:'PRIVATE_PAYLOAD'},{unsupportedEffect:true},{badVersion:true},{keyframes:'0,2.,5,0;'}];
  for(const example of examples){
    const doc=document(example),r=api.compareTrees(doc,doc);
    assert.equal(r.status,'inconclusive',JSON.stringify(example));assert.equal(r.differenceCount,0);
    assert.equal(r.unrepresentedContent,true);assert.doesNotMatch(JSON.stringify(r),/PRIVATE_PAYLOAD/);assertNoEquivalence(r);
  }
  const opaqueChange=api.compareTrees(document({opaque:'PRIVATE_PAYLOAD'}),document({opaque:'OTHER_PRIVATE_PAYLOAD'}));
  assert.equal(opaqueChange.status,'inconclusive');assert.equal(opaqueChange.differenceCount,0);
  assert.doesNotMatch(JSON.stringify(opaqueChange),/PRIVATE_PAYLOAD/);
  const changed=api.compareTrees(document({opaque:'PRIVATE_PAYLOAD'}),document({opaque:'OTHER_PRIVATE_PAYLOAD',value:'31.'}));
  assert.equal(changed.status,'recorded-different');assert.ok(changed.unrepresentedContent);assertNoEquivalence(changed);
});

test('malformed graph rejects, bounded difference report remains explicit',()=>{
  for(const opts of [{dangling:true},{cycle:true},{duplicate:true}])
    assert.throws(()=>api.compareTrees(document(),document(opts)),/INVALID/);
  const keys=(x)=>Array.from({length:80},(_,i)=>`${i},${x},5,0,0,1,0,1;`).join('');
  const r=api.compareTrees(document({keyframes:keys('0.')}),document({keyframes:keys('1.')}));
  assert.equal(r.differenceCount,80);assert.equal(r.differences.length,64);assert.equal(r.truncated,true);assertNoEquivalence(r);
});

function element(tag){return {tag,open:false,value:'',disabled:false,dataset:{},children:[],handlers:{},_text:'',
  get textContent(){return this._text+this.children.map(x=>x.textContent||'').join('');},set textContent(x){this._text=x;this.children=[];},
  append(...xs){this.children.push(...xs);},replaceChildren(...xs){this.children=xs;this._text='';},
  addEventListener(n,f){this.handlers[n]=f;},showModal(){this.open=true;},close(){this.open=false;this.handlers.close?.();}};}

test('mounted local comparison resets on baseline replacement, panel close and stale reads',async()=>{
  const ids=Object.fromEntries(['dialog','file','status','report','open','close','compare-file','compare-status','compare-report'].map(k=>[k,element(k)]));
  global.document={getElementById:id=>ids[id.replace('prfpset-','')],documentElement:{lang:'en'},createElement:element,
    createTextNode:text=>({textContent:text})};
  global.DOMParser=class{parseFromString(text){return {documentElement:text==='base'?document():text==='next'?document({value:'31.'}):document({dangling:true})};}};
  const file=(text,promise)=>({name:'owned.prfpset',size:text.length,arrayBuffer:()=>promise||Promise.resolve(new TextEncoder().encode(text))});
  const send=async(k,f)=>{const p=ids[k];p.files=[f];await p.handlers.change();};
  global.fetch=()=>{throw Error('no request');};api.mount();ids.open.onclick();assert.ok(ids['compare-file'].disabled);
  await send('file',file('base'));assert.ok(!ids['compare-file'].disabled);
  await send('compare-file',file('next'));assert.match(ids['compare-status'].textContent,/differences: 1/);
  assert.match(ids['compare-report'].textContent,/30\." → "31\./);assert.match(ids['compare-report'].textContent,/unverified/);
  let finish;const pending=new Promise(resolve=>{finish=resolve;});
  ids['compare-file'].files=[file('next',pending)];const old=ids['compare-file'].handlers.change();
  await send('file',file('next'));finish(new TextEncoder().encode('base'));await old;
  assert.equal(ids['compare-status'].textContent,'');assert.equal(ids['compare-report'].textContent,'');
  await send('compare-file',file('bad'));assert.match(ids['compare-status'].textContent,/malformed/);
  ids.close.onclick();assert.ok(ids['compare-file'].disabled);assert.equal(ids['compare-status'].textContent,'');
  ids.open.onclick();assert.ok(ids['compare-file'].disabled);
});


// Pure wrapper execution in a VM with a mock stdin/stdout and fixed shared
// source lookup. No worker launch, SDK, actual browser or filesystem access
// inside the adapter. The only read is its checked-in trusted source.
test('approved fixed native reference adapter sends aggregate only, legacy counts unchanged',()=>{
  const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
  const source=fs.readFileSync(path.resolve(__dirname,'../native/premiere-preset-diagnostic.cjs'),'utf8');
  function encode(node){return {tag:node.tagName,ns:node.namespaceURI,attrs:Object.fromEntries(node.attributes.map(k=>[k,node.getAttribute(k)])),text:node.textContent,children:node.children.map(encode)};}
  function call(data,args){
    const callbacks={},chunks=[];let context;
    const process={argv:['node','adapter',...args],stdin:{on:(k,f)=>{callbacks[k]=f;},destroy(){throw Error('limit');}},stdout:{write:x=>chunks.push(x)},exit(){throw Error('exit');}};
    context=vm.createContext({process,Buffer,require:name=>{
      assert.equal(name,'../static/premiere-preset-inspect.js');context.window.CutStudioPremierePreset=api;
    }});
    vm.runInContext(source,context);callbacks.data(Buffer.from(JSON.stringify(data)));callbacks.end();
    return {output:chunks.join(''),exitCode:process.exitCode};
  }
  const clean=document(),other=document({value:'0.123456789012345679',opaque:'PRIVATE_OPAQUE'});
  const ref=call([encode(clean),encode(other)],['--reference']);assert.equal(ref.exitCode,undefined);
  const direct=api.compareTrees(clean,other),record=JSON.parse(ref.output);
  assert.equal(record.kind,'approved_premiere_preset_reference');assert.equal(record.status,direct.status);
  assert.equal(record.differenceCount,direct.differenceCount);assert.deepEqual(record.beforeCoverage,direct.beforeCoverage);
  assert.deepEqual(record.afterCoverage,direct.afterCoverage);assert.equal(record.unrepresentedContent,true);
  assert.equal(record.valuesReturned,false);assert.equal(record.pathsReturned,false);assert.equal(record.actualHostVerified,false);
  assertNoEquivalence(record);assert.doesNotMatch(ref.output,/PRIVATE_OPAQUE|Rotation|Reference preset|0\.123456789012345679|differences/);
  for(const [a,b,status] of [[document(),document({renumber:100}),'recorded-match'],[other,other,'inconclusive']]){
    const result=JSON.parse(call([encode(a),encode(b)],['--reference']).output);
    assert.equal(result.status,status);assert.equal(result.differenceCount,0);assertNoEquivalence(result);
  }
  const old=call(encode(other),[]);assert.deepEqual(JSON.parse(old.output),api.summarize(api.parseTree(other)));
  for(const malformed of [[encode(clean)],encode(clean),[encode(clean),encode(document({dangling:true}))]]){
    const result=call(malformed,['--reference']);assert.equal(result.exitCode,1);assert.equal(result.output,'');
  }
  assert.throws(()=>call(encode(clean),['--unknown']),/exit/);
});
