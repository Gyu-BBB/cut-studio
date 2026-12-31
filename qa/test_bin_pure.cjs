'use strict';
// Media bin logic without a browser: metadata, filters, sorting, virtual window, usage, subclips, views, hover frames.
const assert=require('node:assert/strict');
const meta=require('../static/bin-metadata.js'),{viewAssets}=require('../static/media-bin.js'),list=require('../static/bin-virtual-list.js');
const views=require('../static/bin-views.js'),scrub=require('../static/hover-scrub.js'),subclips=require('../static/bin-subclips.js');
const usage=require('../static/asset-usage.js'),retime=require('../static/clip-retime.js');

const empty={tags:[],columns:[],items:{}};
let m=empty;
for(const [id,name,color] of [['red','인터뷰','red'],['green','B롤','green'],['blue','Final','blue']])m=meta.saveTag(m,{id,name,color}).meta;
assert.equal(meta.saveTag(m,{id:'x',name:' final ',color:'red'}).error,'duplicate');
assert.equal(meta.saveTag(m,{id:'x',name:'\n',color:'red'}).error,'name');
assert.equal(meta.saveTag(m,{id:'x',name:'새것',color:'black'}).error,'color');
m=meta.saveColumn(m,{id:'place',name:'장소'}).meta;

// 100 assets and an independent decision table: same category OR, different categories AND.
const kinds=['video','audio','image'],project={version:1,id:'p',fps:25,tracks:[{id:'v1',name:'V',type:'visual'},{id:'a1',name:'A',type:'audio'}],clips:[],
  assets:Array.from({length:100},(_,i)=>({id:'a'+i,name:'Clip '+String(i).padStart(3,'0'),type:kinds[i%3],duration:kinds[i%3]==='image'?undefined:1+i%7}))};
for(let i=0;i<100;i+=9)project.clips.push({id:'c'+i,trackId:kinds[i%3]==='audio'?'a1':'v1',kind:kinds[i%3],assetId:'a'+i,start:i/25,duration:.04,sourceIn:0});
const want=i=>({tags:[i%2?'red':null,i%4===0?'green':null,i%10===0?'blue':null].filter(Boolean),rating:i%6,date:i%5?'2026-0'+(1+i%9)+'-15':'',description:i%7?'':'서울 장면 '+i});
for(let i=0;i<100;i++){const w=want(i);m=meta.describe(m,['a'+i],{addTags:w.tags,rating:w.rating,date:w.date,description:w.description}).meta;}
const fresh=structuredClone(project);meta.store(project,m);
const reopened=JSON.parse(JSON.stringify(project));
const run=(p,options,filter)=>{const x=meta.read(p);return viewAssets(p,{...options,query:meta.fold(options.query),meta:{accepts:a=>meta.accepts(x,a.id,{...meta.NO_FILTER,...filter}),text:a=>meta.searchText(x,a),compare:(k,a,b)=>meta.compare(x,k,a,b)}},usage.build(p,retime)).assets.map(a=>Number(a.id.slice(1)));};
const cases=[
  [{},{tags:['red','green']},(i,w)=>w.tags.includes('red')||w.tags.includes('green')],
  [{},{tags:['green','blue'],tagMode:'all'},(i,w)=>w.tags.includes('green')&&w.tags.includes('blue')],
  [{type:'video+audio',usage:'unused'},{tags:['red'],rating:'3'},(i,w)=>i%3<2&&i%9!==0&&w.tags.includes('red')&&w.rating>=3],
  [{type:'image',usage:'used'},{},i=>i%3===2&&i%9===0],
  [{usage:'used'},{rating:'none'},(i,w)=>i%9===0&&!w.rating],
  [{query:'서울'},{from:'2026-03-01',to:'2026-06-30'},(i,w)=>w.description&&w.date>='2026-03-01'&&w.date<='2026-06-30'],
  [{query:'인터뷰'},{},(i,w)=>w.tags.includes('red')]
];
for(const [options,filter,expected] of cases){
  const rows=[...Array(100).keys()].filter(i=>expected(i,want(i)));
  assert.deepEqual(run(project,options,filter),rows);assert.deepEqual(run(reopened,options,filter),rows);
}
assert.deepEqual(run(project,{},{}),[...Array(100).keys()]);
// The same with 500 assets, each condition compared with a plain filter.
const many={version:1,id:'q',fps:25,clips:[],tracks:project.tracks,assets:Array.from({length:500},(_,i)=>({id:'a'+i,name:'Clip '+i,type:kinds[i%3],duration:kinds[i%3]==='image'?undefined:1+i%7}))};
let large=m;for(let i=100;i<500;i++){const w=want(i);large=meta.describe(large,['a'+i],{addTags:w.tags,rating:w.rating,date:w.date,description:w.description}).meta;}
meta.store(many,large);
for(const [options,filter,expected] of cases.filter(c=>!c[0].usage))assert.deepEqual(run(many,options,filter),[...Array(500).keys()].filter(i=>expected(i,want(i))));
// Three sort levels against a plain comparison; ties keep the project order and gaps come last.
const byDate=(a,b)=>{const x=want(a).date,y=want(b).date;return x===y?0:!x?1:!y?-1:x<y?1:-1;};
const byRating=(a,b)=>want(b).rating-want(a).rating,byType=(a,b)=>a%3-b%3;
assert.deepEqual(run(project,{sort:'dateDesc',secondary:'ratingDesc',third:'typeAsc'},{}),
  [...Array(100).keys()].sort((a,b)=>byDate(a,b)||byRating(a,b)||[0,1,2].indexOf(a%3)-[0,1,2].indexOf(b%3)||byType(a,b)||a-b));

