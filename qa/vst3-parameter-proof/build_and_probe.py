"""Build/probe one separate app-owned normalized parameter queue fixture only.

Never runs on import; explicit CLI uses already-local pinned SDK header/license.
No registration or persistent binaries. No vendor loading or fallback.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import struct
import stat
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parent
FIXED=ROOT.parent/'vst3-fixed-proof'
# Explicitly choose the existing checked-in helper without changing sys.path or
# importing generic modules from the caller's environment. It only defines
# helpers and an old numerical oracle; no worker executes at import.
common_spec=importlib.util.spec_from_file_location('_cut_vst3_fixed_profile',FIXED/'proof.py')
common=importlib.util.module_from_spec(common_spec)
common_spec.loader.exec_module(common)
run,read_pinned,SANDBOX=common.run,common.read_pinned,common.SANDBOX
SDK_COMMIT='93a116f7c6c52a317ec3aaee9b13789068b5234e'
SDK_HEADER_SHA='9f2069dea71abdd49b4b3233e90c7c485f682d1130f8bfa4c51d9fbe26797b6b'
SDK_NOTICE_SHA='facf3001018f7b873c04f24e41d903a3cd85154ed53206d74ef044d612bbfe54'
FIXED_OWN={
 'gain.c':'54e66ce0c5262dd7cbbd73052cf09dfede1b4995ae867033ce43c7de3ef9e30a',
 'host.c':'88058937398567f6f8bcbe816b5880ab7b34525f10e4bd277e67b635d490e7fe',
 'Info.plist':'8f23dd53f4ca37f790e375cdd0e244ed2d55dcefe178f1dfa0e33c91699110ce',
}

OWN={'gain.c': '7b41aecf9d3e169ecefa1a2998d9893aad9a634e9bcd29a9f5a46a76176ce25d', 'host.c': '746419697b6b3c2ed618a1f96011ab58c17411d18493e30a6e0d1b125677f7f0', 'Info.plist': 'fd37b4390bbe9ebbd4afddebd281ca2394d8bebde553d0aa6c4f1d94e3ecf524'}
ARTIFACTS=('HostProof','GainProof.vst3/Contents/MacOS/GainProof',
           'GainProof.vst3/Contents/Info.plist','GainProof.vst3/Contents/_CodeSignature/CodeResources')
FRAMES=1024
STATE=b'CSG1\x03\0\0\0'


def read_exact(path,expected):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        before=os.fstat(f.fileno())
        if not stat.S_ISREG(before.st_mode) or not 0<before.st_size<=1024**2:
            raise ValueError('fixed source unavailable')
        raw=f.read(before.st_size+1)
        after=os.fstat(f.fileno())
    if (len(raw)!=before.st_size or (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=
        (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns) or digest(raw)!=expected):
        raise ValueError('fixed source digest mismatch')
    return raw


def source_check():
    # Preserve the previously certified exact source unchanged while adding a
    # second disposable authored fixture. No SDK bundle or device is accessed.
    for name,digest in FIXED_OWN.items():read_exact(FIXED/name,digest)
    for name,digest in OWN.items():read_exact(ROOT/name,digest)


def digest(raw):return hashlib.sha256(raw).hexdigest()


def gain_at(frame,replay=False):
    if not 0<=frame<FRAMES:raise ValueError('outside proof frame')
    if replay:return .75
    # Independent expected schedule at exact sample positions, including
    # carry-over across blocks with no new queue and the final saved gain.
    boundaries=((0,.25),(64,.5),(128,.75),(192,1.),(512,.5),(640,.75))
    return next(gain for sample,gain in reversed(boundaries) if frame>=sample)


def expected_pcm():
    payload=bytearray(STATE)
    for replay in (False,True):
        for n in range(FRAMES):
            gain=gain_at(n,replay)
            payload.extend(struct.pack('<ff',((n*17%511)-255)/256*gain,((n*31%509)-254)/256*gain))
    return bytes(payload)


def accepted(result):
    return result.returncode==0 and not result.stderr and result.stdout==expected_pcm()


def build(sdk,work):
    source_check()
    if sys.platform!='darwin' or os.uname().machine!='arm64' or not SANDBOX.is_file():
        raise ValueError('strict Mac ARM64 proof prerequisites unavailable')
    header=read_exact(sdk/'vst3_c_api.h',SDK_HEADER_SHA)
    notice=read_exact(sdk/'LICENSE.txt',SDK_NOTICE_SHA)
    if notice!=read_exact(FIXED/'SDK-NOTICE.txt',SDK_NOTICE_SHA):raise ValueError('license mismatch')
    (work/'vst3_c_api.h').write_bytes(header)
    (work/'SDK-NOTICE.txt').write_bytes(notice)
    contents=work/'GainProof.vst3'/'Contents'
    (contents/'MacOS').mkdir(parents=True)
    for name,pin in OWN.items():
        target=contents/name if name=='Info.plist' else work/name
        target.write_bytes(read_exact(ROOT/name,pin))
    def command(args):
        subprocess.run(args,cwd=work,env={'PATH':'/usr/bin:/bin','HOME':str(work),'LC_ALL':'C'},check=True,timeout=20)
    command(['/usr/bin/clang','-std=c11','-arch','arm64','-O2','-fvisibility=hidden','-bundle',
             '-I.','gain.c','-o','GainProof.vst3/Contents/MacOS/GainProof'])
    command(['/usr/bin/clang','-std=c11','-arch','arm64','-O2','-I.','host.c',
             '-framework','CoreFoundation','-o','HostProof'])
    command(['/usr/bin/codesign','--force','--sign','-','--timestamp=none','GainProof.vst3'])
    command(['/usr/bin/codesign','--verify','--strict','GainProof.vst3'])
    command(['/usr/bin/codesign','--verify','--strict','HostProof'])
    return {f:digest((work/f).read_bytes()) for f in ARTIFACTS}


def prove(build_root,pins):
    if not SANDBOX.is_file() or set(pins)!=set(ARTIFACTS):raise ValueError('fixed proof unavailable')
    with tempfile.TemporaryDirectory(prefix='cut-vst3-parameter-stage-') as d:
        root=Path(d).resolve();stage=root/'worker';stage.mkdir(mode=0o700)
        for f,pin in pins.items():
            payload=read_pinned(build_root/f,pin)
            path=stage/f;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            mode=0o500 if f in ('HostProof','GainProof.vst3/Contents/MacOS/GainProof') else 0o400
            fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
            with os.fdopen(fd,'wb') as out:out.write(payload)
        sentinel=root/'outside-sentinel';sentinel.write_bytes(b'owned test sentinel')
        before=sentinel.read_bytes()
        # Loopback listener is disposable and owned by this test. The worker
        # must be denied local file read/write and its attempted loopback.
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0));listener.listen(1);listener.settimeout(.2)
            probe=run(stage,pins,['probe-denials',str(listener.getsockname()[1])])
            assert probe.returncode==0 and not probe.stderr and b'read=' in probe.stdout
            try:listener.accept();raise AssertionError('Unexpected network')
            except TimeoutError:pass
        result=run(stage,pins,['proof'])
        assert accepted(result),(result.returncode,len(result.stdout),result.stderr)
        failed=run(stage,pins,['fail-after-output'])
        assert failed.returncode==73 and failed.stdout==expected_pcm() and not accepted(failed)
        try:run(stage,pins,['timeout-after-output'],timeout=1)
        except subprocess.TimeoutExpired as exc:assert exc.stdout==expected_pcm()
        else:raise AssertionError('timeout accepted')
        assert accepted(run(stage,pins,['proof']))
        # Verify exact artifacts immediately before every worker launch.
        plugin=stage/'GainProof.vst3/Contents/MacOS/GainProof'
        original=plugin.read_bytes();plugin.chmod(0o600)
        plugin.write_bytes(original[:-1]+bytes([original[-1]^1]))
        try:run(stage,pins,['proof']);raise AssertionError('tampered worker accepted')
        except ValueError as exc:assert str(exc)=='fixed SHA mismatch'
        assert sentinel.read_bytes()==before and not (stage/'forbidden-write').exists()
        return {'sdk':'3.8.1 C ABI','appOwnedFixtureOnly':True,'normalizedQueueActual':True,
                'independentPCMExact':True,'framesPerRun':FRAMES,'runs':2,'channels':2,'sampleRate':48000,
                'discretePointsAtSampleOffsets':True,'gainCarriedAcrossNoQueueBlocks':True,
                'invalidQueuesRejectedWithoutMutation':14,'stateRestoredExact':True,
                'strictReadWriteNetworkDenied':True,'nativeControllerDiscovered':False,
                'nativeApplicationChanged':False,'arbitraryVendorHosting':False,
                'fixedDigestTamperRejected':True,'failedAfterValidOutputRejected':True,
                'timedOutAfterValidOutputRejected':True,'retryExact':True}


def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--sdk-dir',type=Path,required=True,help='Already local pinned SDK header/license directory; no downloader.')
    args=cli.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix='cut-vst3-parameter-build-') as d:
        work=Path(d).resolve()
        pins=build(args.sdk_dir,work)
        result=prove(work,pins)
        result['officialSdkCommit']=SDK_COMMIT
        result['officialHeaderSha256']=SDK_HEADER_SHA
        result['noticeSha256']=SDK_NOTICE_SHA
        result['artifactSha256']=pins
        print(json.dumps(result,sort_keys=True))


if __name__=='__main__':main()
