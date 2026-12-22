"""Only fixed app-owned Apple effect helpers; runtime never compiles or enumerates AUs."""
import array
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys
import tempfile
import threading
import wave

ROOT=Path(__file__).resolve().parent
# The explicit isolated CLI still needs the reviewed sibling policy module.
# Keep Python's isolated-mode environment/site protections, not a cwd import.
if __name__=='__main__' and sys.flags.isolated:
    sys.path.insert(0,str(ROOT))
import apple_au_seatbelt
SOURCE=ROOT/'native/apple_offline_eq_worker.swift'
INSTALL=ROOT/'.apple-eq-local-v2'
SCHEMA='cut-studio.fixed-apple-eq-build-v2'
HIGHPASS_SOURCE=ROOT/'native/apple_offline_highpass_worker.swift'
HIGHPASS_INSTALL=ROOT/'.apple-highpass-local-v1'
HIGHPASS_SCHEMA='cut-studio.fixed-apple-highpass-build-v1'
CUTOFFS=(80,120,250)
DYNAMICS_SOURCE=ROOT/'native/apple_offline_dynamics_worker.swift'
DYNAMICS_INSTALL=ROOT/'.apple-dynamics-local-v1'
DYNAMICS_SCHEMA='cut-studio.fixed-apple-dynamics-build-v1'
THRESHOLDS=(-15,-25,-35)
DYNAMICS_PRESET={'recipeVersion':1,'unit':'aufx/dcmp/appl','headroomDb':5,
                 'expansionRatio':1,'expansionThresholdDb':-60,'attackMs':1,'releaseMs':50,
                 'makeupDb':0,'latencyCompensationSamples':256}


def helper_profile(mode):
    if mode=='dynamics':return DYNAMICS_SOURCE,DYNAMICS_INSTALL,DYNAMICS_SCHEMA
    if mode is True:return HIGHPASS_SOURCE,HIGHPASS_INSTALL,HIGHPASS_SCHEMA
    if mode is False:return SOURCE,INSTALL,SCHEMA
    raise ValueError('Unknown fixed Apple helper')
ENV={'PATH':'/usr/bin:/bin','LC_ALL':'C'}
RATE=48000
LIMIT_FRAMES=10*RATE
MAX_WAV=LIMIT_FRAMES*6+65536
MAX_BIN=2*1024*1024
MACH_ARM64=b'\xcf\xfa\xed\xfe\x0c\x00\x00\x01'
CENTERS=(250,1000,4000)
RECIPE_VERSION=2
GAINS=(-6,6)  # legacy test worker also permits neutral bypass
LOCK=threading.Lock()
UNAVAILABLE='선택형 Apple EQ 작업기가 없거나 검증되지 않았어요. 앱은 자동으로 빌드하거나 설치하지 않아요.'
INPUT='등록된 10초 이하 48 kHz 16·24비트 스테레오 PCM WAV 원본만 지원해요.'
FAILED='Apple EQ 처리를 완료하지 못했어요. 원본을 변경하지 않았어요.'
PEAK='처리 후 신호가 WAV 범위를 넘어요. 클리핑을 피하려고 사본을 만들지 않았어요.'
RECIPE='Apple EQ 사본이 가리키는 등록 원본 또는 저장된 설정이 맞지 않아요.'
SOURCE_CHANGED='Apple EQ 원본 WAV의 샘플이 이전 사본을 만들 때와 달라요.'
HIGHPASS_RECIPE='Apple 하이패스 사본이 가리키는 등록 원본 또는 저장된 설정이 맞지 않아요.'
HIGHPASS_SOURCE_CHANGED='Apple 하이패스 원본 WAV의 샘플이 이전 사본을 만들 때와 달라요.'


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _read_owned(dfd,name,mode,limit):
    fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=dfd)
    with os.fdopen(fd,'rb') as f:
        st=os.fstat(f.fileno())
        if (not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)!=mode
                or st.st_nlink!=1 or not 0<st.st_size<=limit):
            raise ValueError(UNAVAILABLE)
        data=f.read(limit+1)
        if len(data)!=st.st_size:raise ValueError(UNAVAILABLE)
        return data


def _expected(worker,highpass=False):
    if not worker.startswith(MACH_ARM64):raise ValueError(UNAVAILABLE)
    source,_,schema=helper_profile(highpass)
    return {'schema':schema,'arch':'arm64','sourceSha256':_digest(source.read_bytes()),
            'workerSha256':_digest(worker),'workerSize':len(worker)}


