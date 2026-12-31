'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {build,references,resolve,timecode}=require('../static/asset-usage.js'),retime=require('../static/clip-retime.js');
function project(){
  return {id:'fixed-project',fps:25,tracks:[{id:'v1',name:'영상 1',type:'visual'},{id:'v2',name:'Video 2',type:'visual'},{id:'a1',name:'Audio',type:'audio'}],
    assets:[{id:'source',name:'Reference',type:'video',duration:40,hasAudio:true},{id:'still',name:'Still',type:'image'},{id:'unused',type:'audio',duration:3}],
    clips:[{id:'third',trackId:'v2',kind:'video',assetId:'source',start:8,sourceIn:4,duration:2},
      {id:'first',trackId:'v1',kind:'video',assetId:'source',start:1,sourceIn:0.4,duration:2},
      {id:'second',trackId:'v2',kind:'video',assetId:'source',start:1,sourceIn:2,duration:3}]};
}
test('three uses on two tracks, sorted by timeline/track and exact source/timeline frames',()=>{
  const p=project(),before=JSON.stringify(p),g=build(p,retime),r=g.rows.get('source');
  assert.deepEqual(r.map(x=>[x.clipId,x.trackId,x.start,x.end,x.sourceStart,x.sourceEnd]),[
    ['first','v1',25,75,10,60],['second','v2',25,100,50,125],['third','v2',200,250,100,150]]);
  assert.equal(g.rows.get('unused').length,0);
  assert.equal(timecode(r[0].start,g.fps),'00:01:00');assert.equal(timecode(149,25),'00:05:24');
  assert.equal(JSON.stringify(p),before);
});
test('remove, undo and reopen derive from current native snapshot; stale moved row rejected',()=>{
  const p=project(),saved=JSON.stringify(p),g=build(p,retime),row=g.rows.get('source')[0];
  p.clips=p.clips.filter(x=>x.id!=='first');const removed=build(p,retime);
  assert.equal(removed.rows.get('source').length,2);
  assert.equal(resolve(removed,p.id,'source',row),null);
  const restored=JSON.parse(saved),reopened=build(restored,retime);
  assert.deepEqual(resolve(reopened,p.id,'source',row),row);
  restored.clips.find(c=>c.id==='first').start=5;
  assert.equal(resolve(build(restored,retime),p.id,'source',row),null);
  assert.equal(resolve(g,'different-project','source',row),null);
  assert.equal(resolve(g,p.id,'still',row),null);
});
test('native fixed retime/reverse/freeze and declared curve, still and detached audio',()=>{
  const p=project(),c=p.clips[0];c.ratePercent=50;let row=build(p,retime).rows.get('source').find(r=>r.clipId===c.id);
  assert.deepEqual([row.sourceMode,row.sourceStart,row.sourceEnd],['rate',100,125]);
  delete c.ratePercent;c.reverseVideo=true;row=build(p,retime).rows.get('source').find(r=>r.clipId===c.id);
  assert.deepEqual([row.sourceMode,row.sourceStart,row.sourceEnd],['reverse',100,150]);
  delete c.reverseVideo;c.freezeAt=5.24;row=build(p,retime).rows.get('source').find(r=>r.clipId===c.id);
  assert.deepEqual([row.sourceMode,row.sourceStart,row.sourceEnd],['freeze',131,132]);
  delete c.freezeAt;c.speedCurve='linear-150-50';row=build(p,retime).rows.get('source').find(r=>r.clipId===c.id);
  assert.deepEqual([row.sourceMode,row.sourceStart,row.sourceEnd],['curve',100,150]);
  p.clips.push({id:'still-clip',trackId:'v1',assetId:'still',kind:'image',start:10,sourceIn:0,duration:1},
    {id:'audio-clip',trackId:'a1',assetId:'source',kind:'audio',audioFromVideo:true,start:10,sourceIn:3,duration:1});
  const g=build(p,retime);assert.equal(g.rows.get('still')[0].sourceMode,'still');
  assert.equal(g.rows.get('source').length,4);
});
test('invalid, stale and oversized references fail closed without media lookup',()=>{
  for(const patch of [p=>p.clips.push({...p.clips[0]}),p=>p.clips[0].trackId='missing',p=>p.clips[0].assetId='absent',
    p=>p.clips[0].duration=-1,p=>p.clips[0].start=0.015,p=>p.clips[0].sourceIn=39,p=>p.fps=29,
    p=>p.clips=Array(181).fill(p.clips[0]),p=>{p.clips[0].speedCurve='linear-custom-100';},p=>{p.clips[0].reverseVideo=true;p.clips[0].freezeAt=8;}]){
    const p=project();patch(p);assert.equal(build(p,retime),null);
  }
  const p=project();for(const a of p.assets)Object.defineProperty(a,'url',{get(){throw Error('media unavailable');}});
  assert.equal(build(p,retime).rows.get('source').length,3);
});
test('static wiring: allowlisted source, existing navigation, no stored or network read',()=>{
  const read=n=>fs.readFileSync(path.join(__dirname,'..',n),'utf8');
  const html=read('static/index.html'),server=read('server.py'),editor=read('static/editor.js'),source=read('static/asset-usage.js');
  assert.ok(html.indexOf('/clip-retime.js')<html.indexOf('/asset-usage.js')&&html.indexOf('/asset-usage.js')<html.indexOf('/editor.js'));
  assert.match(server,/UI_ASSETS = \{[^\n]*'asset-usage\.js'/);assert.match(server,/route\[1:\] in UI_ASSETS/);
  assert.ok(editor.includes('stop();select(row.clipId);setTime(row.start/fps)'));
  assert.ok(editor.includes('assetUsage.refresh(usage)'));assert.ok(editor.includes('assetUsage.button(a,usage)'));
  assert.doesNotMatch(source,/innerHTML|\bfetch\s*\(|\blocalStorage\b|\bsessionStorage\b/);
  assert.match(source,/resolve\(latest,owner,assetId,row\)/);
});
test('uses outside the timeline are found; a nested sequence clip does not hide the list',()=>{
  const p=project(),before=build(p,retime).rows.get('source').length;
  p.clips.push({id:'nested',trackId:'v1',kind:'video',sequenceId:'s1',start:30,sourceIn:0,duration:1});
  p.sequences=[{id:'s1',name:'still',clips:[{assetId:'source'}]}];p.binLabels={still:'red'};p.binEffects={still:[]};
  assert.equal(build(p,retime).rows.get('source').length,before);
  const found=references(p);assert.deepEqual([...found.get('source')].sort(),['clips','sequences']);assert.deepEqual([...found.get('still')],[]);
  p.mattes=[{assetId:'still'}];assert.deepEqual([...references(p).get('still')],['mattes']);
});
