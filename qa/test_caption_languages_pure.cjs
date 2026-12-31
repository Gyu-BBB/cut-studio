'use strict';
// Caption languages: tags, two languages at once, shared styles and the export choice.
const assert=require('node:assert/strict');
const L=require('../static/caption-languages.js');
let serial=0;
const uid=()=>'id-'+(++serial);
const cue=(trackId,start,text,patch={})=>({id:uid(),trackId,kind:'text',start,duration:2,text,x:.5,y:.83,endX:null,endY:null,scale:1,rotation:0,opacity:1,
  fontFamily:'Arial',fontSize:56,color:'#ffffff',lineSpacing:8,textAlign:'center',...patch});
function project(){
  const p={version:1,width:1920,height:1080,fps:30,assets:[],clips:[{id:'video',trackId:'v',kind:'video',start:0,duration:9}],
    tracks:[{id:'v',type:'visual',name:'영상',muted:false}]};
  const ko=L.addTrack(p,{name:'한국어',language:'ko',clips:[cue('',1,'안녕하세요'),cue('',4,'두 줄\n자막')]},uid);
  return {p,ko};
}
const languages=p=>L.tracksOf(p).map(track=>L.info(track).language),shown=p=>L.tracksOf(p).map(track=>!track.muted);

for(const [value,want] of [['KO_kr','ko-KR'],['zh-hant-tw','zh-Hant-TW'],['es-419','es-419'],['sl-rozaj','sl-rozaj'],['en-x-My-Team','en-x-my-team'],['k',null],['korean!',null],['en-',null],[null,null]])
  assert.equal(L.tag(value),want,String(value));
for(const [value,want] of [['한국어','ko'],['Korean','ko'],['kor','ko'],['pt-br','pt-BR'],['nonsense words',null]])assert.equal(L.parseLanguage(value),want);
for(const [name,text,want] of [['movie.ko.srt','','ko'],['movie_en.vtt','','en'],['movie [pt-BR].ass','','pt-BR'],['final.srt','안녕하세요','ko'],['final.srt','これは','ja'],['final.srt','hello','und']])
  assert.equal(L.guessLanguage(name,text),want,name);
assert.deepEqual([L.languageName('ko'),L.languageName('ko',true),L.languageName('und',true)],['한국어','Korean','Language not set']);

// Duplicate as the start of a translation: same timing, own cues, both readable at the same time.
const {p,ko}=project(),en=L.duplicate(p,ko.id,{language:'en',name:'English',together:true},uid);
const times=id=>L.cuesOf(p,id).map(c=>[c.start,c.duration,c.text]);
assert.deepEqual(times(en.id),times(ko.id));assert.deepEqual(languages(p),['ko','en']);assert.deepEqual(shown(p),[true,true]);
assert.equal(new Set(p.clips.map(clip=>clip.id)).size,5);
const span=clip=>{const look=L.lookOf(clip,p),half=L.blockHeight(L.lineCount(clip.text),look)/2;return [look.y*p.height-half,look.y*p.height+half];};
assert(Math.max(...L.cuesOf(p,en.id).map(clip=>span(clip)[1]))<=Math.min(...L.cuesOf(p,ko.id).map(clip=>span(clip)[0])),'the copy sits above the original');
L.setText(L.cuesOf(p,en.id)[0],'Hello',p);assert.equal(L.cuesOf(p,ko.id)[0].text,'안녕하세요');

// Switch, order and delete.
assert.equal(L.nextLanguage(p),en.id);L.showOnly(p,en.id);assert.deepEqual(shown(p),[false,true]);assert.equal(L.nextLanguage(p),ko.id);
L.moveLayer(p,ko.id,1);assert.deepEqual(languages(p),['en','ko']);assert.equal(p.tracks[0].id,'v');assert.equal(L.layerNeighbour(p,ko.id,1),null);
L.moveLayer(p,ko.id,-1);

// One style for both languages; a cue with its own colour keeps it; a renamed or removed style leaves no loose name.
p.captionStyles=[{name:'공통',fontFamily:'Georgia',fontSize:70,color:'#ffff00',opacity:1,rotation:0,lineSpacing:0,x:.5,y:.8,textAlign:'center'}];
for(const id of [ko.id,en.id])L.assignStyle(p,id,'공통');
assert(L.users(p,'공통').length===4&&L.users(p,'공통').every(clip=>clip.fontSize===70&&clip.color==='#ffff00'));
L.cuesOf(p,ko.id)[1].color='#ff0000';
L.editStyle(p,'공통',{name:'본문',color:'#00ff00',fontSize:64});
assert.deepEqual(L.users(p,'본문').map(clip=>[clip.color,clip.fontSize]),[['#00ff00',64],['#ff0000',64],['#00ff00',64],['#00ff00',64]]);
assert.deepEqual(L.tracksOf(p).map(track=>L.info(track).style),['본문','본문']);
L.removeStyle(p,'본문');assert.equal(p.captionStyles,undefined);assert.deepEqual(L.tracksOf(p).map(track=>L.info(track).style),['','']);
assert.equal(L.cuesOf(p,ko.id)[0].fontSize,64,'the look stays');
// A style from an ASS file keeps its bottom margin when the number of lines changes.
p.captionStyles=[{...L.styleFromCue(p,L.cuesOf(p,ko.id)[0],'ASS'),lineSpacing:0,ass:{Alignment:'2',MarginL:'0',MarginR:'0',MarginV:'50'}}];
L.assignStyle(p,ko.id,'ASS',true);
const first=L.cuesOf(p,ko.id)[0],bottom=()=>Math.round(span(first)[1]);
assert.equal(bottom(),1030);L.setText(first,'한 줄\n두 줄\n세 줄',p);assert.equal(bottom(),1030);

// The export draws exactly the chosen languages and never changes the project that is being edited.
const choose=(id,output,format)=>L.change(p.tracks.find(track=>track.id===id),{output,format});
for(const [output,burn,file] of [['view',true,false],['burn',true,false],['file',false,true],['both',true,true],['off',false,false]]){
  choose(ko.id,output,'vtt');
  const plan=L.exportPlan(p).find(row=>row.id===ko.id);p.tracks.find(track=>track.id===ko.id).muted=false;
  if(output!=='view')assert.deepEqual([plan.burn,plan.file],[burn,file],output);
  const before=JSON.stringify(p),sent=L.exportProject(p);
  assert.equal(sent.tracks.find(track=>track.id===ko.id).muted,!burn,output);assert.equal(JSON.stringify(p),before);
}
assert.deepEqual(L.info({caption:L.stored({language:'en',output:'view',format:'srt'})}),{language:'en',style:'',output:'view',format:'srt'});
assert.deepEqual(L.stored({language:'en',output:'view',format:'srt',style:''}),{language:'en'});

L.removeTrack(p,en.id);assert.deepEqual(languages(p),['ko']);assert.equal(p.clips.some(clip=>clip.trackId===en.id),false);
assert.equal(L.room(p,1,10),null);assert(L.room(p,16,0)&&L.room(p,0,180)&&L.room({...p,version:2},1,1));
console.log('PASS caption languages: tags, two languages, shared styles, order and export choice');