// Editing: clearing a field removes it, a deleted tag disappears everywhere, undo data stays intact.
const before=JSON.stringify(m),cleared=meta.describe(m,['a1'],{removeTags:['red'],rating:0,date:'',description:''}).meta;
assert.equal(meta.compact(cleared).items.a1,undefined);assert.equal(JSON.stringify(m),before);
assert.ok(Object.values(meta.compact(meta.dropTag(m,'red')).items).every(r=>!r.tags?.includes('red')));
assert.equal(meta.describe(m,['a1'],{date:'2026-02-30'}).error,'date');assert.equal(meta.describe(m,['a1'],{addTags:['none']}).error,'tag');
const valued=meta.describe(m,['a1'],{values:{place:' 부산 '}}).meta;assert.equal(valued.items.a1.values.place,'부산');
assert.equal(meta.compact(meta.dropColumn(valued,'place')).items.a1.values,undefined);
meta.store(fresh,empty);assert.equal('binMetadata' in fresh,false);
const pruned=structuredClone(project);pruned.assets.shift();assert.equal(meta.prune(pruned),true);assert.equal(pruned.binMetadata.items.a0,undefined);assert.equal(meta.prune(pruned),false);
assert.equal(meta.line('  a\tb\n','40'),'a b');assert.equal(Array.from(meta.line('가'.repeat(60),40)).length,40);

// Virtual window.
assert.deepEqual(list.windowOf({count:500,rowHeight:50,viewTop:1000,viewHeight:300}),{first:16,last:30,rows:500,height:25000});
assert.deepEqual(list.windowOf({count:500,rowHeight:50,viewTop:-5000,viewHeight:300}),{first:0,last:10,rows:500,height:25000});
assert.equal(list.windowOf({count:500,columns:3,rowHeight:50,viewTop:1e6,viewHeight:300}).last,500);
assert.equal(list.windowOf({count:12,rowHeight:50,viewTop:0,viewHeight:10}).last,12);
assert.equal(list.scrollDelta(100,50,0,120),30);assert.equal(list.scrollDelta(10,50,40,120),-30);assert.equal(list.scrollDelta(50,50,0,120),0);
assert.deepEqual(list.gridOf(300,96),{columns:3,width:96,gap:6});

