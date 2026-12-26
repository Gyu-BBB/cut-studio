"""Explicit bounded extended app-owned VST3 gain; never the legacy 24k path.

The trusted selectable worker, artifacts, state and opt-in remain in the
unchanged legacy module. Only this extension uses scoped retention.
"""
import io
import json
from pathlib import Path
import struct
import time
import wave

import fixed_vst3_local as fixed
import fixed_vst3_parameter_local as legacy
import vst3_copy_publish as publication

FRAMES=legacy.FRAMES
MAX_FRAMES=192000
MAX_CALLS=8
MAX_WALL=32
MAX_TRANSACTION_WALL=70
MAX_WAV=MAX_FRAMES*6+65536
SEGMENTED_SCHEMA='cut-studio.fixed-vst3-parameter-gain-segmented-copy.v2'
UNAVAILABLE=legacy.UNAVAILABLE
FAILED=legacy.FAILED
INPUT='등록된 48 kHz 스테레오 PCM16 WAV 1~192,000프레임(정확히 24,000프레임 제외) 원본만 지원해요.'
PINS=legacy.PINS
worker=legacy.worker
checked_step=legacy.checked_step
state=legacy.state
require_enabled=legacy.require_enabled
checked_artifacts=legacy.checked_artifacts
available=legacy.available
certified_pins=legacy.certified_pins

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
    frames=frame_count(proof['frames'])
    if frames==FRAMES:raise ValueError(INPUT)
    return frames


def schema_for_frames(frames):
    if frame_count(frames)==FRAMES:raise ValueError(INPUT)
    return SEGMENTED_SCHEMA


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
    result.update(workerFrames=FRAMES,workerCalls=calls,paddedFrames=padding)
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
