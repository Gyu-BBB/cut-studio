'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const {parsePlain}=require('../static/caption-srt.js');
const js=fs.readFileSync(require.resolve('../static/captions.js'),'utf8');
const sandbox={window:{},TextDecoder};
vm.runInNewContext(js,sandbox);
const {importPlainFile}=sandbox.window.CutStudioCaptions;
const source='WEBVTT\n\n00:00.000 --> 00:00.500\nCaption';
const bytes=new TextEncoder().encode(source);
function setup(){
  const p={id:'fixture',fps:30,tracks:[{id:'visual'}],clips:[{id:'protected',start:0}]};
  let drag=false,saving=false,revision=0,generation=0,current=p,undo=0,inserts=0,reads=0,full=false,release;
  const context=()=>drag||saving?null:{project:current,id:current.id,fps:current.fps,revision,generation,draft:JSON.stringify(current)};
  const file={name:'fixture.vtt',size:bytes.length,arrayBuffer:()=>{reads++;return new Promise(resolve=>release=()=>resolve(bytes.buffer));}};
  const insert=(id,rows,title)=>{
    inserts++;if(full)return false;
    assert.equal(id,'fixture');assert.equal(title,'Captions');assert.equal(rows[0].text,'Caption');
    undo++;p.tracks.push({id:'caption'});return true;
  };
  return {p,stats:()=>({inserts,undo,reads}),drag:v=>drag=v,save:v=>saving=v,
    revise:()=>revision++,generation:()=>generation++,replace:()=>current=JSON.parse(JSON.stringify(p)),full:()=>full=true,
    release:()=>release(),run:()=>importPlainFile(file,context,insert,parsePlain,'Captions')};
}
(async()=>{
  let c=setup(),before=JSON.stringify(c.p);
  c.drag(true);assert.equal(await c.run(),'plainBusy');assert.deepEqual(c.stats(),{inserts:0,undo:0,reads:0});
  c=setup();before=JSON.stringify(c.p);const active=c.run();c.drag(true);c.release();
  assert.equal(await active,'plainBusy');assert.equal(JSON.stringify(c.p),before);assert.deepEqual(c.stats(),{inserts:0,undo:0,reads:1});
  c=setup();const mutate=c.run();c.p.clips[0].start=1;const changed=JSON.stringify(c.p);c.release();
  assert.equal(await mutate,'changed');assert.equal(JSON.stringify(c.p),changed);assert.deepEqual(c.stats(),{inserts:0,undo:0,reads:1});
  for(const action of ['revise','generation','replace']){
    c=setup();before=JSON.stringify(c.p);const p=c.run();c[action]();c.release();
    assert.equal(await p,'changed');assert.equal(JSON.stringify(c.p),before);assert.deepEqual(c.stats(),{inserts:0,undo:0,reads:1});
  }
  c=setup();before=JSON.stringify(c.p);const save=c.run();c.save(true);c.release();
  assert.equal(await save,'plainBusy');assert.equal(JSON.stringify(c.p),before);assert.deepEqual(c.stats(),{inserts:0,undo:0,reads:1});
  c=setup();c.full();before=JSON.stringify(c.p);const full=c.run();c.release();
  assert.equal(await full,'noRoom');assert.equal(JSON.stringify(c.p),before);assert.deepEqual(c.stats(),{inserts:1,undo:0,reads:1});
  c=setup();const success=c.run();c.release();assert.equal(await success,'plainImported');
  assert.equal(c.p.tracks.length,2);assert.deepEqual(c.stats(),{inserts:1,undo:1,reads:1});
})().catch(e=>{console.error(e);process.exitCode=1;});
