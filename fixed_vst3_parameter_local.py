"""Separate optional app-owned discrete VST3 parameter WAV copy.

New candidate worker cannot run or register until a real isolated build/proof
has produced and independently pinned all four exact artifacts. Never loads
a vendor path, changes original files, or changes the previous fixed worker.
"""
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import wave

import fixed_vst3_local as fixed

ROOT=Path(__file__).resolve().parent
INSTALL=ROOT/'.fixed-vst3-parameter-copy-v1'
ENABLE='CUT_STUDIO_FIXED_VST3_PARAMETER_ENABLE'
FRAMES=fixed.FRAMES
SCHEMA='cut-studio.fixed-vst3-parameter-gain-copy.v1'
UNAVAILABLE='선택형 VST3 시험 작업기가 아직 인증 또는 준비되지 않았어요.'
FAILED='선택형 VST3 작업기 검증에 실패했어요. 원본과 프로젝트를 변경하지 않았어요.'
INPUT=fixed.INPUT
ARTIFACTS=set(fixed.PINS)
# Filled only after actual new host build+PCM certification. Empty refuses.
PINS={
    'GainProof.vst3/Contents/Info.plist': 'fd37b4390bbe9ebbd4afddebd281ca2394d8bebde553d0aa6c4f1d94e3ecf524',
    'GainProof.vst3/Contents/MacOS/GainProof': '838ec625bf2d3ececefb9b60db135787c49b524ada2cadc80f5f4004031ed368',
    'GainProof.vst3/Contents/_CodeSignature/CodeResources': '6686de10a28a2fe11b36cbb86dcbacc827cfc4ea116b4dabf1845e5aee629e9b',
    'HostProof': 'e51bfba0ce665208d80b49a61a890f490cba802b35bef363e4bf93a61d6eafa1',
}


def checked_step(step):
    if type(step) is not int or not 0<=step<=3:raise ValueError(INPUT)
    return step


def state(step):
    return b'CSG1'+bytes((checked_step(step)+1,0,0,0))


def certified_pins():
    return set(PINS)==ARTIFACTS and all(type(p) is str and len(p)==64 and all(c in '0123456789abcdef' for c in p) for p in PINS.values())


def receipt():
    return json.dumps({'schema':SCHEMA,'headerSha256':fixed.HEADER,'artifacts':PINS,'noticeSha256':fixed.NOTICE,
                       'parameterId':0x01020304,'discreteSteps':3},sort_keys=True,separators=(',',':')).encode()


def register_certified_build(folder,pins,notice):
    if (sys.platform!='darwin' or os.uname().machine!='arm64' or not certified_pins() or pins!=PINS
        or fixed.sha(notice)!=fixed.NOTICE or INSTALL.exists() or INSTALL.is_symlink()):
        raise ValueError(UNAVAILABLE)
    payload={name:fixed._read(folder/name,digest) for name,digest in PINS.items()}
    os.mkdir(INSTALL,0o700)
    try:
        for name,raw in payload.items():fixed._write(INSTALL/name,raw,fixed._mode(name))
        fixed._write(INSTALL/'SDK-NOTICE.txt',notice,0o400)
        fixed._write(INSTALL/'receipt.json',receipt(),0o600)
        checked_artifacts()
    except Exception:
        shutil.rmtree(INSTALL)
        raise


def checked_artifacts():
    try:
        if not certified_pins():raise ValueError(UNAVAILABLE)
        fixed._private_dir(INSTALL)
        if fixed._read(INSTALL/'receipt.json',mode=0o600,cap=2048)!=receipt():raise ValueError(UNAVAILABLE)
        fixed._read(INSTALL/'SDK-NOTICE.txt',expected=fixed.NOTICE,mode=0o400,cap=4096)
        for name in PINS:
            for folder in (INSTALL/name).parents:
                if folder==INSTALL:break
                fixed._private_dir(folder)
        return {name:fixed._read(INSTALL/name,digest,mode=fixed._mode(name)) for name,digest in PINS.items()}
    except (OSError,ValueError) as exc:raise ValueError(UNAVAILABLE) from exc


def require_enabled():
    if (sys.platform!='darwin' or os.uname().machine!='arm64' or os.environ.get(ENABLE)!='1'
        or not fixed.SANDBOX.is_file() or not certified_pins()):raise ValueError(UNAVAILABLE)


