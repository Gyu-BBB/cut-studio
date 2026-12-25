'use strict';
// Execute the actual editor's pure nested-name predicate, no DOM/browser.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const code=fs.readFileSync(path.join(__dirname,'../static/editor.js'),'utf8');
const start=code.indexOf('  const nestedPsdNameOK='),end=code.indexOf('  const layerDialog=',start);
assert.ok(start>=0&&end>start);
const env={};vm.createContext(env);
vm.runInContext(code.slice(start,end)+'\nthis.nameOK=nestedPsdNameOK;this.isNested=nestedPsdTrack;',env);
for(const name of ['Subject: 01','.Background','...','A/B\\C','Outer: A/B','inner.','한글 🌙'])assert.equal(env.nameOK(name),true,name);
for(const name of ['', ' leading','trailing ','line\nbreak','a'.repeat(81),'zero\u200bwidth','non\u00a0breaking','\ud800'])assert.equal(env.nameOK(name),false,name);
assert.equal(env.isNested({psdRaster:{folderPath:[]}}),true);
assert.equal(env.isNested({psdRaster:{folder:null}}),false);
assert.equal(env.isNested({}),false);
console.log('Nested PSD labels preserve printable punctuation, reject unsupported name edits; ordinary tracks unchanged.');