def checked_worker(highpass=False):
    if sys.platform!='darwin' or platform.machine()!='arm64':raise ValueError(UNAVAILABLE)
    try:
        dfd=os.open(helper_profile(highpass)[1],os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            ds=os.fstat(dfd)
            if ds.st_uid!=os.getuid() or stat.S_IMODE(ds.st_mode)!=0o700:raise ValueError(UNAVAILABLE)
            text=_read_owned(dfd,'receipt.json',0o600,1024)
            worker=_read_owned(dfd,'worker',0o700,MAX_BIN)
            def unique(pairs):
                fields=dict(pairs)
                if len(fields)!=len(pairs):raise ValueError(UNAVAILABLE)
                return fields
            if json.loads(text,object_pairs_hook=unique)!=_expected(worker,highpass):raise ValueError(UNAVAILABLE)
            return worker
        finally:
            os.close(dfd)
    except (OSError,ValueError,RecursionError) as error:
        raise ValueError(UNAVAILABLE) from error


def available(highpass=False):
    try:
        if apple_au_seatbelt.required() and not apple_au_seatbelt.available():return False
        checked_worker(highpass)
        return True
    except ValueError:return False


def build(highpass=False):
    """Explicit operator-only setup, never called from the HTTP application."""
    source,install,_=helper_profile(highpass)
    if sys.platform!='darwin' or platform.machine()!='arm64' or install.exists() or install.is_symlink():
        raise ValueError('Apple Silicon macOS와 작업기가 없는 앱 폴더에서만 빌드할 수 있어요.')
    with tempfile.TemporaryDirectory(prefix='.apple-eq-stage-',dir=ROOT) as d:
        scratch=Path(d); artifact=scratch/'artifact'
        artifact.mkdir(mode=0o700)
        worker=artifact/'worker'
        source_sha=_digest(source.read_bytes())
        subprocess.run(['/usr/bin/swiftc','-module-cache-path',str(scratch/'cache'),'-O',
                        str(source),'-o',str(worker)],check=True,timeout=120,stdin=subprocess.DEVNULL,
                       env=ENV,cwd=scratch)
        worker.chmod(0o700)
        with worker.open('rb') as f:body=f.read(MAX_BIN+1)
        receipt=_expected(body,highpass)
        if len(body)>MAX_BIN or receipt['sourceSha256']!=source_sha:raise ValueError(UNAVAILABLE)
        fd=os.open(artifact/'receipt.json',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w') as f:json.dump(receipt,f,sort_keys=True)
        if install.exists() or install.is_symlink():raise ValueError(UNAVAILABLE)
        os.rename(artifact,install)
    if not available(highpass):raise ValueError(UNAVAILABLE)


def registration_proof(probe,kind,extension):
    streams=probe.get('streams',[])
    if kind!='audio' or extension!='.wav' or len(streams)!=1:return None
    stream=streams[0]
    width={'pcm_s16le':16,'pcm_s24le':24}.get(stream.get('codec_name'))
    n=stream.get('duration_ts')
    if (stream.get('codec_type')!='audio' or width not in (16,24) or stream.get('bits_per_sample')!=width
            or stream.get('time_base')!='1/48000' or stream.get('start_pts',0)!=0
            or stream.get('sample_rate')!='48000' or stream.get('channels')!=2
            or stream.get('channel_layout') not in (None,'','unknown','stereo')
            or type(n) is not int or not 1<=n<=LIMIT_FRAMES):
        return None
    return {'frames':n,'bits':width}


def _registered_source(asset):
    # Materialized outputs also have PCM proof. They must never become the next
    # original, irrespective of whether their sample format is supported.
    if asset.get('type')!='audio' or 'appleEq' in asset or 'appleHighpass' in asset or 'appleDynamics' in asset:raise ValueError(INPUT)
    proof=asset.get('appleEqPcmSource')
    if type(proof) is dict and proof.keys()=={'frames','bits'}:
        n,bits=proof['frames'],proof['bits']
    else:
        old=asset.get('aafPcmSource')
        n=old.get('samples') if isinstance(old,dict) else None
        bits=16
    if type(n) is not int or not 1<=n<=LIMIT_FRAMES or type(bits) is not int or bits not in (16,24):
        raise ValueError(INPUT)
    return n,bits


def _read_pcm(asset,path):
    expected,bits=_registered_source(asset)
    if path.suffix.lower()!='.wav':raise ValueError(INPUT)
    width=bits//8
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or not 44<=st.st_size<=MAX_WAV:raise ValueError(INPUT)
        with os.fdopen(os.dup(fd),'rb') as f, wave.open(f,'rb') as w:
            n=w.getnframes()
            if (w.getnchannels(),w.getsampwidth(),w.getframerate(),w.getcomptype())!=(2,width,RATE,'NONE'):
                raise ValueError(INPUT)
            if n!=expected:raise ValueError(INPUT)
            raw=w.readframes(n)
            if len(raw)!=n*2*width:raise ValueError(INPUT)
    except (wave.Error,EOFError) as error:
        raise ValueError(INPUT) from error
    finally:
        os.close(fd)
    if width==2:
        vals=array.array('h');vals.frombytes(raw)
        if sys.byteorder!='little':vals.byteswap()
        pcm=array.array('f',(x/32768 for x in vals))
    else:
        # All signed 24-bit integers are exactly representable as Float32;
        # power-of-two scaling adds no rounding or downsampling.
        pcm=array.array('f',(int.from_bytes(raw[i:i+3],'little',signed=True)/(1<<23)
                             for i in range(0,len(raw),3)))
    if sys.byteorder!='little':pcm.byteswap()
    return n,pcm.tobytes()


def replay_settings(prior,prior_path,source):
    info=prior.get('appleEq')
    fields={'sourceId','gainDb','centerHz','bandwidthOctaves','frames'}
    try:original_frames,_=_registered_source(source)
    except ValueError as error:raise ValueError(RECIPE) from error
    if (prior.get('type')!='audio' or prior_path.suffix.lower()!='.wav' or prior.get('id')==source.get('id')
            or type(info) is not dict or not fields<=info.keys()
            or info.keys()-fields-{'inputPcmSha256','recipeVersion'}
            or info['sourceId']!=source.get('id') or type(info['gainDb']) is not int or info['gainDb'] not in GAINS
            or type(info['centerHz']) is not int or info['centerHz'] not in CENTERS
            or ('recipeVersion' not in info and info['centerHz']!=1000)
            or ('recipeVersion' in info and (type(info['recipeVersion']) is not int
                        or info['recipeVersion']!=RECIPE_VERSION or 'inputPcmSha256' not in info))
            or type(info['bandwidthOctaves']) is not float or info['bandwidthOctaves']!=.5
            or type(info['frames']) is not int or not 1<=info['frames']<=LIMIT_FRAMES
            or original_frames!=info['frames']):
        raise ValueError(RECIPE)
    digest=info.get('inputPcmSha256')
    if 'inputPcmSha256' in info and (type(digest) is not str or not re.fullmatch(r'[0-9a-f]{64}',digest)):
        raise ValueError(RECIPE)
    return digest


def _derive(asset,path,options,target,*,highpass=False,prior_pcm_digest=None):
    if not LOCK.acquire(blocking=False):raise ValueError(FAILED)
    try:
        n,pcm=_read_pcm(asset,path)
        digest=_digest(pcm)
        if prior_pcm_digest is not None and digest!=prior_pcm_digest:raise ValueError(SOURCE_CHANGED)
        worker=checked_worker(highpass)
        with tempfile.TemporaryDirectory(prefix='cut-apple-eq-worker-') as stage:
            program=Path(stage)/'worker'
            fd=os.open(program,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o700)
            with os.fdopen(fd,'wb') as f:f.write(worker)
            try:
                try:argv=apple_au_seatbelt.command(Path(stage),[str(program),'--frames',str(n),*options,'--render'])
                except ValueError as error:raise ValueError(UNAVAILABLE) from error
                out=subprocess.run(argv,input=pcm,capture_output=True,timeout=15,env=ENV,cwd=stage)
            except (OSError,subprocess.TimeoutExpired) as error:
                raise ValueError(FAILED) from error
        if out.returncode or out.stderr or len(out.stdout)!=n*8:raise ValueError(FAILED)
        values=array.array('f');values.frombytes(out.stdout)
        if sys.byteorder!='little':values.byteswap()
        scale=1<<23
        result=bytearray()
        for sample in values:
            if not math.isfinite(sample):raise ValueError(FAILED)
            i=round(sample*scale)
            if not -scale<=i<scale:raise ValueError(PEAK)
            result.extend(i.to_bytes(3,'little',signed=True))
        with wave.open(str(target),'wb') as w:
            w.setparams((2,3,RATE,n,'NONE','not compressed'))
            w.writeframes(result)
        return n,digest
    finally:
        LOCK.release()


def derive(asset,path,gain,target,*,center=1000,prior_pcm_digest=None):
    if type(gain) is not int or gain not in GAINS or type(center) is not int or center not in CENTERS:
        raise ValueError('Apple EQ 중심은 250/1000/4000 Hz, 게인은 −6/+6 dB만 지원해요.')
    n,digest=_derive(asset,path,('--gain-db',str(gain),'--center-hz',str(center)),target,prior_pcm_digest=prior_pcm_digest)
    return {'recipeVersion':RECIPE_VERSION,'gainDb':gain,'centerHz':center,'bandwidthOctaves':.5,
            'frames':n,'inputPcmSha256':digest}


def highpass_replay_settings(prior,prior_path,source):
    info=prior.get('appleHighpass')
    fields={'sourceId','recipeVersion','cutoffHz','resonanceDb','frames','inputPcmSha256','unit'}
    try:n,_=_registered_source(source)
    except ValueError as error:raise ValueError(HIGHPASS_RECIPE) from error
    if (prior.get('type')!='audio' or prior.get('id')==source.get('id') or prior_path.suffix.lower()!='.wav'
        or type(info) is not dict or info.keys()!=fields or info['sourceId']!=source.get('id')
        or type(info['recipeVersion']) is not int or info['recipeVersion']!=1
        or type(info['cutoffHz']) is not int or info['cutoffHz'] not in CUTOFFS
        or type(info['resonanceDb']) is not int or info['resonanceDb']!=0
        or type(info['frames']) is not int or info['frames']!=n or info['unit']!='aufx/hpas/appl'
        or type(info['inputPcmSha256']) is not str or not re.fullmatch(r'[0-9a-f]{64}',info['inputPcmSha256'])):
        raise ValueError(HIGHPASS_RECIPE)
    return info['inputPcmSha256']


def derive_highpass(asset,path,cutoff,target,*,prior_pcm_digest=None):
    if type(cutoff) is not int or cutoff not in CUTOFFS:
        raise ValueError('Apple 하이패스 차단 주파수는 80/120/250 Hz만 지원해요.')
    try:n,digest=_derive(asset,path,('--cutoff-hz',str(cutoff)),target,highpass=True,prior_pcm_digest=prior_pcm_digest)
    except ValueError as error:
        if str(error)==UNAVAILABLE:raise ValueError('선택형 Apple 하이패스 작업기가 없거나 검증되지 않았어요.') from error
        if str(error)==SOURCE_CHANGED:raise ValueError(HIGHPASS_SOURCE_CHANGED) from error
        if str(error)==FAILED:raise ValueError('Apple 하이패스 처리를 완료하지 못했어요. 원본을 변경하지 않았어요.') from error
        raise
    return {'recipeVersion':1,'cutoffHz':cutoff,'resonanceDb':0,
            'frames':n,'inputPcmSha256':digest,'unit':'aufx/hpas/appl'}


def dynamics_replay_settings(prior,prior_path,source):
    info=prior.get('appleDynamics')
    other={'sourceId','thresholdDb','frames','inputPcmSha256'}
    error='Apple 컴프레서 사본의 등록 원본 또는 저장된 설정이 맞지 않아요.'
    try:n,_=_registered_source(source)
    except ValueError as e:raise ValueError(error) from e
    if (prior.get('type')!='audio' or prior.get('id')==source.get('id') or prior_path.suffix.lower()!='.wav'
        or type(info) is not dict or info.keys()!=DYNAMICS_PRESET.keys()|other
        or any(type(info[k]) is not type(v) or info[k]!=v for k,v in DYNAMICS_PRESET.items())
        or info['sourceId']!=source.get('id') or type(info['frames']) is not int or info['frames']!=n
        or type(info['thresholdDb']) is not int or info['thresholdDb'] not in THRESHOLDS
        or type(info['inputPcmSha256']) is not str or not re.fullmatch(r'[0-9a-f]{64}',info['inputPcmSha256'])):
        raise ValueError(error)
    return info['inputPcmSha256']


def derive_dynamics(asset,path,threshold,target,*,prior_pcm_digest=None):
    if type(threshold) is not int or threshold not in THRESHOLDS:
        raise ValueError('Apple 컴프레서 임계값은 −15/−25/−35 dB만 지원해요.')
    try:n,digest=_derive(asset,path,('--threshold-db',str(threshold)),target,highpass='dynamics',prior_pcm_digest=prior_pcm_digest)
    except ValueError as error:
        messages={UNAVAILABLE:'선택형 Apple 컴프레서 작업기가 없거나 검증되지 않았어요.',
                  SOURCE_CHANGED:'Apple 컴프레서 원본 WAV의 샘플이 이전 사본을 만들 때와 달라요.',
                  FAILED:'Apple 컴프레서 처리를 완료하지 못했어요. 원본을 변경하지 않았어요.'}
        if str(error) in messages:raise ValueError(messages[str(error)]) from error
        raise
    return {**DYNAMICS_PRESET,'thresholdDb':threshold,'frames':n,'inputPcmSha256':digest}


if __name__=='__main__':
    if sys.argv[1:] not in (['--build'],['--build-highpass'],['--build-dynamics']):
        sys.exit('Explicit local build: python3 -I -B apple_eq_local.py --build or --build-highpass or --build-dynamics')
    highpass='dynamics' if sys.argv[1]=='--build-dynamics' else sys.argv[1]=='--build-highpass'
    try:
        build(highpass)
    except (ValueError,OSError,subprocess.SubprocessError) as error:
        sys.exit(str(error))
    print('Built optional app-local Apple '+('compressor' if highpass=='dynamics' else 'high-pass' if highpass else 'EQ')+'. No third-party plugs or installs.')
