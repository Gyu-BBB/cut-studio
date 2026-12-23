"""Opt-in Apple Silicon static closure witness; compile only our tiny C fixtures.

No fixture executable is ever run. No dependencies fetched, no live app touched.
The generated provenance records are deliberately synthetic, not licensing evidence.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

# Allow direct script invocation from the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from offline_runtime_manifest import verify


def check(on_valid=None):
    with tempfile.TemporaryDirectory(prefix='cut-runtime-static-') as tmp:
        scratch = Path(tmp).resolve()
        bundle = scratch / 'bundle'
        for name in ('bin', 'lib', 'alternate', 'provenance'):
            (bundle / name).mkdir(parents=True)
        source = bundle / 'provenance'
        (source / 'notice.txt').write_text('Cut Studio QA-generated fixture; no third-party runtime.\n')
        (source / 'leaf.c').write_text('int leaf(void) { return 11; }\n')
        (source / 'one.c').write_text('extern int leaf(void); int one(void) { return leaf()+1; }\n')
        (source / 'main.c').write_text('extern int one(void); int main(void) { return one()==12 ? 0 : 1; }\n')
        calls = []

        def clang(*args):
            command = ['/usr/bin/clang', '-arch', 'arm64', *map(str, args)]
            # Record paths relative to our private fixture, not machine-specific locations.
            calls.append(' '.join(command).replace(str(scratch), '<fixture>'))
            subprocess.run(command, check=True, cwd=scratch, capture_output=True,
                           timeout=30, env={'PATH':'/usr/bin:/bin','HOME':str(scratch),'LC_ALL':'C'})

        leaf = bundle/'lib/libleaf.dylib'; one = bundle/'lib/libone.dylib'
        clang('-dynamiclib', source/'leaf.c', '-install_name', '@loader_path/libleaf.dylib', '-o', leaf)
        clang('-dynamiclib', source/'one.c', leaf, '-install_name', '@rpath/libone.dylib', '-o', one)

        def link(role, *extra):
            clang(source/'main.c', one, '-Wl,-rpath,@executable_path/../lib', *extra, '-o', bundle/'bin'/role)

        for role in ('python', 'ffmpeg', 'ffprobe'):
            link(role)

        def manifest():
            (source/'build.txt').write_text('\n'.join(calls)+'\n')
            records = {}
            for path in sorted(bundle.rglob('*')):
                if path.is_file():
                    name = path.relative_to(bundle).as_posix()
                    kind = ('license' if name.endswith('notice.txt') else
                            'corresponding_source' if name.endswith('.c') else
                            'build_config' if name.endswith('build.txt') else 'mach-o')
                    records[name] = {'sha256':hashlib.sha256(path.read_bytes()).hexdigest(), 'component':'qa-fixture','kind':kind}
            return {'format':'cut-studio.arm64-runtime-manifest-v1', 'system_roots':['/usr/lib/'], 'files':records,
                    'entries':{r:{'path':f'bin/{r}','explicit_dynamic_modules':[]} for r in ('python','ffmpeg','ffprobe')},
                    'components':{'qa-fixture':{'version':'1','source_url':'https://example.invalid/cut-studio-qa-fixture',
                                               'license':['provenance/notice.txt'], 'corresponding_source':['provenance/leaf.c','provenance/one.c','provenance/main.c'],
                                               'build_config':['provenance/build.txt']}}}

        valid = manifest()
        receipt = verify(bundle,valid)
        assert receipt['status']=='static_manifest_and_closure_verified',receipt
        assert receipt['pinned_files']==10 and receipt['mach_o_files']==5 and receipt['static_edges']==4, receipt
        assert not receipt['independent_runtime_verified'] and not receipt['redistribution_rights_verified']
        if on_valid is not None:
            on_valid(scratch,bundle,valid)
        blocked = {}

        def reject(name, doc, expected):
            try:
                verify(bundle, doc)
            except ValueError as exc:
                assert expected in str(exc), (name,str(exc))
                blocked[name] = str(exc)
            else:
                raise AssertionError(f'{name} unexpectedly accepted')

        original = leaf.read_bytes()
        leaf.write_bytes(original + b'changed')
        reject('tamper',valid,'digest mismatch')
        leaf.write_bytes(original)
        assert verify(bundle,valid)==receipt

        # Two real dylibs with the same install-name in two actual rpaths.
        shutil.copyfile(one, bundle/'alternate/libone.dylib')
        link('python','-Wl,-rpath,@executable_path/../alternate')
        reject('ambiguous-rpath',manifest(),'ambiguous rpath')
        (bundle/'alternate/libone.dylib').unlink()
        link('python')
        assert verify(bundle,manifest())['static_edges']==4

        # Compile an app-owned library outside the bundle. Its absolute install
        # name becomes a real LC_LOAD_DYLIB in the inner library, not a mock.
        external = scratch/'outside.dylib'
        clang('-dynamiclib', source/'leaf.c', '-install_name', external, '-o', external)
        clang('-dynamiclib', source/'one.c', external, '-install_name', '@rpath/libone.dylib','-o',one)
        reject('transitive-external',manifest(),'external or noncanonical absolute')
        return {'positive':receipt,'blocked':blocked,'fixture_binaries_executed':0,'third_party_runtime_downloaded':False}


if __name__ == '__main__':
    print(json.dumps(check(),indent=2))
