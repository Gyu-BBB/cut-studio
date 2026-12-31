'use strict';
// Caption editor: time entry, splitting text with the cue, merging, shifting, find and replace, and warnings.
const assert=require('node:assert/strict');
const L=require('../static/caption-languages.js'),E=require('../static/caption-editor.js');
const fps=30,cue=(id,start,duration,text,patch={})=>({id,trackId:'k',kind:'text',start,duration,text,x:.5,y:.83,endX:null,endY:null,scale:1,rotation:0,opacity:1,
  fontFamily:'Arial',fontSize:56,color:'#ffffff',lineSpacing:8,textAlign:'center',fadeIn:0,fadeOut:0,...patch});
const project=(...clips)=>({version:1,width:1920,height:1080,fps,assets:[],clips,tracks:[{id:'k',type:'visual',role:'caption',name:'한국어',muted:false,caption:{language:'ko'}}]});

for(const [text,frame] of [['01:02:15',1875],['00:01:02:15',1875],['62.5',1875],['1:02.5',1875],['0:01:02,500',1875],['5',150],['1:05',1950],['75:00:00',135000],
  ['00:61:00',null],['00:00:30',null],['1:2:3:4:5',null],['-1',null],['',null],['가',null]])assert.equal(E.parseTime(text,fps),frame,text);

// A two-line cue cut at the playhead: the first line stays in front, the second goes behind, and the times meet.
const p=project(cue('a',1,3,'첫 줄\n둘째 줄',{fadeIn:.5,fadeOut:.5}));
function split(frame,firstLine){
  const q=structuredClone(p),clip=q.clips[0],length=90,leftFrames=frame-30,other={...clip,id:'b',start:frame/fps,duration:(length-leftFrames)/fps};
  E.splitCue(q,clip,other,{ratio:leftFrames/length,leftFrames,firstLine});
  clip.duration=leftFrames/fps;q.clips.push(other);return q;
}
for(const frame of [31,60,75,119]){
  const rows=E.cueRows(split(frame,false),'k');
  assert.deepEqual(rows.map(({begin,end,clip})=>[begin,end,clip.text]),[[30,frame,'첫 줄'],[frame,120,'둘째 줄']]);
  assert(rows[0].clip.fadeIn<=rows[0].clip.duration/2+1e-9);
}
const lines='하나\n둘\n셋\n넷';
assert.deepEqual(E.splitText(lines,.5),['하나\n둘','셋\n넷']);assert.deepEqual(E.splitText(lines,.99),['하나\n둘\n셋','넷']);assert.deepEqual(E.splitText(lines,.9,true),['하나','둘\n셋\n넷']);
assert.deepEqual(E.splitText('안녕 하세요 여러분',.4),['안녕','하세요 여러분']);assert.deepEqual(E.splitText('これは。あれは',.6),['これは。','あれは']);assert.deepEqual(E.splitText('안녕',.5),['안녕','안녕']);
const row=(begin,end,text)=>({begin,end,clip:{text}});
assert.equal(E.firstLineFrame(row(0,100,'가\n나나나'),50),50,'the playhead wins inside the cue');assert.equal(E.firstLineFrame(row(0,100,'가\n나나나'),300),25);assert.equal(E.firstLineFrame(row(10,12,'\n나'),0),11);

// Merging keeps both texts once and covers both times.
const joined=project(cue('a',1,1,'하나'),cue('b',3,2,'둘'));E.mergeCues(joined,'a','b');
assert.deepEqual(E.cueRows(joined,'k').map(({begin,end,clip})=>[begin,end,clip.text]),[[30,150,'하나\n둘']]);
assert.deepEqual([E.mergedText('같음','같음'),E.mergedText('','둘'),E.mergedText('하나',' ')],['같음','둘','하나']);

