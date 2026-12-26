"""Separate optional app-owned discrete VST3 parameter WAV copy.

New candidate worker cannot run or register until a real isolated build/proof
has produced and independently pinned all four exact artifacts. Never loads
a vendor path, changes original files, or changes the previous fixed worker.
"""
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import wave

import fixed_vst3_local as fixed
import vst3_copy_publish as publication

ROOT=Path(__file__).resolve().parent
INSTALL=ROOT/'.fixed-vst3-parameter-copy-v1'
ENABLE='CUT_STUDIO_FIXED_VST3_PARAMETER_ENABLE'
FRAMES=fixed.FRAMES
MAX_FRAMES=192000
MAX_CALLS=8
MAX_WALL=32
MAX_TRANSACTION_WALL=70
MAX_WAV=MAX_FRAMES*6+65536
SCHEMA='cut-studio.fixed-vst3-parameter-gain-copy.v1'
SEGMENTED_SCHEMA='cut-studio.fixed-vst3-parameter-gain-segmented-copy.v2'
UNAVAILABLE='선택형 VST3 시험 작업기가 아직 인증 또는 준비되지 않았어요.'
FAILED='선택형 VST3 작업기 검증에 실패했어요. 원본과 프로젝트를 변경하지 않았어요.'
INPUT='등록된 48 kHz 스테레오 PCM16 WAV 1~192,000프레임 원본만 지원해요.'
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


def frame_count(frames):
    if type(frames) is not int or not 1<=frames<=MAX_FRAMES:raise ValueError(INPUT)
    return frames


def source_frames(source):
    if (type(source) is not dict or source.get('type')!='audio' or type(source.get('id')) is not str or not source['id']
        or not str(source.get('filename','')).endswith('.wav')
        or any(k in source for k in ('fixedVst3Gain','appleEq','appleHighpass','appleDynamics'))):
        raise ValueError(INPUT)
    proof=source.get('appleEqPcmSource')
    if type(proof) is not dict or set(proof)!={'bits','frames'} or type(proof['bits']) is not int or proof['bits']!=16:
        raise ValueError(INPUT)
    return frame_count(proof['frames'])


def schema_for_frames(frames):
    return SCHEMA if frame_count(frames)==FRAMES else SEGMENTED_SCHEMA


