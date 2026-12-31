'use strict';
// Shared feature registry: shortcuts, filters, commands and the effect catalogue.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {createRegistry,parseKeys,keyId,eventKey}=require('../static/feature-host.js');
const read=n=>fs.readFileSync(path.join(__dirname,'..',n),'utf8');
const ev=(code,key,more={})=>({code,key,preventDefault(){this.defaultPrevented=true;},...more});

assert.equal(keyId(parseKeys('Alt+Shift+ArrowLeft')),'Shift+Alt+ArrowLeft');
assert.equal(parseKeys('Ctrl+K'),null);assert.equal(parseKeys(''),null);
assert.equal(eventKey(ev('KeyG','ㅎ',{metaKey:true})),'Mod+g','a Korean input source must reach the same shortcut');
assert.equal(eventKey(ev('KeyG','g',{ctrlKey:true})),'Mod+g');
assert.equal(eventKey(ev('KeyG','Process')),null);assert.equal(eventKey(ev('KeyG','g',{isComposing:true})),null);

const errors=[],r=createRegistry((where,error)=>errors.push([where,error.message]));
let ran=0,allowed=true;
r.command({id:'edit.test',ko:'시험',en:'Test',group:'edit',keys:'Mod+G',run:()=>{ran++;},enabled:()=>allowed});
assert.throws(()=>r.command({id:'edit.test',ko:'시험',en:'Test',run(){}}),/Invalid/);
assert.throws(()=>r.command({id:'edit.other',ko:'시험',en:'Test',keys:'Mod+g',run(){}}),/already used/);
const press=(more={},context={})=>{const e=ev('KeyG','g',{metaKey:true,...more});return [r.key(e,context),e.defaultPrevented===true];};
assert.deepEqual(press(),[true,true]);assert.equal(ran,1);
assert.deepEqual(press({repeat:true}),[true,true]);assert.equal(ran,1,'held keys do not repeat an edit');
for(const context of [{textEntry:true},{dialogOpen:true}])assert.deepEqual(press({},context),[false,false]);
allowed=false;assert.deepEqual(press(),[false,false]);assert.equal(r.run('edit.test'),false);assert.equal(ran,1);allowed=true;

r.addFilter('v',x=>x+1,20);r.addFilter('v',x=>x*2,10);r.addFilter('v',()=>undefined,30);r.addFilter('v',()=>{throw Error('broken');},40);
assert.equal(r.filter('v',3),7,'ordered filters; undefined and failures keep the value');
assert.deepEqual(errors.at(-1),['v','broken']);
const seen=[];r.on('e',d=>seen.push(d));r.on('e',()=>{throw Error('listener');},1);r.emit('e',5);assert.deepEqual(seen,[5]);

const order=[];
r.register('second',()=>order.push('second'),200);r.register('first',h=>order.push('first:'+h.name),50);
r.register('failing',()=>{throw Error('mount');},60);
assert.throws(()=>r.register('first',()=>{}),/Duplicate/);
r.start({name:'host'});assert.deepEqual(order,['first:host','second'],'one failing feature does not stop the others');
r.register('late',h=>order.push('late:'+h.name));assert.equal(order.at(-1),'late:host');
assert.throws(()=>r.start({}),/already started/);

const fx=require('../static/effect-registry.js');
fx.register({type:'testEffect',ko:'시험 효과',en:'Test effect',active:f=>f.amount>0,apply:x=>x,
  params:{amount:{ko:'양',en:'Amount',min:0,max:2,step:.1,value:1},tint:{ko:'색',en:'Tint',kind:'color',value:'#ffffff'},
    on:{ko:'켜기',en:'On',kind:'toggle',value:false},mode:{ko:'방식',en:'Mode',kind:'select',value:'a',choices:[['a','가','A'],['b','나','B']]}}});
assert.throws(()=>fx.register({type:'testEffect',ko:'가',en:'A',apply:x=>x}),/Invalid/);
assert.deepEqual(fx.create('testEffect'),{type:'testEffect',enabled:true,amount:1,tint:'#ffffff',on:false,mode:'a'});
assert.deepEqual(fx.normalize({type:'testEffect',amount:1.2600001,tint:'red',on:'yes',mode:'zzz'}),{type:'testEffect',enabled:true,amount:1.3,tint:'#ffffff',on:false,mode:'a'});
assert.equal(fx.effective({type:'testEffect',amount:0}),false);assert.equal(fx.effective({type:'testEffect',enabled:false}),false);

// Every served module is in the allowlist, and every page script is served.
const listed=new Set([...read('server.py').match(/^UI_ASSETS = \{.*\}$/m)[0].matchAll(/'([^']+)'/g)].map(m=>m[1]));
const scripts=[...read('static/index.html').matchAll(/<script defer src="\/([^"]+)"/g)].map(m=>m[1]);
assert.equal(new Set(scripts).size,scripts.length);
for(const name of scripts){assert.ok(listed.has(name),name+' is not served');assert.ok(fs.existsSync(path.join(__dirname,'../static',name)),name+' is missing');}
const at=n=>{const i=scripts.indexOf(n);assert.ok(i>=0,n);return i;};
for(const kind of ['key','color','detail','geometry','overlay'])assert.ok(at('effect-registry.js')<at('video-effects-'+kind+'.js')&&at('video-effects-'+kind+'.js')<at('fx-stack.js'));
assert.ok(at('fx-stack.js')<at('feature-host.js')&&at('feature-host.js')<at('editor.js'));
console.log('PASS feature host and effect registry');
