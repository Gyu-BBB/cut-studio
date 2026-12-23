"""Disposable strict own-plugin VST3 ABI proof. No install, no generic scan."""
import hashlib
import json
import os
from pathlib import Path
import socket
import stat
import struct
import subprocess
import tempfile

FRAMES=24000
EXPECTED=bytearray(b'CSG1\x02\0\0\0')
for gain in (1,.5,.5):
    for n in range(FRAMES):
        EXPECTED.extend(struct.pack('<ff',((n*17%511)-255)/256*gain,((n*31%509)-254)/256*gain))
SANDBOX=Path('/usr/bin/sandbox-exec')


def read_pinned(path,digest):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:
        a=os.fstat(f.fileno())
        if not stat.S_ISREG(a.st_mode) or a.st_uid!=os.geteuid() or a.st_nlink!=1 or not 0<a.st_size<=1024**2:
            raise ValueError('not private fixed file')
        raw=f.read(a.st_size+1)
        b=os.fstat(f.fileno())
        if len(raw)!=a.st_size or (a.st_ino,a.st_size,a.st_mtime_ns,a.st_ctime_ns)!=(b.st_ino,b.st_size,b.st_mtime_ns,b.st_ctime_ns):
            raise ValueError('changed fixed file')
    if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('fixed SHA mismatch')
    return raw


def profile(stage,pins):
    exe=stage/'HostProof'
    files=[stage/f for f in pins]
    lit=lambda p:'(literal '+json.dumps(str(p))+')'
    directories={stage}
    for p in files:
        for parent in p.parents:
            if parent==stage:break
            directories.add(parent)
    metadata={Path('/'),Path('/dev/null'),*files,*directories}
    metadata.update(p for f in tuple(metadata) for p in f.parents)
    data={Path('/'),Path('/dev/null'),*files,*directories}
    system=' (subpath "/usr/lib") (subpath "/System/Library")'
    return '\n'.join(['(version 1)','(deny default)','(deny network*)',
        '(allow process-exec '+lit(exe)+')',
        '(allow file-read-metadata '+' '.join(lit(p) for p in sorted(metadata))+system+')',
        '(allow file-read-data '+' '.join(lit(p) for p in sorted(data))+system+')',
        '(allow sysctl-read)'])


def run(stage,pins,args,timeout=3,input_data=b''):
    # Each invocation verifies exactly the four private stage files again before
    # launching. There is deliberately no path selector or unsandboxed fallback.
    for f,digest in pins.items():read_pinned(stage/f,digest)
    return subprocess.run([str(SANDBOX),'-p',profile(stage,pins),str(stage/'HostProof'),*args],
                          cwd=stage,env={'PATH':'/usr/bin:/bin','LC_ALL':'C','HOME':str(stage)},
                          input=input_data,capture_output=True,timeout=timeout,check=False)


def accepted(completed):
    return completed.returncode==0 and completed.stderr==b'' and completed.stdout==EXPECTED


def prove(build_root,pins):
    if not SANDBOX.is_file():raise SystemExit('strict sandbox unavailable')
    with tempfile.TemporaryDirectory(prefix='cut-vst3-abi-private-') as d:
        root=Path(d).resolve();stage=root/'worker';stage.mkdir(mode=0o700)
        for f,digest in pins.items():
            raw=read_pinned(build_root/f,digest)
            p=stage/f;p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o500 if f in ('HostProof','GainProof.vst3/Contents/MacOS/GainProof') else 0o400)
            with os.fdopen(fd,'wb') as out:out.write(raw)
        sentinel=root/'outside-sentinel';sentinel.write_bytes(b'owned synthetic project sentinel')
        before=sentinel.read_bytes()
        # First prove strict read/write/network denial only against test-owned fixtures.
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0));listener.listen(1);listener.settimeout(.2)
            probe=run(stage,pins,['probe-denials',str(listener.getsockname()[1])])
            assert probe.returncode==0 and not probe.stderr,(probe.returncode,probe.stderr)
            assert b'read=' in probe.stdout
            try:listener.accept();raise AssertionError('Unexpected network')
            except TimeoutError:pass
        proof=run(stage,pins,['proof'])
        assert accepted(proof),(proof.returncode,len(proof.stdout),proof.stderr)
        # Even complete valid bytes from a failed worker are never accepted.
        failed=run(stage,pins,['fail-after-output'])
        assert failed.returncode==73 and failed.stdout==EXPECTED and not accepted(failed)
        try:run(stage,pins,['timeout-after-output'],timeout=1)
        except subprocess.TimeoutExpired as e:assert e.stdout==EXPECTED,(len(e.stdout or b''),e.stderr)
        else:raise AssertionError('timeout accepted')
        assert accepted(run(stage,pins,['proof']))
        copy_pcm=bytearray()
        expected_copy=bytearray(b'CSG1\x02\0\0\0')
        for i in range(FRAMES):
            values=((i*19%65521-32760)/32768,(i*47%65519-32759)/32768)
            copy_pcm.extend(struct.pack('<ff',*values))
            expected_copy.extend(struct.pack('<ff',values[0]/2,values[1]/2))
        copied=run(stage,pins,['copy'],input_data=copy_pcm)
        assert copied.returncode==0 and not copied.stderr and copied.stdout==expected_copy
        failed_copy=run(stage,pins,['copy-fail'],input_data=copy_pcm)
        assert failed_copy.returncode==73 and failed_copy.stdout==expected_copy
        try:run(stage,pins,['copy-timeout'],timeout=1,input_data=copy_pcm)
        except subprocess.TimeoutExpired as e:assert e.stdout==expected_copy
        else:raise AssertionError('copy worker timeout accepted')
        # A changed own plugin cannot start at all.
        plugin=stage/'GainProof.vst3/Contents/MacOS/GainProof';raw=plugin.read_bytes();plugin.chmod(0o600)
        plugin.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        try:run(stage,pins,['proof']);raise AssertionError('tampered worker accepted')
        except ValueError as e:assert str(e)=='fixed SHA mismatch'
        assert sentinel.read_bytes()==before and not (stage/'forbidden-write').exists()
        return {'sdk':'3.8.1 C ABI','factoryClasses':1,'sampleRate':48000,'channels':2,
                          'framesPerRun':FRAMES,'unityThenHalfThenRestoredHalf':True,
                          'exactIndependentPCM':True,'exactCopyInputPipePCM':True,'stateBytes':8,
                          'strictReadWriteNetworkDenied':probe.stdout.decode().strip(),
                          'failedAfterValidOutputRejected':True,'timedOutAfterValidOutputRejected':True,
                          'fixedDigestTamperRejected':True,'retryExact':True,'sentinelUnchanged':True}
if __name__=='__main__':raise SystemExit('Use build_and_prove.py; do not provide prebuilt plugins.')
