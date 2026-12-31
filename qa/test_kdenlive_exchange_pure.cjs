'use strict';
// Kdenlive dialogs: file names, connection choices, loss texts and when the buttons unlock.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const K=require('../static/kdenlive-exchange.js');

assert.equal(K.fileName('여행 / 제주: 1부','.kdenlive'),'여행 _ 제주_ 1부.kdenlive');
assert.equal(K.fileName(' .. ','.srt'),'cut-studio.srt');
const library=[{id:'v',type:'video'},{id:'a',type:'audio'},{id:'i',type:'image'}];
assert.deepEqual(K.choices({kind:'av'},library).map(a=>a.id),['v','a']);
assert.deepEqual(K.choices({kind:'image'},library).map(a=>a.id),['i']);
assert.equal(K.howOf({assetId:null,how:'path'}),K.HOW.none);
assert.equal(K.howOf({assetId:'v',how:'name'}),K.HOW.name);
assert.equal(K.howOf({assetId:'v'}),K.HOW.chosen);

const row={changed:true,ko:'다른 모양의 전환은 디졸브로 바뀌어요',en:'Other transition shapes become a dissolve',count:3,names:['컷 1','컷 2']};
assert.deepEqual(K.lossText(row,false),{kind:'바뀜',text:'다른 모양의 전환은 디졸브로 바뀌어요 (3개) — 컷 1, 컷 2 외'});
assert.deepEqual(K.lossText({...row,changed:false,count:1,names:[]},true),{kind:'Left out',text:'Other transition shapes become a dissolve'});

assert.equal(K.blocked({}),false);
assert.equal(K.blocked({busy:true}),true);
assert.equal(K.blocked({missing:['s1'],accepted:true}),true,'every source must be connected');
assert.equal(K.blocked({losses:[row]}),true,'losses must be read first');
assert.equal(K.blocked({losses:[row],accepted:true}),false);
assert.equal(K.blocked({sequences:0}),true);
for(const pair of Object.values(K.HOW))assert.ok(pair.length===2&&pair.every(Boolean));

// Every refusal written in the Python modules has English words.
const hangul=/[가-힣]/;let refusals=0;
for(const file of ['kdenlive_format.py','kdenlive_read.py','kdenlive_write.py','kdenlive_project.py']){
  const source=fs.readFileSync(path.join(__dirname,'..',file),'utf8');
  for(const [,text] of source.matchAll(/(?:ValueError\(|^[A-Z_]+=|full=)f?'([^\n]*?[가-힣][^\n]*?)'(?=\)|\+|$)/gm)){
    const message=text.replace(/\{[^{}]*\}/g,'7'),english=K.serverText(message,true);refusals++;
    assert.ok(english!==message&&!hangul.test(english),file+': '+message+' -> '+english);
    assert.equal(K.serverText(message,false),message);
  }
}
assert.ok(refusals>=35,'found '+refusals);
assert.equal(K.serverText('‘제주 (1)’에는 클립이 200개 있어요. 180개까지 가져올 수 있어요.',true),'‘제주 (1)’ has 200 clips. Up to 180 can be imported.');
assert.equal(K.serverText('다른 오류',true,()=>'Other error'),'Other error');
console.log('PASS kdenlive exchange dialogs: names, connections, loss texts, unlock rules, '+refusals+' English refusals');
