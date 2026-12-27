// Prepared exact byte oracle; no browser, file, transport or runtime acceptance.
const assert=require('node:assert/strict'),test=require('node:test'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const context={window:{},TextEncoder,TextDecoder};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../static/private-copy-envelope.js'),'utf8'),context);
const exact=context.window.CutStudioPrivateCopyEnvelope.exactDraftBytes,enc=s=>new TextEncoder().encode(s);
const old='a'.repeat(32),fresh='b'.repeat(32);
const original='{"assets":[],"id":"'+old+'","name":"한글","projectNotes":[]}';
const canonical=original.replace('"id":"'+old+'"','"id":"'+fresh+'"');
test('literal unique ID replacement preserves exact UTF-8',()=>{
  assert.equal(exact(enc(original),old,fresh,enc(canonical)),true);
  assert.equal(exact(enc(original),old,old,enc(original)),false);
});
test('same parsed graph alternate bytes, escaping and duplicate response refused',()=>{
  for(const alternate of [canonical.replace(',"projectNotes"',', "projectNotes"'),canonical.replace('한글','\\ud55c\\uae00'),
    canonical.replace('"id":"'+fresh+'"','"id":"'+fresh+'","id":"'+fresh+'"'),
    canonical.replace('"assets":[]','"assets":[],"assets":[]')]){
    assert.deepEqual(JSON.parse(alternate),JSON.parse(canonical));
    assert.equal(exact(enc(original),old,fresh,enc(alternate)),false);
  }
});
test('ambiguous source token, BOM and malformed source UTF-8 refused',()=>{
  const duplicate=original.replace('"id":"'+old+'"','"id":"'+old+'","id":"'+old+'"');
  assert.equal(exact(enc(duplicate),old,fresh,enc(duplicate.replaceAll(old,fresh))),false);
  const bom='\ufeff'+original;
  assert.equal(exact(enc(bom),old,fresh,enc('\ufeff'+canonical)),false);
  assert.equal(exact(Uint8Array.from([255]),old,fresh,Uint8Array.from([255])),false);
});
