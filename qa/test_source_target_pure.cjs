'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{sourceTargets,plan}=require('../static/range-edit.js');
const tracks=[{id:'v1',name:'Active',type:'visual'},{id:'v2',name:'Target',type:'visual'},{id:'a',name:'Audio',type:'audio'},{id:'locked',name:'Locked',type:'visual',locked:true},{id:'caption',name:'Caption',type:'visual',role:'caption'},{id:'psd',name:'PSD',type:'visual',psdRaster:{}},{id:'matte',name:'Matte',type:'visual'},{id:'special',name:'Special',type:'visual'}];
const clips=[{id:'x',trackId:'v1',kind:'video',start:0,duration:1,sourceIn:0},{id:'y',trackId:'v2',kind:'video',start:1,duration:1,sourceIn:0},{id:'m',trackId:'special',kind:'video',start:0,duration:1,sourceIn:0,trackMatte:{track:'matte',mode:'alpha'}}];
const project={tracks,clips},prior=JSON.stringify(project);
assert.deepEqual(sourceTargets(project,'video'),[{id:'v1',name:'Active'},{id:'v2',name:'Target'}]);
assert.deepEqual(sourceTargets(project,'audio'),[{id:'a',name:'Audio'}]);
assert.deepEqual(sourceTargets(project,'image'),[]);
assert.deepEqual(sourceTargets({...project,tracks:[...tracks,tracks[0]]},'video'),[]);
assert.deepEqual(sourceTargets({...project,tracks:tracks.map(t=>t.id==='v2'?{...t,locked:true}:t)},'video'),[{id:'v1',name:'Active'}]);
const extra={id:'v3',name:'Third',type:'visual'};
const expanded={...project,tracks:[...tracks,extra]};
const baseRecipe={ownerId:'v2',enabled:false,bounds:[0,0,1,1]};
const br1={...baseRecipe,version:1,targetId:'v1',amount:.2};
const br2={...baseRecipe,version:2,targetIds:['v1','matte'],amount:.2};
const rgb={...baseRecipe,version:3,targetIds:['v1','matte'],rgb:[0,0,0]};
for(const [key,recipe] of [['trackAdjustment',br1],['trackAdjustment',br2],['trackColorAdjustment',rgb]]){
 const authored={...expanded,[key]:recipe},before=JSON.stringify(authored);
 assert.deepEqual(sourceTargets(authored,'video'),[{id:'v3',name:'Third'}]);
 assert.deepEqual(sourceTargets(authored,'audio'),[{id:'a',name:'Audio'}]);
 assert.equal(JSON.stringify(authored),before);
 for(const invalid of [null,{...recipe,ownerId:'missing'},{...recipe,ownerId:'a'},{...recipe,version:9},
   {...recipe,enabled:'false'},{...recipe,bounds:[0,0,0,1]}, {...recipe,extra:true},
   {...recipe,[recipe.version===1?'targetId':'targetIds']:recipe.version===1?'missing':['v1','missing']},
   Object.fromEntries(Object.entries(recipe).filter(([k])=>k!==(recipe.version===1?'targetId':'targetIds')))]){
   assert.deepEqual(sourceTargets({...expanded,[key]:invalid},'video'),[]);
   assert.deepEqual(sourceTargets({...expanded,[key]:invalid},'audio'),[]);
 }
}
assert.deepEqual(sourceTargets({...expanded,trackAdjustment:{...br2,targetIds:['v1','v1']}},'video'),[]);
assert.deepEqual(sourceTargets({...expanded,trackAdjustment:{...br2,targetIds:['v2']}},'video'),[]);
assert.deepEqual(sourceTargets({...expanded,trackColorAdjustment:{...rgb,targetIds:[]}},'video'),[]);
assert.deepEqual(sourceTargets({...expanded,trackAdjustment:{...br2,targetIds:Array(1)}},'video'),[]);
assert.deepEqual(sourceTargets({...expanded,trackAdjustment:{...br2,bounds:Array(4)}},'video'),[]);
assert.deepEqual(sourceTargets({...expanded,trackColorAdjustment:{...rgb,rgb:Array(3)}},'video'),[]);
assert.deepEqual(sourceTargets({...expanded,stillWorkingColor:'srgb-linear-16'},'video'),[]);
assert.deepEqual(sourceTargets({...expanded,clips:[{...clips[2],trackMatte:{track:'missing',mode:'alpha'}}]},'video'),[]);
for(const mode of ['insert','overwrite']){
 const result=plan({clips,targetId:'v2',mode,start:24,length:12,fps:24,maxFrame:240,newId:()=> 'slice'});
 assert.ok(!result.error);
 assert.equal(result.clips.find(c=>c.id==='x'),clips[0]);
 assert.equal(result.clips.find(c=>c.id==='m'),clips[2]);
 const y=result.clips.find(c=>c.id==='y');
 assert.equal(y.start,1.5);
 assert.equal(y.duration,mode==='insert'?1:.5);
 assert.equal(y.sourceIn,mode==='insert'?0:.5);
}
assert.equal(JSON.stringify(project),prior);
const read=name=>fs.readFileSync(path.join(__dirname,'../static',name),'utf8');
const editor=read('editor.js'),html=read('index.html'),locale=read('locale.js');
assert.ok(html.includes('<label id="source-target-label">삽입·덮어쓰기 대상 트랙<select id="source-target"></select></label>'));
assert.ok(locale.includes('"삽입·덮어쓰기 대상 트랙": "Insert/overwrite target track"'));
const refresh=editor.slice(editor.indexOf('  function refreshSourceTarget('),editor.indexOf('  function openSource('));
assert.ok(refresh.includes("session.targetId=target?.id??''"));
assert.ok(refresh.includes("$('source-insert').disabled=$('source-overwrite').disabled=!target"));
assert.ok(!refresh.includes('activeTrack=')&&!refresh.includes('mutate('));
const edit=editor.slice(editor.indexOf('  function editSourceRange('),editor.indexOf("  button('source-insert'"));
assert.ok(edit.includes('project!==session.projectRef||revision!==session.revision'));
assert.ok(edit.includes("targetId!==$('source-target').value"));
assert.ok(edit.includes('sourceTargets(project,asset.type).some(t=>t.id===targetId)'));
assert.ok(edit.indexOf('sourceTargets(project,asset.type).some(t=>t.id===targetId)')<edit.indexOf('CutStudioRangeEdit?.plan'));
console.log('CUT_SOURCE_TARGET_PURE_PASS');
