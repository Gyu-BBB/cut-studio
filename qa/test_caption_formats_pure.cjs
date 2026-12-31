'use strict';
// SRT, VTT, SBV and ASS: exact frames, round trips and a list of everything that cannot be kept.
const assert=require('node:assert/strict');
const L=require('../static/caption-languages.js'),C=require('../static/caption-formats.js');
const size={width:1920,height:1080,fonts:['Arial','Georgia']},read=(text,format,fps=30,extra={})=>C.parse(text,{...size,format,fps,...extra});
let serial=0;
const uid=()=>'id-'+(++serial),keys=result=>result.notes.map(note=>note.key).sort();
const empty=fps=>({version:1,name:'영상',width:1920,height:1080,fps,assets:[],clips:[],tracks:[{id:'v',type:'visual',name:'영상',muted:false}]});
function add(p,result,language){
  const adopted=C.adoptStyles(p,result).cues,style=C.mainStyle(adopted);
  return L.addTrack(p,{name:language,language,style,clips:C.toClips(adopted,{fps:p.fps,trackStyle:style,uid,make:clip=>({x:.5,y:.83,endX:null,endY:null,scale:1,...clip})})},uid);
}
const plain=result=>result.cues.map(({begin,end,text})=>[begin,end,text]);

// A frame survives every time format at every frame rate, up to the 30 minute limit.
for(const fps of [24,25,30,50,60])for(let frame=0;frame<=1800*fps;frame+=frame<4000?1:997){
  assert.equal(C.toFrame(C.toMs(frame,fps),fps),frame);assert.equal(C.toFrame(C.toCs(frame,fps)*10,fps),frame);
}

// Three cues with unicode and an overlap, moved by an offset, in every format.
const words=['안녕하세요 👋\n여러분','Où & <là> {a} \\N','第三の字幕'];
const spans=[['00:00:01.000','00:00:03.000'],['00:00:02.500','00:00:04.040'],['00:00:05.000','00:00:06.000']];
const sources={
  srt:spans.map(([a,b],i)=>`${i+1}\r\n${a.replace('.',',')} --> ${b.replace('.',',')}\r\n${words[i].replace('\n','\r\n')}\r\n`).join('\r\n'),
  vtt:'WEBVTT\n\n'+spans.map(([a,b],i)=>`${a} --> ${b}\n${words[i].replaceAll('&','&amp;').replaceAll('<','&lt;')}\n`).join('\n'),
  sbv:spans.map(([a,b],i)=>`${a.slice(1)},${b.slice(1)}\n${words[i]}\n`).join('\n'),
  ass:'[Script Info]\nPlayResX: 1920\nPlayResY: 1080\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, Alignment, MarginL, MarginR, MarginV\nStyle: Default,Arial,60,&H00FFFFFF,2,20,20,40\n\n[Events]\nFormat: Layer, Start, End, Style, Text\n'+
    spans.map(([a,b],i)=>`Dialogue: 0,${a.slice(1,-1)},${b.slice(1,-1)},Default,${['안녕하세요 👋\\N여러분','Où & <là> \\{a\\} \\\u2060N','第三の字幕'][i]}`).join('\n')
};
for(const [format,text] of Object.entries(sources))for(const fps of [24,25,30,50,60]){
  assert.equal(C.detect('x.'+format,''),format);assert.equal(C.detect('noname',text),format);
  const at=ms=>C.toFrame(ms+500,fps),result=read(text,format,fps,{offset:500});
  assert.deepEqual(plain(result),[[at(1000),at(3000),words[0]],[at(2500),at(4040),words[1]],[at(5000),at(6000),words[2]]],format+' '+fps);
  assert(result.cues[1].at.y<result.cues[0].at.y,'overlapping cues are stacked');assert.deepEqual(keys(result),['stacked']);
  // Written in every format and read back, frames and text stay the same.
  const p=empty(fps),track=add(p,result,'ko');
  for(const target of L.FORMATS)assert.deepEqual(plain(read(C.encode(p,track.id,target),target,fps)),plain(result),format+' to '+target);
  const range={in:at(2500),out:at(5500)};
  assert.deepEqual(plain(read(C.encode(p,track.id,'srt',range),'srt',fps)).map(row=>row[0]),[0,0,at(5000)-range.in],'a range starts at zero');
}

// ASS styles, layers, positions, fades and moves come back unchanged, and a second round trip writes the same file.
const ass=`[Script Info]
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: 대사,Arial,64,&H0000FFFF,&H000000FF,&H00101010,&H80000000,-1,0,0,0,100,100,0,0,1,3,2,2,30,30,50,1
Style: Sign,Georgia,48,&H80FF0000,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,15,1,0,0,8,30,30,70,129

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:03.00,대사,,0,0,0,,첫 대사
Dialogue: 0,0:00:03.50,0:00:05.00,대사,,0,0,0,,{\\fad(200,300)\\c&H00FF00&}둘째\\N두 줄
Dialogue: 5,0:00:01.00,0:00:04.00,Sign,,0,0,0,,{\\pos(400,300)}간판
Dialogue: 7,0:00:05.00,0:00:06.00,Sign,,0,0,0,,{\\move(100,200,900,200)}이동
`;
const first=read(ass,'ass'),p=empty(30),track=add(p,first,'ko'),cues=L.cuesOf(p,track.id);
assert.deepEqual(first.styles.map(style=>[style.name,style.fontFamily,style.fontSize,style.color,style.opacity,style.rotation,style.ass.Alignment,style.ass.Bold,style.ass.Outline]),
  [['대사','Arial',64,'#ffff00',1,0,'2','-1','3'],['Sign','Georgia',48,'#0000ff',.498,-15,'8','0','0']]);
