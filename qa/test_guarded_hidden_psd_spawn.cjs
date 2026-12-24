'use strict';
const assert=require('node:assert/strict'),{normalizeSpawn}=require('./guarded_hidden_psd_spawn.cjs');
const chrome='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',own='/tmp/owned-unique';
const args=['--headless','--user-data-dir=/tmp/owned-unique/profile'];
const [file,options,spawn]=normalizeSpawn(chrome,args,{detached:true,stdio:'pipe'},own,chrome);
assert.equal(file,chrome);assert.equal(spawn.detached,false);assert.equal(spawn.stdio,'pipe');
assert.ok(options.includes('--disable-crashpad-for-testing'));
assert.ok(!args.includes('--disable-crashpad-for-testing'));
assert.throws(()=>normalizeSpawn('/bin/other',args,{detached:true},own,chrome),/detached/);
assert.throws(()=>normalizeSpawn(chrome,['--user-data-dir=/tmp/user-profile'],{detached:true},own,chrome),/outside/);
assert.deepEqual(normalizeSpawn('/usr/bin/python3',['server.py'],{stdio:'pipe'},own,chrome),
  ['/usr/bin/python3',['server.py'],{stdio:'pipe'}]);
console.log('Owned QA spawn normalization mock passed (no process launched).');
