"""Explicit later Apple ARM64 developer-tool proof; tiny authored C only.

Does not execute test Mach-O files or installed third-party tools being copied.
Run only in quiet QA after the resource guard allows local compilation.
"""
from pathlib import Path
import tempfile
import sys
import subprocess
import hashlib
import os

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import offline_private_relocator as relocate
import chunk_export_resource_guard as guard


def main():
    if sys.platform!='darwin':raise RuntimeError('Apple ARM64 required')
    if os.environ.get('CUT_STUDIO_QA_OFFLINE_RELOCATION_NATIVE')!='1':raise RuntimeError('explicit isolated native QA required')
    with tempfile.TemporaryDirectory(prefix='cut-private-relocation-native-') as tmp:
        root=Path(tmp).resolve();src=root/'authored';src.mkdir();out=root/'output';out.mkdir()
        # Separate empty folder so the resource guard never interprets nested
        # authored/output folders as untrusted stage entries.
        empty=root/'guard';empty.mkdir();guard.enforce(guard.sample(empty),True)
        (src/'dependency.c').write_text('int cut_authored_value(void) {return 42;}\n')
        (src/'entry.c').write_text('int cut_authored_value(void); int main(void) {return cut_authored_value()!=42;}\n')
        library=src/'libauthored.dylib';exe=src/'authored-entry'
        for command in (['/usr/bin/clang','-arch','arm64','-dynamiclib',str(src/'dependency.c'),'-Wl,-headerpad_max_install_names','-install_name','@rpath/'+library.name,'-o',str(library)],
                        ['/usr/bin/clang','-arch','arm64',str(src/'entry.c'),str(library),'-Wl,-headerpad_max_install_names','-Wl,-rpath,'+str(src),'-o',str(exe)]):
            guard.enforce(guard.sample(empty),True)
            subprocess.run(['/usr/bin/nice','-n','15',*command],check=True,timeout=30)
        originals={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in (library,exe)}
        p=relocate.discover([str(src)],{'ffmpeg':str(exe)})
        assert p['contextualEdgeCount']==1
        result=relocate.apply(p,out/'private',approve=True)
        moved=out/'moved-private';(out/'private').rename(moved)
        assert len(result['files'])==2
        assert result['adHocSignaturesVerified'] and not result['copiedBinaryExecuted']
        assert {x:hashlib.sha256(x.read_bytes()).hexdigest() for x in originals}==originals
        for record in p['records'].values():
            target=moved/record['destination']
            assert relocate.inspect(target)==record['after']
            subprocess.run(['/usr/bin/codesign','--verify','--strict',str(target)],check=True,timeout=10)
        print('Authored ARM64 static relocation: two real copied Mach-O files, contextual source edge and exact rewritten loader graph, ad-hoc signature verification after move, originals unchanged. No copied binary executed.')

if __name__=='__main__':main()