// Views, selection and keys.
const state=views.cleanState({view:'tree',tile:9999,columns:[{id:'uses',width:5},{id:'uses'},{id:'evil'},{id:'c:place',width:90}],collapsed:['f1',3],windows:[{folder:'f1',view:'table'},{}, {}, {}, {}]});
assert.deepEqual(state.columns,[{id:'name',width:180},{id:'uses',width:40},{id:'c:place',width:90}]);assert.equal(state.tile,280);assert.equal(state.windows.length,4);assert.deepEqual(state.collapsed,['f1']);
assert.equal(views.cleanState('broken').view,'cards');assert.deepEqual(views.moveColumn(state.columns,'uses',-1).map(c=>c.id),['uses','name','c:place']);
const tree=views.treeRows([{id:'x'},{id:'y'},{id:'z'}],[{id:'f1',name:'A'},{id:'f2',name:'B'}],{x:'f2',z:'f1'},['f1']);
assert.deepEqual(tree.map(r=>r.binKey??r.id),['folder:f1','folder:f2','x','folder:unfiled','y']);assert.equal(tree[0].count,1);
const ids=project.assets.map(a=>a.id);let pick={selected:new Set(),anchor:null};
pick=views.choose({ids,...pick},'a3');pick=views.choose({ids,...pick},'a22',{range:true});assert.equal(pick.selected.size,20);
const kept=pick.selected;pick=views.choose({ids:ids.slice(0,10),...pick},'a9',{toggle:true});assert.equal(pick.selected.size,19);assert.equal(kept.size,20);
assert.equal(views.step(ids,'a3','ArrowDown',3),'a6');assert.equal(views.step(ids,'a3','ArrowLeft',1),null);assert.equal(views.step(ids,'a0','ArrowUp'),'a0');assert.equal(views.step(ids,'a0','End'),'a99');
assert.equal(views.rateOf({sourceTechnical:{declaredRate:'30000/1001'}}),'29.97');assert.equal(views.rateOf({}),'');

// One asset five times in two sequences, exact IDs and frames; the unused asset stays unused.
const clip=(id,start,sourceIn=0)=>({id,trackId:'v',kind:'video',assetId:'src',start,sourceIn,duration:1});
const multi={version:1,id:'m',fps:25,assets:[{id:'src',name:'S',type:'video',duration:10},{id:'free',name:'F',type:'video',duration:10}],tracks:[{id:'v',name:'V',type:'visual'}],
  clips:[clip('one',0),clip('two',4,2),clip('three',8)],sequences:{active:'main',list:[{id:'main',name:'첫째'},{id:'s2',name:'둘째',data:{version:1,fps:50,tracks:[{id:'v',name:'V',type:'visual'}],clips:[clip('four',1),clip('five',3,1)]}}]}};
const graph=usage.build(multi,retime),rows=graph.rows.get('src');
assert.deepEqual(rows.map(r=>[r.clipId,r.start,r.sequenceId??null,r.fps??graph.fps]),[['one',0,null,25],['two',100,null,25],['three',200,null,25],['four',50,'s2',50],['five',150,'s2',50]]);
assert.equal(graph.rows.get('free').length,0);assert.deepEqual(viewAssets(multi,{usage:'unused'},graph).assets.map(a=>a.id),['free']);
for(const row of rows)assert.deepEqual(usage.resolve(usage.build(structuredClone(multi),retime),'m','src',row),row);
assert.equal(usage.matchSourceIn(multi,retime,'src',55).rows.length,1);
multi.sequences.list[1].data.clips[0].assetId='missing';assert.equal(usage.build(multi,retime),null);