def pcm_bytes(raw,bits,frames):
    frames=frame_count(frames)
    if type(bits) is not int or bits not in (16,24) or type(raw) is not bytes or not 0<len(raw)<=frames*(bits//8)*2+65536:
        raise ValueError(INPUT)
    try:
        with wave.open(io.BytesIO(raw),'rb') as w:
            if (w.getnchannels(),w.getframerate(),w.getsampwidth(),w.getnframes(),w.getcomptype())!=(2,48000,bits//8,frames,'NONE'):
                raise ValueError(INPUT)
            data=w.readframes(frames)
            if len(data)!=frames*2*(bits//8):raise ValueError(INPUT)
        return data
    except (OSError,EOFError,wave.Error,ValueError) as e:raise ValueError(INPUT) from e


def pcm(path,bits,frames):
    frames=frame_count(frames)
    if type(bits) is not int or bits not in (16,24) or Path(path).suffix.lower()!='.wav':raise ValueError(INPUT)
    try:return pcm_bytes(fixed._read(path,cap=frames*(bits//8)*2+65536),bits,frames)
    except (OSError,ValueError) as e:raise ValueError(INPUT) from e


def wav_bytes(out,frames):
    frames=frame_count(frames)
    if type(out) is not bytes or len(out)!=frames*6:raise ValueError(FAILED)
    payload=io.BytesIO()
    with wave.open(payload,'wb') as w:
        w.setnchannels(2);w.setsampwidth(3);w.setframerate(48000);w.writeframes(out)
    return payload.getvalue()


def captured_registration(stage,asset_id,asset,recipe):
    # Capture the exact registered WAV/metadata as stable bytes. Never link
    # stage names into the asset registry. Canonical WAV and exact PCM digest.
    frames=frame_count(recipe['frames'])
    wav=publication.capture(stage/(asset_id+'.wav'),MAX_WAV)
    data=pcm_bytes(wav,24,frames)
    if wav!=wav_bytes(data,frames) or fixed.sha(data)!=recipe['outputPcmSha256']:raise ValueError(FAILED)
    metadata=json.loads(publication.capture(stage/(asset_id+'.json'),publication.MAX_META).decode('utf-8'),object_pairs_hook=publication.unique)
    if (type(metadata) is not dict or metadata.get('id')!=asset_id or metadata.get('filename')!=asset_id+'.wav'
        or any(k in metadata for k in ('fixedVst3Gain','previewFilename','previewUrl','proxyFilename','proxyUrl'))
        or {k:v for k,v in metadata.items() if k!='filename'}!=asset):
        raise ValueError(FAILED)
    metadata['fixedVst3Gain']=recipe
    return wav,publication.metadata_bytes(metadata,asset_id)


def plan(frames):
    frames=frame_count(frames)
    calls=(frames+FRAMES-1)//FRAMES
    if not 1<=calls<=MAX_CALLS:raise ValueError(INPUT)
    return calls,calls*FRAMES-frames


def recipe(source,input_sha,output_sha,step):
    step=checked_step(step);frames=source_frames(source);calls,padding=plan(frames)
    if not certified_pins():raise ValueError(UNAVAILABLE)
    result={'schema':schema_for_frames(frames),'sourceId':source['id'],'frames':frames,'sampleRate':48000,'channels':2,
            'inputPcmSha256':input_sha,'outputPcmSha256':output_sha,'stateHex':state(step).hex(),
            'parameterId':0x01020304,'stepIndex':step,'discreteSteps':3,
            'hostSha256':PINS['HostProof'],'pluginSha256':PINS['GainProof.vst3/Contents/MacOS/GainProof'],
            'headerSha256':fixed.HEADER}
    # Exact old one-block recipe remains byte-for-byte compatible. New
    # receipt explicitly names segmented stateless processing/padding.
    if frames!=FRAMES:result.update(workerFrames=FRAMES,workerCalls=calls,paddedFrames=padding)
    return result


def verify_inputs(source,path,expected,previous=None):
    frames=source_frames(source);step=checked_step(expected['stepIndex'])
    raw=pcm(path,16,frames)
    if expected!=recipe(source,fixed.sha(raw),expected['outputPcmSha256'],step):raise ValueError(FAILED)
    if previous is not None:
        prior,prior_path=previous;previous_pcm=pcm(prior_path,24,frames)
        if prior.get('fixedVst3Gain')!=expected or fixed.sha(previous_pcm)!=expected['outputPcmSha256']:
            raise ValueError(FAILED)


def process_pcm(raw,frames,root,step,deadline):
    # Only exact repo-authored memoryless gain may be segmented. The pinned
    # host selects the same discrete state at the start of each run and
    # validates its readback. Never reuse this for stateful/vendor effects.
    calls,padding=plan(frames)
    if len(raw)!=frames*4:raise ValueError(INPUT)
    out=bytearray()
    for i in range(calls):
        # Leave a full three-second existing worker timeout plus bounded
        # preparation headroom. No retry, whole-operation deadline checks.
        if deadline-time.monotonic()<4:raise ValueError(FAILED)
        block=raw[i*FRAMES*4:(i+1)*FRAMES*4];actual=len(block)//4
        if not 1<=actual<=FRAMES:raise ValueError(FAILED)
        block+=b'\0'*(FRAMES-actual)*4
        samples=struct.unpack('<'+'h'*(FRAMES*2),block)
        input_data=struct.pack('<'+'f'*(FRAMES*2),*(s/32768 for s in samples))
        processed=worker(input_data,root,step)
        if type(processed) is not bytes or len(processed)!=FRAMES*8:raise ValueError(FAILED)
        values=struct.unpack('<'+'f'*(FRAMES*2),processed)
        for j,(value,original) in enumerate(zip(values,samples)):
            # Exact dyadic gain including every padded sample; only after
            # verification may the artificial terminal silence be trimmed.
            if value!=original*(step+1)/131072:raise ValueError(FAILED)
            if j<actual*2:out.extend(round(value*8388608).to_bytes(3,'little',signed=True))
        if time.monotonic()>=deadline:raise ValueError(FAILED)
    if len(out)!=frames*6 or padding!=calls*FRAMES-frames:raise ValueError(FAILED)
    return bytes(out)


def write_verified(dest,out,frames,deadline):
    def check():
        if time.monotonic()>=deadline:raise ValueError(FAILED)
    publication.stage_write(dest,wav_bytes(out,frames),check)


def derive(source,path,dest,root,step,*,previous=None,expected_input_sha=None,expected_previous_sha=None):
    step=checked_step(step);frames=source_frames(source)
    if Path(dest).exists() or Path(dest).is_symlink():raise ValueError(FAILED)
    if not fixed.LOCK.acquire(blocking=False):raise ValueError(FAILED)
    try:
        deadline=time.monotonic()+MAX_WALL
        require_enabled();checked_artifacts()
        before=fixed._sig(path.stat(follow_symlinks=False));raw=pcm(path,16,frames)
        original_digest=fixed.sha(raw);prior_digest=None;prior_before=None
        if expected_input_sha is not None and original_digest!=expected_input_sha:raise ValueError(FAILED)
        if expected_previous_sha is not None and previous is None:raise ValueError(FAILED)
        if previous is not None:
            prior,prior_path=previous;prior_before=fixed._sig(prior_path.stat(follow_symlinks=False))
            prior_pcm=pcm(prior_path,24,frames);prior_digest=fixed.sha(prior_pcm)
            if expected_previous_sha is not None and prior_digest!=expected_previous_sha:raise ValueError(FAILED)
            if prior.get('fixedVst3Gain')!=recipe(source,original_digest,prior_digest,step):raise ValueError(FAILED)
        out=process_pcm(raw,frames,root,step,deadline);output_digest=fixed.sha(out)
        if prior_digest is not None and prior_digest!=output_digest:raise ValueError(FAILED)
        result=recipe(source,original_digest,output_digest,step)
        if fixed._sig(path.stat(follow_symlinks=False))!=before or pcm(path,16,frames)!=raw:raise ValueError(FAILED)
        if previous is not None and (fixed._sig(prior_path.stat(follow_symlinks=False))!=prior_before or fixed.sha(pcm(prior_path,24,frames))!=prior_digest):raise ValueError(FAILED)
        require_enabled();checked_artifacts()
        if time.monotonic()>=deadline:raise ValueError(FAILED)
        write_verified(dest,out,frames,deadline)
        return result
    finally:fixed.LOCK.release()
