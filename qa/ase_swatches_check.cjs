'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs');
const {parse,encode}=require('../static/ase-swatches.js');
function field(n,size){const b=Buffer.alloc(size);b.writeUIntBE(n,0,size);return b;}
const name=s=>Buffer.concat([field(s.length+1,2),Buffer.from(s+'\0','utf16le').swap16()]);
const block=(key,bytes)=>Buffer.concat([field(key,2),field(bytes.length,4),bytes]);
const group=s=>block(0xc001,name(s));
const end=()=>block(0xc002,Buffer.alloc(0));
function color(label,model,components,kind=2){
 const data=Buffer.alloc(components.length*4);components.forEach((x,i)=>data.writeFloatBE(x,i*4));
 return block(1,Buffer.concat([name(label),Buffer.from(model),data,field(kind,2)]));
}
function file(...blocks){return Buffer.concat([Buffer.from('ASEF'),field(1,2),field(0,2),field(blocks.length,4),...blocks]);}
function fixture(){
 return file(color('Paper Gray','Gray',[.5]),group('브랜드'),group('그래픽 🎨'),
     color('보라','RGB ',[.2,.2,.6]),color('Lab shadow','LAB ',[.7,0,0]),
     color('CMYK cyan','CMYK',[1,0,0,0]),color('Spot black','RGB ',[0,0,0],1),
     end(),color('Global red','RGB ',[1,0,0],0),end());
}
function run(){
 const x=fixture(),d=parse(x);
 assert.deepEqual(d.items,[{name:'Paper Gray',hex:'#808080',group:0},{name:'보라',hex:'#333399',group:3},{name:'Global red',hex:'#ff0000',group:2}]);
 assert.deepEqual(d.groups,[{id:2,name:'브랜드',parent:0},{id:3,name:'그래픽 🎨',parent:2}]);
 assert.deepEqual(d.warnings.map(w=>[w.code,w.name,w.model]),
    [['unsupported','Lab shadow','LAB'],['unsupported','CMYK cyan','CMYK'],['spot','Spot black','RGB'],['global','Global red','RGB']]);
 assert.throws(()=>parse(x.subarray(0,-1)),/truncated/);
 assert.throws(()=>parse(Buffer.from('xxxx')),/signature/);
 assert.throws(()=>parse(file(group('missing end'))),/groups/);
 assert.throws(()=>parse(file(color('Invalid','RGB ',[1,-.2,0]))),/channel/);
 assert.throws(()=>parse(file(color('NaN','RGB ',[NaN,0,0]))),/channel/);
 assert.throws(()=>parse(Buffer.concat([x,Buffer.from('0')])),/blockLength/);
 assert.throws(()=>parse(Buffer.alloc(2*1024*1024+1)),/limit/);
 const converted=Buffer.from(encode(d));
 const expected=file(color('Paper Gray','RGB ',[128/255,128/255,128/255]),group('브랜드'),group('그래픽 🎨'),
   color('보라','RGB ',[.2,.2,.6]),end(),color('Global red','RGB ',[1,0,0]),end());
 assert.deepEqual(converted,expected);
 const back=parse(converted);
 assert.deepEqual(back.items,d.items);assert.deepEqual(back.groups,d.groups);
 assert.deepEqual(back.warnings,[]);
 assert.throws(()=>encode({groups:d.groups,items:[d.items[1],d.items[0],d.items[1]]}),/groups/);
 console.log('PASS ASE RGB, Gray, nested Unicode groups, ignored Lab/CMYK/spot and explicit global notices, strict corruption/limits');
}
if(process.argv[2]==='--fixture')fs.writeFileSync(process.argv[3],fixture());else run();
