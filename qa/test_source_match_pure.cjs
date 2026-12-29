'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {matchSourceIn,resolveSourceIn}=require('../static/asset-usage.js'),retime=require('../static/clip-retime.js');
function fixture(fps){
  const clip=(id,trackId,kind,assetId,start,sourceIn,duration)=>({id,trackId,kind,assetId,start:start/fps,sourceIn:sourceIn/fps,duration:duration/fps});
  return {version:1,id:'match-test',fps,tracks:[{id:'v',type:'visual',name:'영상'},{id:'v2',type:'visual',name:'V2'},{id:'a',type:'audio',name:'A'}],
    assets:[{id:'video',name:'V',type:'video',duration:10,hasAudio:true},{id:'audio',name:'A',type:'audio',duration:10},{id:'still',name:'S',type:'image'}],
    clips:[clip('second','v2','video','video',30,10,10),clip('first','v','video','video',4,3,14),clip('audio-clip','a','audio','audio',20,5,10),clip('image','v','image','still',40,0,10)]};
}
for(const fps of [24,25,30,50,60]){
 const p=fixture(fps),before=JSON.stringify(p);
 const plan=matchSourceIn(p,retime,'video',12);
 assert.deepEqual(plan.rows.map(r=>[r.clipId,r.timelineFrame]),[['first',13],['second',32]]);
 assert.equal(resolveSourceIn(p,retime,plan,'second').timelineFrame,32);
 assert.equal(resolveSourceIn(p,retime,plan,'absent'),null);
 assert.deepEqual(matchSourceIn(p,retime,'video',17).rows.map(r=>[r.clipId,r.timelineFrame]),[['second',37]]);
 assert.deepEqual(matchSourceIn(p,retime,'video',20).rows,[]); // end excluded
 assert.equal(matchSourceIn(p,retime,'audio',10).rows[0].timelineFrame,25);
 assert.equal(matchSourceIn(p,retime,'audio',10*fps),null);
 assert.equal(matchSourceIn(p,retime,'video',-.1),null);
 assert.equal(matchSourceIn(p,retime,'video',12.5),null);
 assert.equal(matchSourceIn(p,retime,'still',0),null);
 assert.equal(matchSourceIn(p,retime,'missing',0),null);
 assert.equal(JSON.stringify(p),before);
 const changed=JSON.parse(before);changed.clips[0].start=31/fps;
 assert.equal(resolveSourceIn(changed,retime,plan,'second'),null);
 assert.equal(resolveSourceIn({...p,id:'other'},retime,plan,'first'),null);
 assert.equal(resolveSourceIn({...p,version:3},retime,plan,'first'),null);
 assert.equal(matchSourceIn({...p,clipGroups:[]},retime,'video',12),null);
}
const p=fixture(25);
for(const x of [{ratePercent:50},{freezeAt:12/25},{reverseVideo:true},{speedCurve:'linear-150-50'},{avPeerId:'peer'},{audioDetached:true},{transition:{}}]){
 const q=fixture(25);Object.assign(q.clips[0],x);
 assert.deepEqual(matchSourceIn(q,retime,'video',12).rows.map(r=>r.clipId),['first']);
}
p.clips.push({...p.clips[2],id:'detached',assetId:'video',audioFromVideo:true});
assert.deepEqual(matchSourceIn(p,retime,'video',12).rows.map(r=>r.clipId),['first','second']);
assert.equal(matchSourceIn({...p,assets:null},retime,'video',12),null);
assert.equal(matchSourceIn({...p,clips:[...p.clips,p.clips[0]]},retime,'video',12),null);
for(const a of p.assets)Object.defineProperty(a,'url',{get(){throw Error('not a media read');}});
assert.equal(matchSourceIn(p,retime,'video',12).rows.length,2);
const read=n=>fs.readFileSync(path.join(__dirname,'..',n),'utf8');
const editor=read('static/editor.js'),html=read('static/index.html');
assert.ok(html.includes('id="source-match-choice"')&&html.includes('id="source-match-go"'));
const section=editor.slice(editor.indexOf('let sourceMatchPlan'),editor.indexOf('const unitFrames'));
assert.match(section,/s\.revision===revision/);assert.match(section,/s===sourceMatchSession/);
assert.match(section,/plan\?\.sourceFrame===\$\('source-in-frame'\)\.valueAsNumber/);
assert.match(section,/resolveSourceIn\(project,window\.CutStudioRetime,plan,/);
assert.match(section,/stop\(\);select\(hit\.clipId\);setTime\(hit\.timelineFrame\/plan\.fps\)/);
assert.doesNotMatch(section,/\bmutate\(|\bfetch\(|\bjson\(|\bapi\(/);
console.log('CUT_SOURCE_MATCH_PURE_PASS');