// New cues fill free time and look like their neighbour without its motion.
const list=E.cueRows(project(cue('a',1,1,'가'),cue('b',3,1,'나')),'k');
assert.deepEqual(E.freeSpan(list,0,fps,54000),{begin:0,end:30});assert.deepEqual(E.freeSpan(list,45,fps,54000),{begin:60,end:90});assert.deepEqual(E.freeSpan(list,300,fps,54000),{begin:300,end:360});assert.equal(E.freeSpan(list,54000,fps,54000),null);
const look=E.newLook(p,p.tracks[0],cue('a',0,1,'가',{color:'#ff0000',motionKeys:[{t:0,x:0,y:0}],endX:.9,fadeIn:.2}),'새 자막');
assert.deepEqual([look.color,look.text,look.motionKeys,look.endX,look.fadeIn,look.id],['#ff0000','새 자막',undefined,undefined,undefined,undefined]);
const styled={...project(),captionStyles:[{name:'본문',fontFamily:'Georgia',fontSize:70,color:'#ffff00',opacity:1,rotation:0,lineSpacing:0,x:.5,y:.2,textAlign:'left'}]};
styled.tracks[0].caption.style='본문';
assert.deepEqual([E.newLook(styled,styled.tracks[0],null,'가').fontSize,E.newLook(styled,styled.tracks[0],null,'가').y],[70,.2]);

// Shifting works in both directions, only for the chosen part, and never past either end.
const many=project(cue('a',1,1,'가'),cue('b',3,1,'나'),cue('c',5,1,'다')),plan=(from,to,frames)=>E.shiftPlan(many,['k'],{from,to,frames,limit:54000});
assert.deepEqual(plan(0,Infinity,15),{ids:['a','b','c'],problem:null});assert.deepEqual(plan(90,Infinity,-60),{ids:['b','c'],problem:null});assert.deepEqual(plan(0,91,-30).ids,['a','b']);
assert(plan(0,Infinity,-31).problem&&plan(0,Infinity,54000).problem&&plan(500,600,1).problem);

// Find and replace is literal, follows the time order and leaves out cues that would become too long.
const texts=E.cueRows(project(cue('b',3,1,'a.b A.B'),cue('a',1,1,'axb a.b'),cue('c',5,1,'a.b'+'나'.repeat(235))),'k');
assert.deepEqual(E.matches(texts,'a.b',false),[{id:'a',at:4,length:3},{id:'b',at:0,length:3},{id:'b',at:4,length:3},{id:'c',at:0,length:3}]);
assert.equal(E.matches(texts,'a.b',true).length,3);assert.equal(E.matches(texts,'',true).length,0);
const change=E.replacements(texts,'a.b','$&$1-긴 말',false);
assert.deepEqual([[...change.texts],change.count,change.skipped],[[['a','axb $&$1-긴 말'],['b','$&$1-긴 말 $&$1-긴 말']],3,['c']]);

// Warnings: overlap on one layer, reading speed by language, empty text and lines wider than the frame.
const check=project(cue('a',0,2,'읽기 좋은 문장'),cue('b',1,1,'겹침'),cue('c',1,1,'다른 층',{captionLayer:2}),cue('d',4,.5,'너무 빨리 지나가는 긴 문장'),cue('e',6,1,' '),cue('f',8,20,'가'.repeat(60)));
const found=E.warnings(E.cueRows(check,'k'),check,{language:'ko',limit:E.usualSpeed('ko')}),english=id=>found[id].map(pair=>pair[1].split(' ')[0]);
assert.deepEqual(['a','b','c','d','e','f'].map(english),[[],['Overlaps'],[],['Fast'],['The'],['A']]);
assert.deepEqual([E.letters('Hello, 세계\n끝','ko'),E.letters('Hello','en')],[6.5,5]);assert.deepEqual(['ko-KR','ja','fr'].map(E.usualSpeed),[12,4,17]);
console.log('PASS caption editor: time entry, split, merge, add, shift, find and replace, warnings');
