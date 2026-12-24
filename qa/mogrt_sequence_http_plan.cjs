'use strict';
// Invoke only the product's data-only planner; no DOM, browser, SDK or network.
const {sequencePlan}=require('../static/mogrt-inspect.js');
const fs=require('node:fs'),assert=require('node:assert/strict');
if(require.main===module){
  assert.equal(process.argv.length,2);
  const raw=fs.readFileSync(0);
  assert.ok(raw.length>0&&raw.length<=2*1024*1024);
  const args=JSON.parse(raw.toString('utf8'));
  process.stdout.write(JSON.stringify(sequencePlan(args)));
}