assert.equal(track.caption.style,'대사');
assert.deepEqual(cues.map(cue=>[cue.text,cue.captionLayer??0,cue.captionStyle??'']),[['첫 대사',0,''],['둘째\n두 줄',0,''],['간판',5,'Sign'],['이동',7,'Sign']]);
assert.deepEqual([cues[1].color,cues[1].fadeIn,cues[1].fadeOut],['#00ff00',.2,.3]);
assert(cues[3].endX>cues[3].x&&cues[3].endY===cues[3].y);
const written=C.encode(p,track.id,'ass'),second=read(written,'ass');
const saved=result=>C.toClips(result.cues,{fps:30,uid:()=>'',make:clip=>clip});
assert.deepEqual(second.styles,first.styles);assert.deepEqual(saved(second),saved(first));assert.deepEqual(second.notes,first.notes);
const again=structuredClone(p),copy=add(again,second,'ko');
assert.equal(again.captionStyles.length,2,'the same styles are recognised');assert.equal(C.encode(again,copy.id,'ass'),written);
assert(written.includes('Dialogue: 0,0:00:01.00,0:00:03.00,대사,,0,0,0,,첫 대사'),'a cue under its style needs no coordinates');

// Everything that cannot be represented is named, in both languages, with its cue numbers.
const lost=read(ass.replace('첫 대사','{\\k20}첫{\\k30\\blur2\\t(\\fs90)} {\\i1}대사').replace('간판','{\\clip(0,0,10,10)}간판')+
  'Dialogue: 0,0:00:07.00,0:00:08.00,없음,Kim,0,0,0,Banner;5,{\\p1}m 0 0 l 9 9{\\p0}\nComment: 0,0:00:00.00,0:00:01.00,대사,,0,0,0,,메모\n','ass');
assert.deepEqual(lost.notes.filter(note=>note.key==='tag').map(note=>[note.detail,note.cues]),[['blur',[1]],['t',[1]],['clip',[3]]]);
for(const key of ['karaoke','italic','drawing','missingStyle','speaker','effect','comment','notDrawn'])assert(keys(lost).includes(key),key);
const vtt=read('WEBVTT - 제목\n\nSTYLE\n::cue{color:red}\n\nNOTE 메모\n\nintro\n00:01.000 --> 00:02.000 line:10% align:left size:50%\n<v Kim><c.yellow>Hi</c></v> <00:01.500>there\n\n00:03.000 --> 00:03.000\nno time\n','vtt');
assert.deepEqual(keys(vtt),['comment','cueId','header','karaoke','mixed','order','size','speaker','vttStyle']);
const srt=read('1\n00:00:01,000 --> 00:00:02,000\n{\\an8}<b>위</b> <font color="#ff0000" size="7">색</font>\n','srt');
assert.deepEqual(keys(srt),['bold','face','mixed']);assert(srt.cues[0].at.y<.2);
const limits=read('1\n00:29:59,000 --> 00:31:00,000\n끝\n\n2\n00:40:00,000 --> 00:41:00,000\n밖\n\n3\n00:00:01,000 --> 00:00:01,001\n짧음\n\n4\n00:00:05,000 --> 00:00:06,000\n'+'가'.repeat(300)+'\n','srt');
assert.deepEqual(keys(limits),['cut','long','outside','short','wide']);assert.equal(limits.cues.find(cue=>cue.number===4).text.length,240);
for(const note of [...lost.notes,...vtt.notes,...srt.notes,...limits.notes])assert(C.noteText(note).every(text=>typeof text==='string'&&text&&!text.includes('undefined')),note.key);
assert.deepEqual(C.losses(p,track.id,'srt').map(note=>note.key).sort(),['animated','fades','layers','look','position']);
assert.deepEqual(C.losses(p,track.id,'ass'),[]);

// File names per language and older encodings.
assert.deepEqual(C.fileNames('영상',[{language:'ko',format:'srt'},{language:'en',format:'vtt'},{language:'ko',format:'srt'},{language:'und',format:'ass'}]),['영상.ko.srt','영상.en.vtt','영상.ko.2.srt','영상.ass']);
assert.deepEqual(C.decode(new Uint8Array([0xbe,0xc8,0xb3,0xe7])),{text:'안녕',encoding:'euc-kr'});
assert.deepEqual(C.decode(new Uint8Array([0xff,0xfe,0x48,0xc5])),{text:'안',encoding:'utf-16le'});
console.log('PASS caption formats: exact frames, SRT/VTT/SBV/ASS round trips, ASS styles and layers, named losses');
