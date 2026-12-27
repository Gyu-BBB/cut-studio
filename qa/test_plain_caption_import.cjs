'use strict';
const assert=require('node:assert/strict');
const {parsePlain,parse,encode}=require('../static/caption-srt.js');
const vtt='\uFEFFWEBVTT\r\n\r\nsecond\r\n00:00:01.125 --> 00:00:02.000\r\nEnglish 100%\r\n\r\n00:00.000 --> 00:00.500\r\n한글 자막\r\n둘째 줄\r\n';
const sbv='0:00:01.125,0:00:02.000\nEnglish 100%\n\n0:00:00.000,0:00:00.500\n한글 자막\n둘째 줄\n';
for(const fps of [24,25,30,50,60]){
  const expected=[{start:0,duration:Math.round(.5*fps)/fps,text:'한글 자막\n둘째 줄'},
    {start:Math.round(1.125*fps)/fps,duration:(2*fps-Math.round(1.125*fps))/fps,text:'English 100%'}];
  assert.deepEqual(parsePlain(vtt,fps,'vtt'),expected);
  assert.deepEqual(parsePlain(sbv,fps,'sbv'),expected);
  const reference={tracks:[{role:'caption',id:'captions'}],clips:expected.map(c=>({...c,kind:'text',trackId:'captions'}))};
  assert.deepEqual(parse(encode(reference),fps,{strict:true}),expected);
}
const cue='00:00.000 --> 00:01.000\nCaption';
for(const suffix of [
 'NOTE rejected\nignore\n\n'+cue,'STYLE\n::cue {}\n\n'+cue,'REGION\nid:region\n\n'+cue,
 '00:00.000 --> 00:01.000 align:start\nCaption',
 '00:00.000 --> 00:01.000\n<b>Caption</b>',
 '00:00.000 --> 00:01.000\nA &amp; B',
 '00:00.000 --> 00:01.000\nA\u0000B',
 cue+'\n\n00:00.999 --> 00:02.000\nOverlap',
 '00:00.000 --> 00:00.001\nSub-frame',
 '00:01.000 --> 00:00.000\nReverse',
 '00:00.000 --> 30:01.000\nToo long',
 '00:00.000 --> 00:01.000\n'+'x'.repeat(241),
 '00:00.000 --> 00:01.000\n'+Array(17).fill('x').join('\n'),
 Array(181).fill(cue).join('\n\n')]){
  assert.throws(()=>parsePlain('WEBVTT\n\n'+suffix,30,'vtt'));
}
assert.throws(()=>parsePlain(cue,30,'vtt'));
assert.throws(()=>parsePlain(sbv,23,'sbv'));
assert.throws(()=>parsePlain(sbv,30,'ass'));
assert.throws(()=>parsePlain('0:00:00.000,0:00:01.000\nA\n\n0:00:00.900,0:00:02.000\nB',30,'sbv'));
assert.throws(()=>parsePlain('0:00:00.000,0:00:01.000\n<i>A</i>',30,'sbv'));
assert.deepEqual(parsePlain('WEBVTT\n\n00:00.000 --> 00:00.500\n  A  &  B  ',30,'vtt'),
 [{start:0,duration:.5,text:'  A  &  B  '}]);
