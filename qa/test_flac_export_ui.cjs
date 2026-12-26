'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const queue=require('../static/render-queue.js');
test('FLAC download only exact same-origin basename; old path remains',()=>{
  assert.deepEqual(queue.output({filename:'합성.flac',url:'/exports/'+encodeURIComponent('합성.flac')}),{filename:'합성.flac',url:'/exports/'+encodeURIComponent('합성.flac')});
  assert.equal(queue.output({filename:'a.flac',url:'https://example.test/a.flac'}),null);
  assert.equal(queue.output({filename:'a.flac',url:'/exports/%2Fa.flac'}),null);
  assert.deepEqual(queue.output({filename:'a.wav',url:'/exports/a.wav'}),{filename:'a.wav',url:'/exports/a.wav'});
});
test('whole/range controls use ordinary render queue with no video format settings',()=>{
  const read=name=>fs.readFileSync(path.join(__dirname,'..',name),'utf8');
  const html=read('static/index.html'),e=read('static/editor.js');
  assert.match(html,/id="range-export-flac"/);assert.match(html,/id="export-flac"/);
  assert.match(e,/exportProject\(true,'flacPcm24'\)/);assert.match(e,/exportProject\(false,'flacPcm24'\)/);
  assert.match(e,/'wavPcm24','flacPcm24','wavTrackStems'\].includes\(selectedFormat\)/);
  assert.match(e,/range-export-wav','range-export-flac','range-measure-loudness/);
});
