"""Optional exact app-owned VST3 synthetic gain WAV copy; never scans plugins."""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import wave

ROOT=Path(__file__).resolve().parent
INSTALL=ROOT/'.fixed-vst3-local-v1'
SANDBOX=Path('/usr/bin/sandbox-exec')
ENABLE='CUT_STUDIO_FIXED_VST3_ENABLE'
FRAMES=24000
STATE=b'CSG1\x02\0\0\0'
PINS={
 'HostProof':'857a9806486646dbdb23d2fa139bda064a07c095602624c8aa2a9d1584bef335',
 'GainProof.vst3/Contents/MacOS/GainProof':'b7ae4d380174ff2aa0c537318574566e84097032163c90d86f9a91405e3aa5c4',
 'GainProof.vst3/Contents/Info.plist':'8f23dd53f4ca37f790e375cdd0e244ed2d55dcefe178f1dfa0e33c91699110ce',
 'GainProof.vst3/Contents/_CodeSignature/CodeResources':'6686de10a28a2fe11b36cbb86dcbacc827cfc4ea116b4dabf1845e5aee629e9b',
}
NOTICE='facf3001018f7b873c04f24e41d903a3cd85154ed53206d74ef044d612bbfe54'
HEADER='9f2069dea71abdd49b4b3233e90c7c485f682d1130f8bfa4c51d9fbe26797b6b'
SCHEMA='cut-studio.fixed-vst3-gain-copy.v1'
UNAVAILABLE='고정 VST3 시험 작업기가 없거나 엄격 격리 실행이 허용되지 않았어요.'
INPUT='등록된 48 kHz 스테레오 PCM16 WAV 24,000프레임 원본만 지원해요.'
FAILED='고정 VST3 작업기 검증에 실패했어요. 원본과 프로젝트를 변경하지 않았어요.'
LOCK=threading.Lock()


def sha(raw):return hashlib.sha256(raw).hexdigest()


def _read(path,expected=None,mode=None,cap=1024*1024):
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        a=os.fstat(f.fileno())
        if (not stat.S_ISREG(a.st_mode) or a.st_uid!=os.geteuid() or a.st_nlink!=1
            or (mode is not None and stat.S_IMODE(a.st_mode)!=mode)
            or not 0<a.st_size<=cap):raise ValueError(UNAVAILABLE)
        raw=f.read(a.st_size+1);b=os.fstat(f.fileno())
        if len(raw)!=a.st_size or _sig(a)!=_sig(b):raise ValueError(UNAVAILABLE)
    if expected is not None and sha(raw)!=expected:raise ValueError(UNAVAILABLE)
    return raw


def _sig(x):return (x.st_dev,x.st_ino,x.st_size,x.st_mode,x.st_nlink,x.st_ctime_ns,x.st_mtime_ns)


def _private_dir(path):
    st=path.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.geteuid() or stat.S_IMODE(st.st_mode)!=0o700:
        raise ValueError(UNAVAILABLE)


def _mode(name):
    return 0o500 if name in ('HostProof','GainProof.vst3/Contents/MacOS/GainProof') else 0o400


def _receipt():
    return json.dumps({'schema':SCHEMA,'headerSha256':HEADER,'artifacts':PINS,'noticeSha256':NOTICE,
                       'stateHex':STATE.hex()},sort_keys=True,separators=(',',':')).encode()


def _write(path,raw,mode):
    missing=[];parent=path.parent
    while not parent.exists():missing.append(parent);parent=parent.parent
    for folder in reversed(missing):folder.mkdir(mode=0o700)
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode),'wb') as f:f.write(raw)


def register_certified_build(folder,pins,notice):
    """Explicit setup after deterministic strict QA; called by local builder only."""
    if (sys.platform!='darwin' or os.uname().machine!='arm64' or pins!=PINS or sha(notice)!=NOTICE
        or INSTALL.exists() or INSTALL.is_symlink()):
        raise ValueError(UNAVAILABLE)
    payload={name:_read(folder/name,digest) for name,digest in PINS.items()}
    os.mkdir(INSTALL,0o700)
    try:
        for name,raw in payload.items():_write(INSTALL/name,raw,_mode(name))
        _write(INSTALL/'SDK-NOTICE.txt',notice,0o400)
        _write(INSTALL/'receipt.json',_receipt(),0o600)
        _checked_artifacts()
    except Exception:
        shutil.rmtree(INSTALL)
        raise


def _checked_artifacts():
    try:
        _private_dir(INSTALL)
        if _read(INSTALL/'receipt.json',mode=0o600,cap=2048)!=_receipt():raise ValueError(UNAVAILABLE)
        _read(INSTALL/'SDK-NOTICE.txt',expected=NOTICE,mode=0o400,cap=4096)
        for name in PINS:
            for folder in (INSTALL/name).parents:
                if folder==INSTALL:break
                _private_dir(folder)
        return {name:_read(INSTALL/name,digest,mode=_mode(name)) for name,digest in PINS.items()}
    except (OSError,ValueError) as e:raise ValueError(UNAVAILABLE) from e


def _require_enabled():
    if (sys.platform!='darwin' or os.uname().machine!='arm64' or os.environ.get(ENABLE)!='1'
        or not SANDBOX.is_file()):raise ValueError(UNAVAILABLE)


def available():
    try:_require_enabled();_checked_artifacts();return True
    except ValueError:return False


