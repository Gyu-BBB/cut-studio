'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const {scan,plan,survey,removal}=require('../static/unused-bin-assets.js');
function fixture(){
 const assets=Array.from({length:10},(_,i)=>({id:'a'+i,name:'Source '+i,type:'image',url:'/media/a'+i,duration:5,width:16,height:16,hasAudio:false}));
 return {version:1,id:'p',name:'Fixed',fps:25,width:720,height:720,tracks:[{id:'t',name:'Visual',type:'visual'}],assets,clips:[0,1,2].map(i=>({id:'c'+i,trackId:'t',kind:'image',assetId:'a'+i,start:i,duration:1,sourceIn:0})),markers:[{id:'m',name:'Mark',time:1}],exportRange:{},projectMetadata:{author:'Fixed',includeInExport:false},projectNotes:[{id:'n',frame:0,text:'Fixed'}],mediaBin:{folders:[{id:'f',name:'Folder'}],assignments:{a0:'f',a3:'f',a4:'f'}}};
}
test('10 sources / 3 used / 7 unused; selected subset only and all other fields unchanged',()=>{
 const p=fixture(),before=JSON.stringify(p),s=scan(p);assert.equal(s.used,3);assert.deepEqual(s.rows.map(x=>x.id),['a3','a4','a5','a6','a7','a8','a9']);
 const r=plan(p,['a3','a9']);assert.deepEqual(r.assets.map(x=>x.id),['a0','a1','a2','a4','a5','a6','a7','a8']);assert.deepEqual(r.mediaBin,{folders:p.mediaBin.folders,assignments:{a0:'f',a4:'f'}});assert.equal(JSON.stringify(p),before);
 assert.deepEqual(plan(p,s.rows.map(x=>x.id)).assets,p.assets.slice(0,3));
});
test('used/duplicate/missing/empty selections and unknown reference paths refuse',()=>{
 const p=fixture();
 for(const ids of [['a0'],['a3','a3'],['missing'],[]])assert.deepEqual(plan(p,ids),{error:'selection'});
 for(const change of [p=>p.version=2,p=>p.clipGroups=[],p=>p.clips[0].matteAssetId='a3',p=>p.assets[0].otherAsset='a3',p=>p.mediaBin.assignments.a9='unknown',p=>p.clips[0].assetId='missing',p=>p.tracks[0].role='caption',p=>p.assets[0].proxyUrl='/proxy/a3']){
  const q=fixture();change(q);const before=JSON.stringify(q);assert.deepEqual(plan(q,['a3']),{error:'scope'});assert.equal(JSON.stringify(q),before);
 }
});

test('static served registration, full stale checks and one project mutation; no media deletion',()=>{
 const fs=require('node:fs'),path=require('node:path');
 const read=n=>fs.readFileSync(path.join(__dirname,'..',n),'utf8');
 const source=read('static/unused-bin-assets.js'),editor=read('static/editor.js'),index=read('static/index.html'),server=read('server.py');
 assert.ok(server.includes("'render-queue.js'")&&server.includes("'unused-bin-assets.js'"));
 assert.ok(index.indexOf('/unused-bin-assets.js')<index.indexOf('/editor.js'));
 assert.ok(source.includes('getProject()===session.p&&getRevision()===session.rev&&!busy()&&JSON.stringify(session.p)===session.snapshot'));
 assert.ok(source.includes('JSON.stringify(result.removed)!==approved.rows'));
 assert.ok(!source.includes('fetch('));
 assert.ok(/commit:result=>mutate\(\(\)=>\{[^]{0,200}Object\.assign\(project,result\.fields\);[^]{0,400}\},\['미사용 미디어 등록 제거','Remove unused media'\]\)/.test(editor));
});

test('projects with features: every asset that a feature names stays, only bin data of removed assets goes',()=>{
 const p=fixture();
 Object.assign(p,{version:2,clipGroups:[],mattes:[{assetId:'a3'}],sequences:[{id:'s',name:'a9',clips:[{assetId:'a4'}]}],binEffects:{a5:[{lut:'a6'}]},binLabels:{a7:'red',a1:'blue'},binOrder:['a0','a7','a8'],binNotes:[{assetId:'a8',text:'x'},{assetId:'a0',text:'y'}]});
 p.clips[0].matteAssetId='a6';const before=JSON.stringify(p),s=survey(p);
 assert.equal(scan(p).error,'scope');assert.deepEqual([s.used,s.total,s.rows.map(r=>r.id)],[6,10,['a5','a7','a8','a9']]);
 const r=removal(p,['a5','a7','a8']),next={...p,...r.fields};
 assert.deepEqual(next.assets.map(a=>a.id),['a0','a1','a2','a3','a4','a6','a9']);assert.deepEqual(next.binEffects,{});assert.deepEqual(next.binLabels,{a1:'blue'});
 assert.deepEqual(next.binOrder,['a0']);assert.deepEqual(next.binNotes,[{assetId:'a0',text:'y'}]);assert.deepEqual(next.mediaBin,p.mediaBin);
 for(const key of ['clips','tracks','mattes','sequences','clipGroups','markers'])assert.equal(next[key],p[key]);
 assert.equal(JSON.stringify(p),before);assert.deepEqual(removal(p,['a3']),{error:'selection'});assert.deepEqual(removal(p,['a5','a5']),{error:'selection'});
 const plain=fixture(),direct=removal(plain,['a3','a9']);assert.deepEqual(Object.keys(direct.fields).sort(),['assets','mediaBin']);assert.equal(survey(plain).used,3);
 for(const broken of [null,{},{assets:[],clips:[{assetId:'gone'}]},{assets:[{id:'a',name:'a'},{id:'a',name:'b'}],clips:[]}])assert.equal(survey(broken).error,'scope');
});
// Media that only serves as a matte in the effects of a source, a track or the programme stays.
{
  const assert=require('node:assert/strict'),{survey}=require('../static/unused-bin-assets.js');
  const asset=id=>({id,name:id,type:'image',duration:5,width:64,height:64,hasAudio:false,url:'/media/'+id});
  const stack={effects:[{type:'assetMatte',enabled:true,matteAsset:'matte'}]},track={id:'t',name:'t',type:'visual',muted:false};
  const base={version:1,id:'p',name:'p',width:1280,height:720,fps:30,tracks:[track],assets:['one','matte','spare'].map(asset),clips:[],markers:[],exportRange:{}};
  for(const extra of [{masterEffects:stack},{tracks:[{...track,trackEffects:stack}]},{binEffects:{one:stack}}])
    assert.deepEqual(survey({...base,...extra}).rows.map(r=>r.id),['one','spare']);
}
