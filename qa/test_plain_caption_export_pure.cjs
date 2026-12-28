'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {parsePlainTimed,encodePlainTimed,encode}=require('../static/caption-srt.js');
for(const fps of [24,25,30,50,60]){
 const clip=(id,start,length,text)=>({id,trackId:'c',kind:'text',start:start/fps,duration:length/fps,text,
   y:.83,fontSize:37,color:'#ffffff',x:.5,opacity:1,sourceIn:0,scale:1,rotation:0,brightness:0,volume:1,endX:null,endY:null,
   fontFamily:'Apple SD Gothic Neo',textAlign:'center',lineSpacing:8,cropLeft:0,cropRight:0,cropTop:0,cropBottom:0,
   maskShape:'none',maskX:.5,maskY:.5,maskWidth:.7,maskHeight:.7,contrast:1,saturation:1,fadeIn:0,fadeOut:0,audioFadeIn:0,audioFadeOut:0});
 const p={fps,height:720,tracks:[{id:'c',role:'caption',type:'visual',muted:false},{id:'other',type:'visual',muted:false}],
   clips:[clip('tail',fps*1799, fps,'Fin'),clip('b',fps, fps,'두 줄\nEnglish'),clip('a',0,fps,'한글 texte'),
   {id:'ordinary',kind:'text',trackId:'other',text:'not exported'}]};
 const expected=[{start:0,duration:1,text:'한글 texte'},{start:1,duration:1,text:'두 줄\nEnglish'},{start:1799,duration:1,text:'Fin'}];
 const before=JSON.stringify(p),srt=encode(p);
 assert.equal(encodePlainTimed(p,'vtt'),'WEBVTT\n\n00:00:00.000 --> 00:00:01.000\n한글 texte\n\n00:00:01.000 --> 00:00:02.000\n두 줄\nEnglish\n\n00:29:59.000 --> 00:30:00.000\nFin\n');
 assert.equal(encodePlainTimed(p,'sbv'),'0:00:00.000,0:00:01.000\n한글 texte\n\n0:00:01.000,0:00:02.000\n두 줄\nEnglish\n\n0:29:59.000,0:30:00.000\nFin\n');
 for(const f of ['vtt','sbv']){
  assert.deepEqual(parsePlainTimed(encodePlainTimed(p,f),f,fps),expected);
  const one={...p,clips:[clip('one',1,1,'A'),clip('two',2,1,'B')]};
  assert.deepEqual(parsePlainTimed(encodePlainTimed(one,f),f,fps),[{start:1/fps,duration:1/fps,text:'A'},{start:2/fps,duration:1/fps,text:'B'}]);
  const refusal=patch=>assert.throws(()=>encodePlainTimed({...p,clips:[{...p.clips[2],...patch}]},f));
  for(const bad of [{start:-1/fps},{start:.5/fps},{duration:0},{duration:1801},{text:'<b>text</b>'},{text:'&amp;'},{text:'x --> y'},
    {text:' x'},{text:'x\n\ny'},{text:'x\r\ny'},{text:'x\u0001y'},{text:'x\ud800y'},{text:'x'.repeat(241)},
    {text:Array(17).fill('x').join('\n')},{color:'#ff0000'},{fontSize:40},{y:.8},{fontFamily:'Arial'},
    {lineSpacing:9},{textAlign:'left'},{opacity:.8},{transformKeys:[{t:0,x:.5}]},{unexpectedEffect:true}])refusal(bad);
  if(f==='vtt')refusal({text:'한글 & texte'});
  else{
   const amp={...p,clips:[clip('amp',0,fps,'한글 & texte')]};
   assert.equal(encodePlainTimed(amp,'sbv'),'0:00:00.000,0:00:01.000\n한글 & texte\n');
   assert.deepEqual(parsePlainTimed(encodePlainTimed(amp,'sbv'),'sbv',fps),[{start:0,duration:1,text:'한글 & texte'}]);
  }
  assert.throws(()=>encodePlainTimed({...p,clips:[clip('a',0,2,'x'),clip('b',1,2,'y')]},f));
  assert.throws(()=>encodePlainTimed({...p,tracks:[{...p.tracks[0],muted:true}],clips:[p.clips[2]]},f));
  assert.throws(()=>encodePlainTimed({...p,tracks:[p.tracks[0],p.tracks[0]]},f));
  assert.equal(encodePlainTimed({...p,clips:[p.clips[3]]},f),'');
 }
 assert.equal(JSON.stringify(p),before);assert.equal(encode(p),srt);
 assert.throws(()=>encodePlainTimed(p,'ass'));
 assert.throws(()=>encodePlainTimed({...p,fps:23.976},'vtt'));
}
const ui=fs.readFileSync(path.resolve(__dirname,'../static/captions.js'),'utf8');
for(const token of ['plain-caption-vtt-export','plain-caption-sbv-export','Export plain-text VTT','Export plain-text SBV',
 'VTT (텍스트 자막) 내보내기','SBV (텍스트 자막) 내보내기','encodePlainTimed(p,format)',"type:mime+';charset=utf-8'",
 "notify(tr('plainExportInvalid'),true);return","const p=project(), output=window.CutStudioSrt.encode(p)"])assert.ok(ui.includes(token),token);
console.log('CUT_PLAIN_CAPTION_EXPORT_PURE_PASS');
