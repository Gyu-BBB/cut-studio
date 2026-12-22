// Full human-free frozen camera corpus, one isolated browser job at a time.
// Arguments follow this explicit order; the individual runner verifies each SHA.
const assert=require('node:assert/strict'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const names=['duck','ball','dive','pivot','caterpillar','snail','rabbit','butterfly','pendula','squirrels'];
const files=process.argv.slice(2);
assert.equal(files.length,names.length,'Provide frozen originals in order: '+names.join(' '));
assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
const report=[];
for(const [i,name] of names.entries()){
 const args=[path.join(__dirname,'test_real_object_mask_browser.cjs'),path.resolve(files[i]),name];
 const out=execFileSync(process.execPath,args,{encoding:'utf8',timeout:100000});
 const prefix='MSK-05 independently annotated camera case; ';
 const text=out.split('\n').find(l=>l.startsWith(prefix));
 assert.ok(text,'missing report for '+name);
 const result=JSON.parse(text.slice(prefix.length));
 assert.equal(result.caseId,name);
 const tracks=result.results.filter(m=>m.outcome==='accepted');
 const verdict=tracks.some(t=>t.missFrames.length===0&&t.unsuppressedOccludedFrames.length===0)?'complete':
   tracks.length?'partial':'refused';
 const row={caseId:name,verdict,modes:result.results};
 report.push(row);console.log(JSON.stringify(row));
}
const totals={complete:0,partial:0,refused:0};
for(const r of report)totals[r.verdict]++;
assert.deepEqual(totals,{complete:1,partial:1,refused:8});
assert.equal(report.find(r=>r.caseId==='duck').verdict,'complete');
assert.equal(report.find(r=>r.caseId==='rabbit').verdict,'partial');
console.log(JSON.stringify({totals,firstFailedSampleLocations:report.flatMap(x=>x.modes).filter(x=>Number.isInteger(x.firstFailedTimelineFrame)).length}));
