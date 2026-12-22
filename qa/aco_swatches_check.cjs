const {parseAco}=require('../static/ase-swatches.js');
const assert=require('node:assert/strict');
const word=(n,size=2)=>{const b=Buffer.alloc(size);b.writeUIntBE(n,0,size);return b;};
const name=n=>Buffer.concat([word(n.length+1,4),Buffer.from(n+'\0','utf16le').swap16()]);
const row=(...xs)=>Buffer.concat(xs.map(x=>word(x)));
function section(v,swatches){
 return Buffer.concat([word(v),word(swatches.length),...swatches.flatMap(([data,n])=>v===1?[data]:[data,name(n)])]);
}
const colors=[[row(0,0,32768,65535,0),'컬러 🌈'],[row(2,0,65535,0,65535),'CMYK']];
const aco=Buffer.concat([section(1,colors),section(2,colors)]);
if(require.main===module){
 const hsb=parseAco(section(2,[[row(1,0,65535,65535,0),'red'],[row(1,21845,65535,65535,0),'green'],
   [row(1,43691,65535,65535,0),'blue'],[row(1,65535,65535,65535,0),'wrap'],[row(1,12345,0,32768,0),'neutral']]));
 assert.deepEqual(hsb.items.map(x=>x.hex),['#ff0000','#00ff00','#0000ff','#ff0000','#808080']);
 assert.equal(hsb.warnings.filter(x=>x.code==='hsbFixed').length,5);
 assert.throws(()=>parseAco(section(2,[[row(1,0,0,0,1),'HSB']])),/channel/);
 const expected={groups:[],items:[{name:'컬러 🌈',hex:'#0080ff',group:0}],
  warnings:[{code:'unsupported',name:'CMYK',model:'CMYK'}],more:0};
 assert.deepEqual(parseAco(aco),expected);
 assert.deepEqual(parseAco(section(2,colors)),expected);
 assert.equal(parseAco(section(1,colors)).items[0].hex,'#0080ff');
 assert.throws(()=>parseAco(Buffer.concat([section(1,colors),section(2,[colors[1],colors[0]])])),/acoSections/);
 assert.throws(()=>parseAco(Buffer.concat([aco,Buffer.from([0])])),/acoSections/);
 assert.throws(()=>parseAco(section(2,[[row(0,1,1,1,1),'RGB']])),/channel/);
 assert.throws(()=>parseAco(aco.subarray(0,-1)),/truncated/);
 console.log('ACO v1/v2/paired sections, exact rounded RGB, Unicode names, non-RGB omissions and inconsistent sections refused');
}
module.exports={aco,section,row};
