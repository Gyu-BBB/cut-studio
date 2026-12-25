"""Opt-in exact pinned authored VST3 static CLI witness, no code loading.

Only one earlier app-owned proof package is eligible. No other source path,
plugin directory, binary execution, IPC, media, or network is used.
The product CLI's main(args) is invoked in-process; no subprocess.
"""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import sys
import tempfile

import audio_plugin_selection as selection
import audio_plugin_static_loader as loader
from audio_plugin_preflight import DIR_FLAGS

OPT = 'CUT_STUDIO_QA_APPROVED_VST3_STATIC_WITNESS'
ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path('/private/tmp/cut-vst3-fixed-proof-93a116f')
NAME = 'GainProof.vst3'
TOKEN = 'a4' * 16
EXPECTED_INVENTORY = '25d8d5c2c83c84e87802ac95c3a5c4519d257b5005f48a05e3fc8318de3c8f58'
RECORDS = (
    {'path':'', 'kind':'dir', 'mode':0o755},
    {'path':'Contents', 'kind':'dir', 'mode':0o755},
    {'path':'Contents/Info.plist', 'kind':'file', 'mode':0o644, 'bytes':318,
     'sha256':'8f23dd53f4ca37f790e375cdd0e244ed2d55dcefe178f1dfa0e33c91699110ce'},
    {'path':'Contents/MacOS', 'kind':'dir', 'mode':0o755},
    {'path':'Contents/MacOS/GainProof', 'kind':'file', 'mode':0o755, 'bytes':69264,
     'sha256':'b7ae4d380174ff2aa0c537318574566e84097032163c90d86f9a91405e3aa5c4'},
    {'path':'Contents/_CodeSignature', 'kind':'dir', 'mode':0o755},
    {'path':'Contents/_CodeSignature/CodeResources', 'kind':'file', 'mode':0o644, 'bytes':2200,
     'sha256':'6686de10a28a2fe11b36cbb86dcbacc827cfc4ea116b4dabf1845e5aee629e9b'},
)
EXPECTED = {'schema':loader.SCHEMA,'declaredMachOBinaries':1,'bundleLocalLoadEdges':0,
            'allowedSystemLoadDeclarations':1,'declaredArm64DependencyClosureMatched':True,
            'runtimeDependenciesVerified':False,'dynamicLoadingVerified':False,'hostContextVerified':False,
            'signatureVerified':False,'workerExecuted':False,'hostingEnabled':False,'projectWritten':False,
            'inventoryMatched':True,'privateStaging':True,'format':'vst3'}
REFUSAL = {'schema':loader.SCHEMA,'status':'refused',
           'reasonCode':'AUDIO_PLUGIN_SELECTION_INVALID_OR_CHANGED','runtimeDependenciesVerified':False,
           'workerExecuted':False,'hostingEnabled':False,'projectWritten':False}
TAMPER = 'Contents/_CodeSignature/CodeResources'


def need(ok):
    if not ok:
        raise ValueError('STATIC_WITNESS_REFUSED')


def exact_inventory(records):
    need(records == list(RECORDS))
    digest = hashlib.sha256(selection.canonical({'schema':selection.SCHEMA,'format':'vst3',
                'bundle':NAME,'entries':records})).hexdigest()
    need(digest == EXPECTED_INVENTORY)
    return digest


def exact_response(text, status, *, refusal=False):
    need(type(text) is str and len(text) <= 4096 and type(status) is int
         and status == (2 if refusal else 0))
    def unique(pairs):
        result = dict(pairs)
        need(len(result) == len(pairs))
        return result
    obj = json.loads(text, object_pairs_hook=unique)
    target = REFUSAL if refusal else EXPECTED
    need(type(obj) is dict and set(obj) == set(target)
         and all(type(obj[k]) is type(v) and obj[k] == v for k,v in target.items()))
    return True


def cli(data, digest, *, refusal=False):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        status = loader.main([str(data),TOKEN,NAME,digest])
    return exact_response(out.getvalue(),status,refusal=refusal)


def private_dir(path):
    st = path.lstat()
    need(stat.S_ISDIR(st.st_mode) and st.st_uid == os.geteuid() and stat.S_IMODE(st.st_mode) == 0o700)


def copy_exact(bundlefd, stamps, destination):
    # Paths come only from the literal expected and matched inventory above.
    # Preserve exact source modes inside the new owner-private enclosing root.
    for row in RECORDS:
        target = destination / row['path']
        if row['kind'] == 'dir':
            target.mkdir(mode=0o700)
        else:
            with loader.checked_file(bundlefd,row['path'],stamps) as fd:
                body = os.pread(fd,row['bytes'],0)
                need(len(body) == row['bytes'] and hashlib.sha256(body).hexdigest() == row['sha256'])
            with target.open('xb') as f:
                f.write(body)
        target.chmod(row['mode'])


def unchanged_bundle(bundlefd, stamps):
    # Rehash exactly the same selected package, not any of its siblings.
    records, after, _, _ = selection.inventory(bundlefd, private=True)
    need(exact_inventory(records) == EXPECTED_INVENTORY and after == stamps)