def available():
    try:require_enabled();checked_artifacts();return True
    except ValueError:return False


def worker(input_data,root,step):
    step=checked_step(step);require_enabled();payload=checked_artifacts()
    with tempfile.TemporaryDirectory(prefix='.fixed-vst3-parameter-worker-',dir=root) as d:
        stage=Path(d).resolve()
        for name,raw in payload.items():fixed._write(stage/name,raw,fixed._mode(name))
        for name,digest in PINS.items():fixed._read(stage/name,digest,mode=fixed._mode(name))
        mode='copy-step';timeout=3
        if (os.environ.get('CUT_STUDIO_QA_DISPOSABLE_VST3_PARAMETER')=='1' and os.environ.get('CUT_STUDIO_QA_LOOPBACK_ONLY')=='1'
            and ROOT.is_relative_to(Path('/private/tmp'))):
            failure=os.environ.get('CUT_STUDIO_QA_VST3_PARAMETER_FAILURE','')
            if failure=='exit':mode='copy-step-fail'
            elif failure=='timeout':mode='copy-step-timeout';timeout=1
        try:
            done=subprocess.run([str(fixed.SANDBOX),'-p',fixed._profile(stage),str(stage/'HostProof'),mode,str(step)],
                cwd=stage,env={'PATH':'/usr/bin:/bin','LC_ALL':'C','HOME':str(stage)},
                input=input_data,capture_output=True,timeout=timeout,check=False)
        except (OSError,subprocess.TimeoutExpired) as exc:raise ValueError(FAILED) from exc
        if done.returncode or done.stderr or len(done.stdout)!=8+FRAMES*8 or done.stdout[:8]!=state(step):
            raise ValueError(FAILED)
        return done.stdout[8:]


def recipe(source,input_sha,output_sha,step):
    step=checked_step(step)
    if not certified_pins():raise ValueError(UNAVAILABLE)
    return {'schema':SCHEMA,'sourceId':source['id'],'frames':FRAMES,'sampleRate':48000,'channels':2,
            'inputPcmSha256':input_sha,'outputPcmSha256':output_sha,'stateHex':state(step).hex(),
            'parameterId':0x01020304,'stepIndex':step,'discreteSteps':3,
            'hostSha256':PINS['HostProof'],'pluginSha256':PINS['GainProof.vst3/Contents/MacOS/GainProof'],
            'headerSha256':fixed.HEADER}


def derive(source,path,dest,root,step,*,previous=None):
    step=checked_step(step)
    if not fixed._eligible(source):raise ValueError(INPUT)
    if not fixed.LOCK.acquire(blocking=False):raise ValueError(FAILED)
    try:
        require_enabled();checked_artifacts()
        before=fixed._sig(path.stat(follow_symlinks=False));pcm=fixed._pcm(path,16)
        original_digest=fixed.sha(pcm)
        if previous is not None:
            prior,prior_path=previous;prior_pcm=fixed._pcm(prior_path,24)
            if prior.get('fixedVst3Gain')!=recipe(source,original_digest,fixed.sha(prior_pcm),step):
                raise ValueError(FAILED)
        samples=struct.unpack('<'+'h'*(FRAMES*2),pcm)
        input_data=struct.pack('<'+'f'*(FRAMES*2),*(s/32768 for s in samples))
        processed=worker(input_data,root,step)
        values=struct.unpack('<'+'f'*(FRAMES*2),processed);out=bytearray()
        for value,original in zip(values,samples):
            # Exact dyadic gain from the separate actual VST3 queue worker.
            if value!=original*(step+1)/131072:raise ValueError(FAILED)
            out.extend(round(value*8388608).to_bytes(3,'little',signed=True))
        if fixed._sig(path.stat(follow_symlinks=False))!=before or fixed._pcm(path,16)!=pcm:raise ValueError(FAILED)
        with wave.open(str(dest),'wb') as w:
            w.setnchannels(2);w.setsampwidth(3);w.setframerate(48000);w.writeframes(out)
        if fixed._pcm(dest,24)!=out:raise ValueError(FAILED)
        return recipe(source,original_digest,fixed.sha(out),step)
    finally:fixed.LOCK.release()
