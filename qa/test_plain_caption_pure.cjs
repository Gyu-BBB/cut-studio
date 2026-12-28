'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {parse,parsePlainTimed,encode}=require('../static/caption-srt.js');
const vtt='WEBVTT\n\ncue1\n00:00.000 --> 00:00.500\n한글\nEnglish & text\n\n00:00:00.833 --> 00:00:01.250\nDernière';
const sbv='0:00:00.000,0:00:00.500\n한글\nEnglish & text\n\n0:00:00.833,0:00:01.250\nDernière';
for(const fps of [24,25,30,50,60]){
 const start=Math.round(.833*fps),end=Math.round(1.25*fps),finish=Math.round(.5*fps);
 const expected=[{start:0,duration:finish/fps,text:'한글\nEnglish & text'},{start:start/fps,duration:(end-start)/fps,text:'Dernière'}];
 for(const [format,source] of [['vtt',vtt],['sbv',sbv]]){
  const rows=parsePlainTimed('\uFEFF'+source.replace(/\n/g,'\r\n')+'\r\n',format,fps);
  assert.deepEqual(rows,expected);
  const p={tracks:[{id:'c',role:'caption'}],clips:rows.map(row=>({...row,trackId:'c',kind:'text'}))};
  assert.deepEqual(parse(encode(p),fps,{strict:true}),rows);
 }
 for(const bad of [
   vtt.replace('WEBVTT','WEBVTT exported'),
   vtt.replace('cue1','STYLE'),
   vtt.replace('cue1','NOTE'),
   vtt.replace('cue1','REGION'),
   vtt.replace('00:00.500','00:00.500 align:start'),
   vtt.replace('한글','<b>한글</b>'),
   vtt.replace('한글','&amp;'),
   vtt.replace('Dernière','\uFEFFDernière'),
   vtt.replace('00:00.500','00:00.001'),
   vtt.replace('00:00:00.833','00:00:00.400'),
   vtt.replace('00:00:01.250','00:30:00.001'),
   vtt.replace('00:00.500','00:00.000'),
   vtt.replace('00:00.000','00:00.999'),
   vtt.replace('Dernière','x'.repeat(241)),
   vtt.replace('Dernière',Array(17).fill('a').join('\n'))
 ])assert.throws(()=>parsePlainTimed(bad,'vtt',fps),Error,bad.slice(0,28));
 assert.throws(()=>parsePlainTimed(sbv.replace('0:00:00.833','0:00:00.499'),'sbv',fps));
 assert.throws(()=>parsePlainTimed(sbv.replace('0:00:00.500','0:00:00.500 extra'),'sbv',fps));
 assert.throws(()=>parsePlainTimed(vtt,'ass',fps));
 assert.throws(()=>parsePlainTimed(vtt+Array(180).fill('\n\n00:02.000 --> 00:03.000\nx').join(''),'vtt',fps));
}
assert.throws(()=>parsePlainTimed(vtt,'vtt',23.976));
assert.throws(()=>parsePlainTimed('x'.repeat(1048577),'vtt',24));
const ui=fs.readFileSync(path.resolve(__dirname,'../static/captions.js'),'utf8');
for(const x of ["plain-caption-import","plain-caption-file","Import plain-text VTT / SBV","VTT / SBV (텍스트 자막) 가져오기","new TextDecoder('utf-8',{fatal:true})","bytes.byteLength!==f.size","generation!==plainGeneration||project()!==old","parsePlainTimed(raw,format,fps)","insert(id,rows,tr('title'))","pick.accept='.srt,application/x-subrip'"])assert.ok(ui.includes(x),x);
console.log('CUT_PLAIN_CAPTION_PURE_PASS');