// Subclips: all rows or none, exact frames, search, uses, a shorter source and another frame rate.
const sp={fps:30,assets:[{id:'src',name:'원본.mp4',type:'video',duration:10},{id:'img',name:'i',type:'image'}],binMetadata:{tags:[{id:'red',name:'인터뷰',color:'red'}],columns:[],items:{}}};
let n=0;const uid=()=>'id'+(++n),range=(name,inFrame,outFrame,extra={})=>({assetId:'src',name,inFrame,outFrame,...extra});
const four=subclips.plan(sp,[range('하나',0,30),range('둘',30,75,{tags:['red','gone']}),range('셋',75,76,{note:'메모'}),range('넷',200,300)],uid,meta);
assert.equal(four.ok,true);assert.deepEqual(four.rows[1],{id:'id2',assetId:'src',name:'둘',fps:30,inFrame:30,outFrame:75,tags:['red']});
for(const bad of [[],[range('x',0,30),range('y',30,30)],[range('x',0,301)],[range('',0,3)],[{...range('x',0,3),assetId:'img'}],[range('x',-1,3)],[range('x',.5,3)],'x'])assert.equal(subclips.plan(sp,bad,uid,meta).ok,false);
sp.binSubclips=four.rows;assert.equal(subclips.plan(sp,Array(497).fill(range('x',0,1)),uid,meta).ok,false);
assert.deepEqual(subclips.search(four.rows,sp,'인터뷰').map(r=>r.name),['둘']);assert.deepEqual(subclips.search(four.rows,sp,'원본 메모').map(r=>r.name),['셋']);
assert.deepEqual(subclips.usesOf(four.rows[1],[{sourceStart:30,sourceEnd:75},{sourceStart:74,sourceEnd:90},{sourceStart:75,sourceEnd:90}],30).map(u=>u.exact),[true,false]);
assert.equal(subclips.statusOf(four.rows[3],sp),'ok');sp.assets[0].duration=9;assert.equal(subclips.statusOf(four.rows[3],sp),'outside');
assert.deepEqual(subclips.rangeAt(four.rows[1],60),{inFrame:60,outFrame:150});assert.deepEqual(subclips.rangeAt({fps:60,inFrame:1,outFrame:2},24),{inFrame:0,outFrame:1});
subclips.dropTag(sp,'red');assert.equal('tags' in sp.binSubclips[1],false);subclips.transfer(sp,'src','new');assert.ok(sp.binSubclips.every(r=>r.assetId==='new'));
assert.equal(subclips.prune(sp),true);assert.equal('binSubclips' in sp,false);

// Hover frames of a three second clip, and a reader that never delivers a stale picture.
assert.deepEqual([.25,.5,.75].map(f=>scrub.frameAt(f,3,30)),[22,45,67]);assert.equal(scrub.frameAt(1,3,30),89);assert.equal(scrub.timeOf(22,30,3),22.5/30);
assert.equal(scrub.frameAt(scrub.stepFraction(22.5/90,1,3,30,true),3,30),23);assert.equal(scrub.posterFrame({frame:30,fps:30},3,25),25);assert.equal(scrub.posterFrame(undefined,3,30),9);
const cache=scrub.createCache(2);cache.set('a',1);cache.set('b',2);cache.get('a');cache.set('c',3);assert.equal(cache.get('b'),undefined);assert.equal(cache.get('a'),1);
(async()=>{
  const loaded=[],reader=scrub.createReader(async job=>{loaded.push(job.id);await new Promise(r=>setTimeout(r,2));return job.id;},{replace:true});
  const answers=await Promise.all([...Array(30).keys()].map(id=>reader.request({id})));
  assert.deepEqual(answers.filter(a=>a!==null),[29]);assert.deepEqual(loaded,[0,29]);
  const calm=scrub.createReader(async job=>{if(job.id===1)throw Error('broken');return job.id;});
  assert.deepEqual(await Promise.all([0,1,2].map(id=>calm.request({id},()=>id!==0))),[null,null,2]);
  let active=0,most=0;const queue=list.createQueue(4),jobs=[...Array(20).keys()].map(()=>new Promise(done=>queue.add(async()=>{most=Math.max(most,++active);await new Promise(r=>setTimeout(r,1));active--;done();})));
  await Promise.all(jobs);assert.equal(most,4);
  // 500 assets: work of one key press for search, filter and sort. Reported only, the machine may be busy.
  const big={version:1,id:'b',fps:25,clips:[],tracks:project.tracks,assets:Array.from({length:500},(_,i)=>({id:'b'+i,name:(i%2?'인터뷰 ':'Scene ')+i,type:'video',duration:1+i%90}))};
  const times=[];for(let i=0;i<20;i++){const t=performance.now();run(big,{query:'scene '+i,sort:'durationDesc',secondary:'nameAsc'},{});times.push(performance.now()-t);}
  console.log('BIN_PASS search p95 '+times.sort((a,b)=>a-b)[18].toFixed(1)+' ms');
})().catch(error=>{console.error(error);process.exit(1);});
