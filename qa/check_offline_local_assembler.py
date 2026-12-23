"""Actual Apple Silicon fixture assembly; never run any staged binary."""
from pathlib import Path
import hashlib
import json
import stat
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import offline_source_package as source_package
from offline_local_assembler import assemble
from check_runtime_manifest_native import check


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def assemble_fixture(scratch,bundle,doc):
    # Use actual committed source archive, not dummy app code, but do not launch it.
    source=scratch/'source.zip';source_package.build(Path(__file__).resolve().parents[1],source)
    manifest=scratch/'manifest.json';manifest.write_text(json.dumps(doc,sort_keys=True))
    output=scratch/'assembled'
    pins=(source,sha(source),bundle,manifest,sha(manifest))
    blocked=[]
    def reject(args,expected,**kw):
        try:assemble(*args,**kw)
        except (ValueError,FileExistsError) as exc:
            assert expected in str(exc),(expected,str(exc));blocked.append(expected)
        else:raise AssertionError('unexpected assembly accepted')
    reject((*pins,output),'approval required')
    reject((source,'0'*64,bundle,manifest,sha(manifest),output),'digest mismatch',approve_local_only=True)
    reject((source,sha(source),bundle,manifest,'0'*64,output),'digest mismatch',approve_local_only=True)
    assert not output.exists()
    bad=scratch/'bad.zip';bad.write_bytes(b'invalid archive')
    try:
        assemble(bad,sha(bad),bundle,manifest,sha(manifest),output,approve_local_only=True)
    except Exception as exc:
        import zipfile
        assert isinstance(exc,zipfile.BadZipFile),type(exc)
        blocked.append('invalid source ZIP cleanup')
    else:raise AssertionError('invalid source archive accepted')
    assert not output.exists()
    receipt=assemble(*pins,output,approve_local_only=True)
    assert receipt['runtime_static_receipt']['static_edges']==4 and not receipt['runtime_executed']
    assert stat.S_IMODE(output.stat().st_mode)==0o700
    assert sha(output/'SOURCE.zip')==pins[1] and sha(output/'RUNTIME_MANIFEST.json')==pins[4]
    for name,record in doc['files'].items():
        assert sha(output/'runtime'/name)==record['sha256']
        assert stat.S_IMODE((output/'runtime'/name).stat().st_mode)==(0o700 if record['kind']=='mach-o' else 0o600)
    assert (output/'app'/source_package.LAUNCHER).is_file()
    before=sha(output/'ASSEMBLY.json')
    reject((*pins,output),'File exists',approve_local_only=True)
    assert sha(output/'ASSEMBLY.json')==before
    second=scratch/'second'
    assert assemble(*pins,second,approve_local_only=True)==receipt
    assert (second/'ASSEMBLY.json').read_bytes()==(output/'ASSEMBLY.json').read_bytes()
    # A newly hashed manifest with stale file pins still fails before new output.
    (bundle/'provenance/notice.txt').write_text('tampered provenance')
    reject((*pins,scratch/'third'),'digest mismatch',approve_local_only=True)
    assert not (scratch/'third').exists()
    (bundle/'provenance/notice.txt').write_text('Cut Studio QA-generated fixture; no third-party runtime.\n')
    print(json.dumps({'assembly':receipt,'blocked':blocked,'deterministic_receipt':True,'runtime_execution_count':0},indent=2))

if __name__=='__main__':check(assemble_fixture)