def check_copy(destination):
    fd = os.open(destination, DIR_FLAGS)
    try:
        r, stamps, _, _ = selection.inventory(fd, private=True)
        need(exact_inventory(r) == EXPECTED_INVENTORY)
        return stamps
    finally:
        os.close(fd)


def mutate_copy(destination, stamps, old, new):
    # In-place same-size mutation only of the exact owned test-copy inode.
    # Do not follow symbolic links or use a caller-controlled path. Recheck
    # each container and the leaf before writing, then return its new stamp.
    need(type(old) is bytes and type(new) is bytes and len(old) == len(new) > 0)
    with contextlib.ExitStack() as stack:
        fd = os.open(destination, DIR_FLAGS); stack.callback(os.close, fd)
        need(selection.stamp(os.fstat(fd)) == stamps[''])
        for name in ('Contents','Contents/_CodeSignature'):
            fd = os.open(name.rsplit('/',1)[-1], DIR_FLAGS, dir_fd=fd)
            stack.callback(os.close,fd)
            need(selection.stamp(os.fstat(fd)) == stamps[name])
        leaf = os.open('CodeResources',os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
        stack.callback(os.close,leaf)
        before = os.fstat(leaf)
        need(selection.stamp(before) == stamps[TAMPER] and stat.S_ISREG(before.st_mode)
             and before.st_uid == os.geteuid() and before.st_nlink == 1
             and before.st_size == len(old) and os.pread(leaf,len(old),0) == old)
        need(os.pwrite(leaf,new,0) == len(new) and os.pread(leaf,len(new),0) == new)
        after = os.fstat(leaf)
        need(selection.stamp(after)[:7] == selection.stamp(before)[:7]
             and selection.stamp(os.stat('CodeResources',dir_fd=fd,follow_symlinks=False)) == selection.stamp(after))
        return {**stamps,TAMPER:selection.stamp(after)}


def witness():
    need(sys.platform == 'darwin' and os.uname().machine == 'arm64' and ROOT.parent == Path('/private/tmp')
         and ROOT.stat().st_uid == os.geteuid() and os.environ.get(OPT) == '1')
    # The previously pinned package is the only source. If it is absent or
    # changed, fail; do not search or build/register any other plug-in.
    private_dir(SOURCE)
    rootfd = os.open(SOURCE, DIR_FLAGS)
    try:
        rootstamp = selection.stamp(os.fstat(rootfd))
        need(rootstamp == selection.stamp(SOURCE.lstat()))
        bundlefd = os.open(NAME, DIR_FLAGS, dir_fd=rootfd)
        try:
            records, stamps, _, _ = selection.inventory(bundlefd, private=True)
            digest = exact_inventory(records)
            with tempfile.TemporaryDirectory(prefix='cut-static-vst3-witness-',dir='/private/tmp') as scratch:
                owned = Path(scratch)
                private_dir(owned)
                data = owned / 'data'
                imports = data / 'mcp-media-import'
                stage = imports / (TOKEN + '.plugin-selection')
                plugin = stage / 'VST3'
                for p in (data, data/'projects', imports, stage, plugin):
                    p.mkdir(mode=0o700); private_dir(p)
                destination = plugin / NAME
                copy_exact(bundlefd,stamps,destination)
                copied = check_copy(destination)
                need(cli(data,digest))
                need(check_copy(destination) == copied)

                # Test mismatch and restore only in this exact private copy.
                fd = os.open(destination, DIR_FLAGS)
                try:
                    with loader.checked_file(fd,TAMPER,copied) as leaf:
                        original = os.pread(leaf,copied[TAMPER][6],0)
                        need(hashlib.sha256(original).hexdigest() == RECORDS[-1]['sha256'])
                finally:
                    os.close(fd)
                changed = bytes([original[0] ^ 1]) + original[1:]
                mutated = mutate_copy(destination,copied,original,changed)
                need(cli(data,digest,refusal=True))
                mutate_copy(destination,mutated,changed,original)
                restored = check_copy(destination)
                need(cli(data,digest))
                need(check_copy(destination) == restored)
                need(os.listdir(data/'projects') == [])
                need(os.listdir(imports) == [stage.name] and os.listdir(stage) == ['VST3']
                     and os.listdir(plugin) == [NAME])
                unchanged_bundle(bundlefd,stamps)
                need(selection.stamp(os.fstat(rootfd)) == rootstamp
                     and selection.stamp(os.stat(NAME, dir_fd=rootfd,follow_symlinks=False)) == stamps[''])
            need(not owned.exists())
        finally:
            os.close(bundlefd)
    finally:
        os.close(rootfd)
    return {**EXPECTED,'exactAuthoredPackage':True,'sourceInventoryAndIdentityUnchanged':True,
            'staticCliEntryVerified':True,'sameSizeMismatchRefused':True,'restoredCopyVerified':True,
            'privateTempRemoved':True,'processLaunch':False,'ipcStarted':False}


def main(argv=None):
    if argv is None: argv = sys.argv[1:]
    if argv or os.environ.get(OPT) != '1':
        return 2
    try:
        result = witness()
    except (ValueError, OSError, KeyError, TypeError, RecursionError, UnicodeError):
        print(json.dumps({'status':'blocked','workerExecuted':False,'hostingEnabled':False}))
        return 2
    print(json.dumps(result,sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
