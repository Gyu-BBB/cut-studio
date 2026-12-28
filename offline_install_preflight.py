"""Read-only, exact source/runtime pre-assembly gate for an operator-declared Mac.

Requires trusted local inputs and existing Apple static inspection tools.
Never installs, copies, launches, signs, or publishes anything.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import zipfile

import offline_source_package as source
import offline_runtime_manifest as runtime


def read_source(path, expected):
    path = Path(path)
    runtime.need(path.is_absolute() and path.resolve(strict=True) == path,
                 'canonical source archive required')
    runtime.need(type(expected) is str and runtime.HEX.fullmatch(expected),
                 'exact source SHA required')
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as fd:
        before = os.fstat(fd.fileno())
        runtime.need(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
                     and 0 < before.st_size <= source.MAX_TOTAL, 'invalid source archive')
        raw = fd.read(before.st_size + 1)
        stamp = lambda st: (st.st_dev, st.st_ino, st.st_mode, st.st_nlink,
                            st.st_size, st.st_mtime_ns, st.st_ctime_ns)
        runtime.need(len(raw) == before.st_size and
                     stamp(before) == stamp(os.fstat(fd.fileno())) == stamp(path.lstat())
                     and hashlib.sha256(raw).hexdigest() == expected, 'source archive changed or digest mismatch')
    return raw


def portable_declared_paths(names):
    # Common case/Unicode-insensitive Mac volumes may alias distinct names,
    # including parent prefixes. Empty, unreferenced directories are not
    # inferred from a file manifest.
    nodes = set(names)
    for name in names:
        runtime.relative(name)
        nodes.update(str(parent) for parent in PurePosixPath(name).parents if str(parent) != '.')
    source.portable_inventory(nodes)


def preflight(source_zip, source_sha256, revision, runtime_root, manifest_path,
              manifest_sha256, destination, *, runner=runtime.run):
    runtime.need(type(revision) is str and re.fullmatch('[a-f0-9]{40,64}', revision),
                 'exact source revision required')
    body = read_source(source_zip, source_sha256)
    doc, files = source.checked_bytes(body)
    runtime.need(doc['format'] == source.FORMAT and doc['revision'] == revision,
                 'exact v2 source revision required')
    version = files['VERSION'].decode('ascii').strip()
    runtime.need(re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', version), 'exact source version required')
    raw = runtime.read_manifest_for_destination(manifest_path)
    runtime.need(type(manifest_sha256) is str and runtime.HEX.fullmatch(manifest_sha256)
                 and hashlib.sha256(raw).hexdigest() == manifest_sha256, 'exact manifest SHA required')
    manifest = json.loads(raw.decode('utf8'), object_pairs_hook=runtime.unique_fields,
                          parse_constant=lambda _:runtime.need(False,'nonfinite manifest value'))
    runtime.need(type(manifest) is dict and type(manifest.get('files')) is dict,
                 'invalid runtime manifest')
    portable_declared_paths(manifest['files'])
    entries = {role: runtime.relative(manifest['entries'][role]['path'])
               for role in ('python', 'ffmpeg', 'ffprobe')}
    paths = {role: PurePosixPath(name) for role, name in entries.items()}
    runtime.need(len(set(entries.values())) == 3 and paths['ffmpeg'].name == 'ffmpeg'
                 and paths['ffprobe'].name == 'ffprobe'
                 and paths['ffmpeg'].parent == paths['ffprobe'].parent,
                 'launcher requires distinct adjacent ffmpeg/ffprobe entries')
    report = runtime.review_destination(runtime_root, raw, manifest_sha256, destination, runner)
    return {'format':'cut-studio.private-install-preflight-v1',
            'status':'static_preassembly_passed' if report['declared_destination_gate_passed'] else 'declared_destination_below_floor',
            'source_sha256':source_sha256, 'source_revision':revision, 'source_version':version,
            'source_files':len(doc['files']), 'declared_paths_portable':True,
            'launcher_roles_verified':True, 'runtime':report,
            'assembly_created':False, 'runtime_executed':False, 'clean_mac_install_verified':False,
            'redistribution_rights_verified':False, 'publishing_permitted':False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('source_zip','source_sha256','revision','runtime_root','manifest_path','manifest_sha256','destination'):
        p.add_argument(key)
    a = p.parse_args()
    try:
        result = preflight(**vars(a))
    except (ValueError, OSError, TypeError, KeyError, RuntimeError, RecursionError,
            zipfile.BadZipFile, subprocess.SubprocessError):
        print(json.dumps({'format':'cut-studio.private-install-preflight-v1',
                          'status':'blocked','assembly_created':False,'runtime_executed':False,
                          'clean_mac_install_verified':False,'redistribution_rights_verified':False,
                          'publishing_permitted':False}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0 if result['status'] == 'static_preassembly_passed' else 1


if __name__ == '__main__':
    sys.exit(main())
