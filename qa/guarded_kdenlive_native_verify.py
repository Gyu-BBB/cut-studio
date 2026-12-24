"""Opt-in fixed, strictly isolated verify-file candidate; never GUI or render.

The operator prepares and independently probes two owned synthetic silent
fixtures. This runner pins their bytes and the supplied probe witness, uses
actual native validation/OTIO export/import to produce the fixed project, and
may invoke only signature verification and the exact existing Kdenlive binary
in two separate owned groups. No access to ordinary project/media roots.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import stat
import subprocess
import sys
import time

from qa import guarded_hidden_psd_browser as ownership
from qa import offline_editor_execution as resource
from qa import kdenlive_native_migration as migration

MODE = 'CUT_STUDIO_QA_KDENLIVE_NATIVE_VERIFY'
PIN = re.compile(r'[0-9a-f]{64}\Z')
BUNDLE_PINS = {
    'Contents/MacOS/kdenlive':'1d9cefb3e1143f2663122b239c24414532d9089fe8209725a6314d57d95c37a2',
    'Contents/Info.plist':'03b90706258bd88f526656635e3e4848908b45cbb04f1cf396ad2224d26b945a',
    'Contents/_CodeSignature/CodeResources':'7d7c36901dfb31f1088c84dddcbe9d6905d154969518e6ef37ab04dd5a3dbd4d',
}
WALL = 45
CAP = 64*1024
SYSTEM = (Path('/System/Library'), Path('/usr/lib'))


def need(ok, msg='fixed private native verify required'):
    if not ok:
        raise ValueError(msg)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked_file(path, expected, private=True, cap=16*1024**2):
    need(type(expected) is str and PIN.fullmatch(expected))
    path=Path(path)
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,'rb') as f:
        before=os.fstat(f.fileno())
        ident=lambda st:(st.st_dev,st.st_ino,st.st_uid,st.st_mode,st.st_nlink,st.st_size)
        need(stat.S_ISREG(before.st_mode) and 0<before.st_size<=cap
             and (not private or (before.st_uid==os.geteuid() and before.st_nlink==1
                                  and stat.S_IMODE(before.st_mode)==0o600)))
        body=f.read(cap+1)
        need(len(body)==before.st_size and ident(before)==ident(os.fstat(f.fileno()))
             and ident(before)==ident(path.lstat()) and digest(body)==expected)
    return body


def bundle_identity(bundle):
    bundle=Path(bundle)
    need(bundle.name=='kdenlive.app' and bundle.is_absolute()
         and bundle==bundle.resolve(strict=True) and str(bundle).isascii())
    binary=bundle/'Contents/MacOS/kdenlive'
    need(binary==binary.resolve(strict=True) and os.access(binary,os.X_OK))
    for rel,sha in BUNDLE_PINS.items():
        path=bundle/rel
        need(path==path.resolve(strict=True))
        checked_file(path,sha,private=False)
    info=plistlib.loads((bundle/'Contents/Info.plist').read_bytes())
    need(info.get('CFBundleIdentifier')=='org.kde.Kdenlive'
         and info.get('CFBundleExecutable')=='kdenlive'
         and info.get('CFBundleVersion')=='26.12.0')
    return binary


def state(root, red_sha, blue_sha, witness_sha, *, initial=True):
    root=Path(root)
    sources=migration.fixture_sources(root)
    need(root==root.resolve(strict=True) and stat.S_IMODE(root.lstat().st_mode)==0o700
         and root.lstat().st_uid==os.geteuid() and root.is_dir())
    if initial:
        need(set(os.listdir(root))=={'red.mp4','blue.mp4','sources.json'})
    pins={'red':red_sha,'blue':blue_sha}
    for key,path in sources.items():
        checked_file(path,pins[key])
    witness=checked_file(root/'sources.json',witness_sha,cap=32*1024)
    raw=json.loads(witness,object_pairs_hook=otio_unique)
    need(type(raw) is dict and set(raw)==set(sources))
    refs={}
    probes={}
    for key,path in sources.items():
        entry=raw[key]
        need(type(entry) is dict and set(entry)=={'sha256','probe'} and entry['sha256']==pins[key])
        asset={'id':key,'name':path.name,'type':'video','duration':.4,
               'width':migration.W,'height':migration.H,'hasAudio':False}
        probe=entry['probe']
        # Check witness semantics using the identical OTIO source gate.
        need(type(probe) is dict and set(probe)=={'streams'} and type(probe['streams']) is list
             and len(probe['streams'])==1 and type(probe['streams'][0]) is dict)
        need(set(probe['streams'][0])<={'codec_type','codec_name','width','height','r_frame_rate',
                                     'avg_frame_rate','nb_frames','sample_aspect_ratio','field_order',
                                     'start_time'})
        from otio_export import _source
        _,frames=_source(asset,path,lambda p:probe,migration.FPS,migration.W,migration.H)
        need(frames==migration.SOURCE_FRAMES)
        refs[key]=(asset,path)
        probes[path]=probe
    return refs,probes


def otio_unique(pairs):
    d={}
    for k,v in pairs:
        need(k not in d)
        d[k]=v
    return d


def literals(paths):
    return ' '.join('(literal '+json.dumps(str(p))+')' for p in sorted(set(paths)))


def subpaths(paths):
    return ' '.join('(subpath '+json.dumps(str(p))+')' for p in sorted(set(paths)))


def fixed_policy(stage,bundle,binary,root):
    need(stage in ('signature','native-verify'))
    bundle,binary,root=map(Path,(bundle,binary,root))
    sources=migration.fixture_sources(root)
    proof=root/'proof'
    profile_dirs=tuple(proof/x for x in ('home','config','cache','data','tmp'))
    exe=Path('/usr/bin/codesign') if stage=='signature' else binary
    exact_reads=[Path('/dev/null'),exe]
    writable=()
    if stage=='native-verify':
        exact_reads += [proof/'fixture.kdenlive',*sources.values()]
        writable=profile_dirs
    metadata={Path('/'),*exact_reads,bundle,*writable}
    metadata |= {parent for item in metadata for parent in item.parents}
    # Parent directory metadata is allowed, never their file contents.
    rules=['(version 1)','(deny default)','(deny network*)','(deny file-write*)',
           '(allow process-exec '+literals([exe])+')',
           '(allow sysctl-read)',
           '(allow file-read-metadata '+literals(metadata)+' '+subpaths((bundle,*SYSTEM,*writable))+')',
           '(allow file-read-data file-read-xattr '+literals(exact_reads)+' '+subpaths((bundle,*SYSTEM,*writable))+')']
    if writable:
        rules.append('(allow file-write* '+subpaths(writable)+')')
    return '\n'.join(rules)


def fixed_command(stage,bundle,binary,root):
    root,bundle,binary=map(Path,(root,bundle,binary))
    proof=root/'proof'
    if stage=='signature':
        args=['/usr/bin/codesign','--verify','--deep','--strict',str(bundle)]
    elif stage=='native-verify':
        args=[str(binary),'--no-welcome','--config',str(proof/'config/kdenliverc'),
              '--verify-file',str(proof/'fixture.kdenlive')]
    else:
        raise ValueError('unknown fixed stage')
    return ['/usr/bin/nice','-n',str(resource.guard.NICE),'/usr/bin/sandbox-exec',
            '-f',str(proof/(stage+'.sb')),*args]


def fixed_environment(root):
    proof=Path(root)/'proof'
    return {'PATH':'/usr/bin:/bin','HOME':str(proof/'home'),'CFFIXED_USER_HOME':str(proof/'home'),
            'XDG_CONFIG_HOME':str(proof/'config'),'XDG_CACHE_HOME':str(proof/'cache'),
            'XDG_DATA_HOME':str(proof/'data'),'TMPDIR':str(proof/'tmp'),'LANG':'C','LC_ALL':'C',
            'QT_QPA_PLATFORM':'offscreen','MLT_NO_VDPAU':'1'}


class VerifyBlocked(RuntimeError):
    def __init__(self, reason, cleanup, exit_code=None, guard=None):
        super().__init__(reason)
        self.cleanup=cleanup
        self.exit_code=exit_code
        self.guard=guard


def run_guarded(stage,bundle,binary,root,flat):
    """One exact bounded child; no retries and no external process matching."""
    try:resource.checkpoint(root,flat,'before-start')
    except ownership.Blocked as exc:
        raise VerifyBlocked('guardBlocked',True,guard=exc.evidence) from None
    proof=root/'proof'
    resource.new_file(proof,stage+'.sb',fixed_policy(stage,bundle,binary,root).encode())
    with (proof/(stage+'.stdout')).open('xb') as out,(proof/(stage+'.stderr')).open('xb') as err:
        os.fchmod(out.fileno(),0o600);os.fchmod(err.fileno(),0o600)
        proc=subprocess.Popen(fixed_command(stage,bundle,binary,root),env=fixed_environment(root),
                              cwd=proof,stdin=subprocess.DEVNULL,stdout=out,stderr=err,
                              start_new_session=True,umask=0o077)
        group=None;clean=False;failed=None;exit_code=None
        try:
            group=ownership.OwnedGroup(proc.pid,os.geteuid(),os.getpid(),os.getpgrp())
            need(os.getpgid(proc.pid)==os.getsid(proc.pid)==proc.pid)
            group.session_proved=True;group.confirm(ownership.processes())
            start=time.monotonic()
            while ownership.peek_exit(proc) is None:
                _,escaped=group.observe(ownership.processes())
                need(not escaped and time.monotonic()-start<=WALL)
                need(max(os.fstat(out.fileno()).st_size,os.fstat(err.fileno()).st_size)<=CAP)
                resource.checkpoint(root,flat,'child-active',proc.pid)
                time.sleep(.25)
            exit_code=ownership.peek_exit(proc)
            need(exit_code==0)
            need(max(os.fstat(out.fileno()).st_size,os.fstat(err.fileno()).st_size)<=CAP)
            need(group.empty(ownership.processes()))
            resource.checkpoint(root,flat,'after-exit')
        except BaseException as exc:
            failed=exc
        finally:
            if group is None:
                if proc.poll() is None:proc.kill()
                proc.wait(timeout=2)
            else:
                try:
                    clean=ownership.cleanup(proc,group) and ownership.marker_absent(proof)
                except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):
                    # Existing fallback targets only the exact confirmed,
                    # unreaped session; never report verified cleanup.
                    ownership._last_resort(proc,group)
                    clean=False
        if not clean:
            raise VerifyBlocked('ownedCleanupUnverified',False,exit_code)
        if failed is not None:
            blocked=isinstance(failed,ownership.Blocked)
            raise VerifyBlocked('guardBlocked' if blocked else 'childBlocked',True,exit_code,
                                getattr(failed,'evidence',None) if blocked else None) from None


def execute(a):
    need(os.environ.get(MODE)=='1' and a.approve_fixed_native_verify
         and sys.platform=='darwin' and os.uname().machine=='arm64')
    root=Path(a.root);bundle=Path(a.bundle)
    binary=bundle_identity(bundle)
    refs,probes=state(root,a.red_sha,a.blue_sha,a.witness_sha)
    template=checked_file(Path(a.template),migration.TEMPLATE_SHA256,private=False,cap=32*1024)
    # Actual native validation, no server, no ordinary media root.
    from server import validate
    otio,plan=migration.export_and_preview(root,refs.__getitem__,probes.__getitem__,
                                           lambda p:validate(p,isolated_assets=refs))
    native=migration.build_native(template,root,plan)
    proof=root/'proof';proof.mkdir(mode=0o700)
    flat=root/'sample-empty';flat.mkdir(mode=0o700)
    for name in ('home','config','cache','data','tmp'):
        (proof/name).mkdir(mode=0o700)
    resource.new_file(proof,'fixture.kdenlive',native)
    # This source-only candidate is not claimed to have a functioning Qt
    # policy; a denied phase must be reported, never automatic fallback.
    stage='signature'
    try:
        run_guarded(stage,bundle,binary,root,flat)
        bundle_identity(bundle)
        state(root,a.red_sha,a.blue_sha,a.witness_sha,initial=False)
        stage='native-verify'
        run_guarded(stage,bundle,binary,root,flat)
        bundle_identity(bundle)
        state(root,a.red_sha,a.blue_sha,a.witness_sha,initial=False)
        need((proof/'fixture.kdenlive').read_bytes()==native
             and migration.readback(native,root)==migration.CUTS)
        need(checked_file(Path(a.template),migration.TEMPLATE_SHA256,private=False,cap=32*1024)==template)
    except VerifyBlocked as exc:
        return {'status':'blocked','stage':stage,'reason':str(exc),'exitCode':exc.exit_code,
                'guardEvidence':exc.guard,'ownedCleanupVerified':exc.cleanup,
                'privateScratchRetained':True,'hostNativeVerifyAccepted':False,
                'hostRenderVerified':False,'kdenliveOtioImportVerified':False}
    except (ValueError,OSError,RuntimeError,subprocess.SubprocessError):
        return {'status':'blocked','stage':stage,'reason':'prerequisiteOrPinRefused',
                'privateScratchRetained':True,'hostNativeVerifyAccepted':False,
                'hostRenderVerified':False,'kdenliveOtioImportVerified':False}
    return {'status':'passed','stage':'native-verify','privateScratchRetained':True,
            'fixtureSourceMetadataWitnessOnly':True,'sourceBytesPinned':True,
            'nativeOtiowriteReadbackVerified':True,'nativeProjectReadbackVerified':True,
            'hostNativeVerifyAccepted':True,'hostRenderVerified':False,'kdenliveOtioImportVerified':False,
            'hostGuiVerified':False,'hostSaveReopenVerified':False,'genericMigrationVerified':False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('root','bundle','template','red_sha','blue_sha','witness_sha'):
        p.add_argument(name)
    p.add_argument('--approve-fixed-native-verify',action='store_true')
    try:
        report=execute(p.parse_args())
    except (ValueError,OSError,RuntimeError,subprocess.SubprocessError,KeyError,TypeError):
        report={'status':'blocked','stage':'preflight','hostNativeVerifyAccepted':False}
    print(json.dumps(report,sort_keys=True))
    return 0 if report['status']=='passed' else 1


if __name__=='__main__':
    sys.exit(main())
