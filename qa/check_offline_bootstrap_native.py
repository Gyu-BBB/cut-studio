"""Apple Silicon: real tiny Mach-O assembly, stock-system pre-runtime verifier."""
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from check_runtime_manifest_native import check
from offline_local_assembler import assemble
import offline_source_package as source
from offline_bootstrap_index import write_index
from test_offline_bootstrap_index import verify


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def exercise(scratch,bundle,manifest):
    archive=scratch/'app.zip';source.build(Path(__file__).resolve().parents[1],archive)
    manifest_file=scratch/'runtime-manifest.json';manifest_file.write_text(json.dumps(manifest))
    result=scratch/'private_assembly'
    assemble(archive,sha(archive),bundle,manifest_file,sha(manifest_file),result,approve_local_only=True)
    index=scratch/'bootstrap.tsv';receipt=write_index(result,sha(result/'ASSEMBLY.json'),index)
    checked=verify(result,index,receipt['index_sha256'])
    assert checked.returncode==0,checked.stderr
    proof=json.loads(checked.stdout)
    assert proof['files']==receipt['files'] and proof['directories']==receipt['directories']
    assert not proof['runtimeExecuted'] and not proof['independentRuntimeVerified']
    # A same-size tamper invalidates an owner-approved assembly before launch.
    pinned=result/'ASSEMBLY.json';original=pinned.read_bytes()
    pinned.write_bytes(b'!' + original[1:])
    reject=verify(result,index,receipt['index_sha256']);assert reject.returncode!=0
    pinned.write_bytes(original)
    try:write_index(result,'0'*64,scratch/'bad.tsv')
    except ValueError:pass
    else:raise AssertionError('unapproved receipt accepted')
    assert not (scratch/'bad.tsv').exists()
    print(json.dumps({'stockMacOSReceipt':proof,'indexPinVerified':True,'tamperRefused':True,
        'wrongAssemblyPinRefused':True,'fixtureBinariesExecuted':0}))

if __name__=='__main__':check(exercise)