def _profile(stage):
    exe=stage/'HostProof';files=[stage/f for f in PINS];directories={stage}
    for p in files:
        for parent in p.parents:
            if parent==stage:break
            directories.add(parent)
    literal=lambda p:'(literal '+json.dumps(str(p))+')'
    data={Path('/'),Path('/dev/null'),*files,*directories};metadata=set(data)
    metadata.update(p for f in tuple(metadata) for p in f.parents)
    system=' (subpath "/usr/lib") (subpath "/System/Library")'
    return '\n'.join(['(version 1)','(deny default)','(deny network*)',
        '(allow process-exec '+literal(exe)+')',
        '(allow file-read-metadata '+' '.join(literal(p) for p in sorted(metadata))+system+')',
        '(allow file-read-data '+' '.join(literal(p) for p in sorted(data))+system+')',
        '(allow sysctl-read)'])


def _worker(input_data,root):
    _require_enabled();payload=_checked_artifacts()
    with tempfile.TemporaryDirectory(prefix='.fixed-vst3-worker-',dir=root) as d:
        stage=Path(d).resolve()
        for name,raw in payload.items():_write(stage/name,raw,_mode(name))
        for name,digest in PINS.items():_read(stage/name,digest,mode=_mode(name))
        # Fixed action only. These fault branches affect only the app-owned
        # worker in explicit disposable tests; no caller path or plug-in ID.
        mode='copy';timeout=3
        if (os.environ.get('CUT_STUDIO_QA_DISPOSABLE_VST3')=='1' and os.environ.get('CUT_STUDIO_QA_LOOPBACK_ONLY')=='1'
            and ROOT.is_relative_to(Path('/private/tmp'))):
            failure=os.environ.get('CUT_STUDIO_QA_VST3_FAILURE','')
            if failure=='exit':mode='copy-fail'
            elif failure=='timeout':mode='copy-timeout';timeout=1
        try:
            done=subprocess.run([str(SANDBOX),'-p',_profile(stage),str(stage/'HostProof'),mode],
                cwd=stage,env={'PATH':'/usr/bin:/bin','LC_ALL':'C','HOME':str(stage)},
                input=input_data,capture_output=True,timeout=timeout,check=False)
        except (OSError,subprocess.TimeoutExpired) as e:raise ValueError(FAILED) from e
        if done.returncode or done.stderr or len(done.stdout)!=8+FRAMES*8 or done.stdout[:8]!=STATE:
            raise ValueError(FAILED)
        return done.stdout[8:]


def _pcm(path,bits):
    try:
        raw=_read(path,cap=FRAMES*6+65536)
        with wave.open(io.BytesIO(raw),'rb') as w:
            if (w.getnchannels(),w.getframerate(),w.getsampwidth(),w.getnframes(),w.getcomptype())!=(2,48000,bits//8,FRAMES,'NONE'):
                raise ValueError(INPUT)
            pcm=w.readframes(FRAMES)
            if len(pcm)!=FRAMES*2*(bits//8):raise ValueError(INPUT)
        return pcm
    except (OSError,EOFError,wave.Error,ValueError) as e:raise ValueError(INPUT) from e


def _eligible(asset):
    return (asset.get('type')=='audio' and asset.get('appleEqPcmSource')=={'bits':16,'frames':FRAMES}
        and not any(asset.get(k) for k in ('fixedVst3Gain','appleEq','appleHighpass','appleDynamics'))
        and str(asset.get('filename','')).endswith('.wav'))


def recipe(source,input_sha,output_sha):
    return {'schema':SCHEMA,'sourceId':source['id'],'frames':FRAMES,'sampleRate':48000,'channels':2,
            'inputPcmSha256':input_sha,'outputPcmSha256':output_sha,'stateHex':STATE.hex(),
            'hostSha256':PINS['HostProof'],'pluginSha256':PINS['GainProof.vst3/Contents/MacOS/GainProof'],
            'headerSha256':HEADER}


def derive(source,path,dest,root,*,previous=None):
    if not _eligible(source):raise ValueError(INPUT)
    if not LOCK.acquire(blocking=False):raise ValueError(FAILED)
    try:
        _require_enabled();_checked_artifacts()
        before=_sig(path.stat(follow_symlinks=False));pcm=_pcm(path,16)
        original_digest=sha(pcm)
        if previous is not None:
            prior,prior_path=previous
            prior_pcm=_pcm(prior_path,24)
            if prior.get('fixedVst3Gain')!=recipe(source,original_digest,sha(prior_pcm)):
                raise ValueError(FAILED)
        samples=struct.unpack('<'+'h'*(FRAMES*2),pcm)
        input_data=struct.pack('<'+'f'*(FRAMES*2),*(s/32768 for s in samples))
        processed=_worker(input_data,root)
        # Independently verify every sample is expected exact half-gain. The
        # published PCM24 is built from actual returned VST3 output samples.
        values=struct.unpack('<'+'f'*(FRAMES*2),processed)
        out=bytearray()
        for value,original in zip(values,samples):
            if value!=original/65536:raise ValueError(FAILED)
            out.extend(round(value*8388608).to_bytes(3,'little',signed=True))
        if _sig(path.stat(follow_symlinks=False))!=before or _pcm(path,16)!=pcm:raise ValueError(FAILED)
        with wave.open(str(dest),'wb') as w:
            w.setnchannels(2);w.setsampwidth(3);w.setframerate(48000);w.writeframes(out)
        if _pcm(dest,24)!=out:raise ValueError(FAILED)
        return recipe(source,original_digest,sha(out))
    finally:LOCK.release()
