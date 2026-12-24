"""Opt-in final assembly candidate for complete QA03 checkpoints.

Only fixed certified neutral scope. Stream-copy video, one continuous AAC
encode, no 50-source media staging, no product route or publish. Actual
long media execution, native continuous reference parity, and comprehensive
18,000 decoded-frame observation extraction remain unverified.
"""
from dataclasses import dataclass
import hashlib
import math
import os
from pathlib import Path
import stat
import struct
import sys
import tempfile

from mask_extent_store import decode
from qa import long_chunk_plan as q
from qa import long_chunk_store as storage
from qa import long_chunk_worker as worker
from qa import long_final_guard as longguard
import chunk_export_resource_guard as short

MODE='CUT_STUDIO_QA_LONG_FINAL'
STAGE='qa03-long-final-v1'
ERROR='QA03_LONG_FINAL_REFUSED'
SOURCE_SAMPLES=q.SOURCE_SECONDS*q.SAMPLE_RATE
SOURCE_PCM_BYTES=SOURCE_SAMPLES*2*4
PCM='continuous.f32'
AUDIO='audio.m4a'
FINAL='final.mp4'
MANIFEST='concat.ffconcat'


def need(ok,code=ERROR):
    if not ok:raise ValueError(code)


def enabled():
    worker._enabled()
    need(sys.platform=='darwin' and os.environ.get(MODE)=='1','QA03_FINAL_DISABLED')


@dataclass(frozen=True)
class Assembly:
    binding: str
    state_sha256: str
    executor_sha256: str
    ledger: q.Ledger

    def manifest(self):
        need(self.ledger.complete)
        # All names from fixed checkpoint root and numeric order. No caller
        # path interpolated. safe=0 is needed solely for these relative parent
        # paths; nested MOV references explicitly disabled by concat options.
        lines=['ffconcat version 1.0']
        for i in range(q.SEGMENT_COUNT):
            lines+=["file '../"+storage.ROOT+f"/part{i:03d}.mp4'",
                    'option enable_drefs 0','option use_absolute_path 0','duration 1.000000']
        raw=('\n'.join(lines)+'\n').encode()
        need(len(raw)<=longguard.MANIFEST_CAP)
        return raw


def _implementation():
    return q.digest(q.canonical({'profile':'qa03-long-final-v1',
             'workerCode':q.digest(Path(__file__).read_bytes()),
             'gateCode':q.digest(Path(longguard.__file__).read_bytes())}))


def assembly_plan(p,ledger,expected_state_sha256):
    q.validate(p,ledger)
    need(ledger.complete and q.matches(q.SHA,expected_state_sha256)
         and q.digest(q.encode(p,ledger))==expected_state_sha256,'QA03_FINAL_STATE_CHANGED')
    return Assembly(p.binding,expected_state_sha256,_implementation(),ledger)


@dataclass(frozen=True)
class AudioSpan:
    index: int
    source_sha256: str
    metadata_sha256: str
    start_sample: int
    samples: int
    pcm_sha256: str


@dataclass(frozen=True)
class AudioPiece:
    span: AudioSpan
    body: bytes


def checked_span(p,span,index):
    need(type(span) is AudioSpan and type(span.index) is int and span.index==index
         and 0<=index<q.SOURCE_COUNT)
    source=p.sources[index]
    need(span.source_sha256==source.body_sha256 and span.metadata_sha256==source.metadata_sha256
         and type(span.start_sample) is int and span.start_sample==index*SOURCE_SAMPLES
         and type(span.samples) is int and span.samples==SOURCE_SAMPLES
         and q.matches(q.SHA,span.pcm_sha256),'QA03_AUDIO_SPAN_CHANGED')


def check_piece(p,piece,index):
    need(type(piece) is AudioPiece)
    checked_span(p,piece.span,index)
    need(type(piece.body) is bytes and len(piece.body)==SOURCE_PCM_BYTES
         and q.digest(piece.body)==piece.span.pcm_sha256,'QA03_AUDIO_PCM_CHANGED')


def audio_receipt(p,assembly,spans,pcm_sha256):
    need(type(assembly) is Assembly and assembly_plan(p,assembly.ledger,assembly.state_sha256)==assembly
         and type(spans) in (list,tuple)
         and len(spans)==q.SOURCE_COUNT and q.matches(q.SHA,pcm_sha256))
    for i,s in enumerate(spans):checked_span(p,s,i)
    return {'binding':p.binding,'stateSha256':assembly.state_sha256,
            'executorSha256':assembly.executor_sha256,'samples':q.TOTAL_SAMPLES,'bytes':longguard.PCM_BYTES,'pcmSha256':pcm_sha256,
            'spans':[[s.index,s.source_sha256,s.metadata_sha256,s.start_sample,s.samples,s.pcm_sha256]
                     for s in spans],'nativeContinuousParityVerified':False}


def source_pcm_command(path):
    # Same per-source audio normalization as bounded_cut_mix.graph_filters.
    # Packed f32 intermediate is lossless relative to a float negotiation,
    # but equality with the native all-source mix is an unverified hypothesis.
    filt=('atrim=duration=12.000000,asetpts=PTS-STARTPTS,'
          'aformat=sample_rates=48000:channel_layouts=stereo,apad,'
          'atrim=end_sample=576000,asetpts=N/SR/TB')
    return [worker.FF,'-xerror','-v','error','-nostdin','-filter_threads','1','-filter_complex_threads','1',
            '-threads','1',*worker.DEMUX,'-i',str(path),'-map','0:a:0','-vn','-af',filt,
            '-c:a','pcm_f32le','-f','f32le','pipe:1']


def continuous_aac_command(stage):
    # One exact whole-program limiter/mix/encoder, not a per-source AAC
    # concatenation (which would introduce encoder priming at each boundary).
    mix='[0:a][1:a]amix=inputs=2:duration=first:normalize=0,alimiter=limit=.97:latency=1[outa]'
    return [worker.FF,'-xerror','-v','error','-nostdin','-filter_threads','1','-filter_complex_threads','1',
            '-f','lavfi','-i','anullsrc=r=48000:cl=stereo:d=600',
            '-protocol_whitelist','file','-f','f32le','-ar','48000','-ac','2','-i',str(stage/PCM),
            '-filter_complex',mix,'-map','[outa]','-t','600','-c:a','aac','-b:a','192k',
            '-movflags','+faststart','-fs',str(longguard.AAC_CAP),'-n',str(stage/AUDIO)]


def mux_command(stage):
    return [worker.FF,'-xerror','-v','error','-nostdin','-protocol_whitelist','file',
            '-f','concat','-safe','0','-i',str(stage/MANIFEST),
            *worker.DEMUX,'-i',str(stage/AUDIO),'-map','0:v:0','-map','1:a:0',
            '-c','copy','-tag:v','hvc1','-movflags','+faststart',
            '-fs',str(q.MAX_TOTAL_BYTES),'-n',str(stage/FINAL)]


def pcm_digest_command(path):
    return [worker.FF,'-xerror','-v','error','-nostdin','-threads','1',*worker.DEMUX,
            '-i',str(path),'-map','0:a:0','-vn','-ac','2','-ar','48000','-c:a','pcm_s16le','-f','s16le','pipe:1']


def prepare_audio_piece(store,assembly,index):
    """One source only. Return bounded PCM bytes; no durable audio append.
    Actual media execution is explicit and still requires quiet-window proof."""
    enabled();need(type(store) is storage.Store and store.anchor==assembly.state_sha256
                   and store.plan.binding==assembly.binding and store._state()==assembly.ledger)
    need(type(index) is int and 0<=index<q.SOURCE_COUNT)
    p=store.plan
    with tempfile.TemporaryDirectory(prefix='qa03-long-audio-source-',dir=store.parent) as temp:
        stage=Path(temp)
        short.enforce(short.sample(stage),True)
        need(worker._config(stage)==p.config_sha256,'QA03_CONFIG_CHANGED')
        source=worker._bound_source(store,index*q.SOURCE_SECONDS)
        worker._stage_write(stage,'source.mp4',source.body)
        worker._verify_source(worker._probe(stage,'source.mp4',source=True))
        body=short.checked_run(source_pcm_command(stage/'source.mp4'),stage,30,SOURCE_PCM_BYTES)
        need(type(body) is bytes and len(body)==SOURCE_PCM_BYTES,'QA03_AUDIO_PCM_CHANGED')
        need(all(math.isfinite(v[0]) for v in struct.iter_unpack('<f',body)),'QA03_AUDIO_PCM_CHANGED')
        need(worker._stage_read(stage,'source.mp4',q.MAX_SOURCE_BYTES)==source.body
             and worker._bound_source(store,index*q.SOURCE_SECONDS)==source,'QA03_SOURCE_CHANGED')
        need(store._state()==assembly.ledger,'QA03_FINAL_STATE_CHANGED')
        span=AudioSpan(index,source.body_sha256,source.metadata_sha256,index*SOURCE_SAMPLES,
                       SOURCE_SAMPLES,q.digest(body))
        checked_span(p,span,index)
        return AudioPiece(span,body)


def _hash_file(stage,name,cap,*,private=False):
    need(name in longguard.FILE_CAPS)
    fd=storage._open_dir(stage)
    try:
        raw=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
        with os.fdopen(raw,'rb') as stream:
            before=os.fstat(stream.fileno())
            need(stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid() and before.st_nlink==1
                 and not before.st_mode&0o022 and 0<before.st_size<=cap)
            if private:
                os.fchmod(stream.fileno(),0o600);before=os.fstat(stream.fileno())
            h=hashlib.sha256();count=0
            while block:=stream.read(1024*1024):
                h.update(block);count+=len(block);need(count<=cap)
            need(count==before.st_size and storage._signature(before)==storage._signature(os.fstat(stream.fileno()))
                 ==storage._signature(os.stat(name,dir_fd=fd,follow_symlinks=False)))
            return count,h.hexdigest()
    finally:os.close(fd)


def _write_small(stage,name,body,cap):
    need(name in (MANIFEST,'audio-receipt.json') and type(body) is bytes and 0<len(body)<=cap)
    fd=storage._open_dir(stage)
    try:
        raw=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
        with os.fdopen(raw,'wb') as f:f.write(body);f.flush();os.fsync(f.fileno())
        os.fsync(fd)
    finally:os.close(fd)


def _stage(store):
    stage=store.parent/STAGE
    store._unchanged()
    a=stage.lstat();storage._directory(a)
    return stage


def create_stage(store,expected_state_sha256):
    """Fixed sibling stage only after complete verified sealed ledger.
    Exclusive creation. No cleanup/retry of an interrupted stage here."""
    enabled();need(type(store) is storage.Store and store.anchor==expected_state_sha256)
    store._unchanged()
    assembly_plan(store.plan,store._state(),expected_state_sha256)
    os.mkdir(STAGE,0o700,dir_fd=store.parent_fd);os.fsync(store.parent_fd)
    stage=_stage(store);longguard.check(stage,True)
    ledger,pending=store.snapshot()
    need(not pending)
    assembly=assembly_plan(store.plan,ledger,expected_state_sha256)
    _write_small(stage,MANIFEST,assembly.manifest(),longguard.MANIFEST_CAP)
    return assembly


def _manifest_matches(stage,assembly):
    size,sha=_hash_file(stage,MANIFEST,longguard.MANIFEST_CAP)
    body=assembly.manifest()
    need(size==len(body) and sha==q.digest(body),'QA03_CONCAT_MANIFEST_CHANGED')


def build_continuous_pcm(store,assembly):
    """One explicit audio preparation attempt, one source intermediate at a
    time. No partial audio resume yet: interruption preserves stage and no
    later AAC/mux is accepted without complete audio-receipt.json."""
    enabled();stage=_stage(store)
    longguard.check(stage,True)
    need(store.anchor==assembly.state_sha256 and store.snapshot()==(assembly.ledger,frozenset()))
    _manifest_matches(stage,assembly)
    need(set(longguard.inventory(stage))=={MANIFEST},'QA03_AUDIO_ALREADY_ATTEMPTED')
    fd=storage._open_dir(stage)
    h=hashlib.sha256();spans=[]
    try:
        raw=os.open(PCM,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
        with os.fdopen(raw,'wb') as stream:
            for i in range(q.SOURCE_COUNT):
                longguard.check(stage,True)
                piece=prepare_audio_piece(store,assembly,i)
                check_piece(store.plan,piece,i)
                need(stream.tell()==piece.span.start_sample*8)
                stream.write(piece.body);stream.flush()
                h.update(piece.body);spans.append(piece.span)
                longguard.check(stage,True)
            need(stream.tell()==longguard.PCM_BYTES)
            os.fsync(stream.fileno())
        os.fsync(fd)
    finally:os.close(fd)
    receipt=audio_receipt(store.plan,assembly,spans,h.hexdigest())
    need(_hash_file(stage,PCM,longguard.PCM_BYTES)==(longguard.PCM_BYTES,h.hexdigest()))
    need(store.snapshot()==(assembly.ledger,frozenset()),'QA03_FINAL_STATE_CHANGED')
    _write_small(stage,'audio-receipt.json',q.canonical(receipt),longguard.RECEIPT_CAP)
    return {'receipt':receipt,'receiptSha256':q.digest(q.canonical(receipt))}


def _verify_pcm_spans(stage,spans,full_sha):
    fd=storage._open_dir(stage)
    try:
        raw=os.open(PCM,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
        with os.fdopen(raw,'rb') as stream:
            before=os.fstat(stream.fileno())
            need(stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid()
                 and before.st_nlink==1 and stat.S_IMODE(before.st_mode)==0o600
                 and before.st_size==longguard.PCM_BYTES)
            h=hashlib.sha256()
            for span in spans:
                # one bounded source-sized buffer, never whole raw stream in RAM
                body=stream.read(SOURCE_PCM_BYTES)
                need(len(body)==SOURCE_PCM_BYTES and q.digest(body)==span.pcm_sha256,
                     'QA03_AUDIO_PCM_CHANGED')
                h.update(body)
            need(not stream.read(1) and h.hexdigest()==full_sha
                 and storage._signature(before)==storage._signature(os.fstat(stream.fileno()))
                 ==storage._signature(os.stat(PCM,dir_fd=fd,follow_symlinks=False)),'QA03_AUDIO_PCM_CHANGED')
    finally:os.close(fd)


def _checked_audio_receipt(store,assembly,stage,expected_receipt_sha256):
    fd=storage._open_dir(stage)
    try:
        from mask_extent_store import _read
        raw=_read(fd,'audio-receipt.json',longguard.RECEIPT_CAP,True)
    finally:os.close(fd)
    need(q.matches(q.SHA,expected_receipt_sha256) and q.digest(raw)==expected_receipt_sha256,
         'QA03_AUDIO_RECEIPT_CHANGED')
    r=decode(raw);q.exact(r,('binding','stateSha256','executorSha256','samples','bytes','pcmSha256','spans','nativeContinuousParityVerified'))
    need(q.canonical(r)==raw and type(r['spans']) is list and len(r['spans'])==q.SOURCE_COUNT)
    spans=[]
    for row in r['spans']:
        need(type(row) is list and len(row)==6)
        spans.append(AudioSpan(*row))
    need(r==audio_receipt(store.plan,assembly,spans,r['pcmSha256']),'QA03_AUDIO_PCM_CHANGED')
    _verify_pcm_spans(stage,spans,r['pcmSha256'])
    return r


def _probe_streams(stage,name):
    args=[worker.FP,'-v','error',*worker.DEMUX,'-threads','1','-show_streams',
          '-show_data_hash','sha256','-of','json',str(stage/name)]
    body=longguard.checked_run(args,stage,30,2*1024**2)
    result=decode(body)
    need(type(result) is dict and type(result.get('streams')) is list)
    return result['streams']


def _audio_stream(stream):
    need(type(stream) is dict and stream.get('codec_type')=='audio'
         and stream.get('codec_name')=='aac' and stream.get('profile')=='LC'
         and stream.get('sample_rate')=='48000' and stream.get('channel_layout')=='stereo'
         and stream.get('channels')==2 and stream.get('time_base')=='1/48000'
         and type(stream.get('start_pts')) is int and stream['start_pts']==0
         and stream.get('duration_ts')==q.TOTAL_SAMPLES)


def _pcm_digest(stage,name):
    count,digest=longguard.checked_run(pcm_digest_command(stage/name),stage,6*60,
                                     longguard.PCM_DECODE_CAP,digest_stdout=True)
    need(type(count) is int and count%4==0 and q.TOTAL_SAMPLES<=count//4<=q.TOTAL_SAMPLES+1024
         and q.matches(q.SHA,digest),'QA03_AUDIO_MISMATCH')
    return count//4,digest


def _recheck_sources(store,assembly,stage):
    need(assembly_plan(store.plan,store._state(),assembly.state_sha256)==assembly,'QA03_FINAL_STATE_CHANGED')
    # Same fixed worker/toolchain fingerprint as the source plan; no large
    # final stage passed into the short guard's version checks.
    with tempfile.TemporaryDirectory(prefix='qa03-long-final-config-',dir=store.parent) as temp:
        need(worker._config(Path(temp))==store.plan.config_sha256,'QA03_CONFIG_CHANGED')
    # Re-read one source at a time to reject stale saved/project media, never
    # stage all fifty. The short guard remains unchanged inside its worker.
    for i in range(q.SOURCE_COUNT):
        longguard.check(stage,True)
        worker._bound_source(store,i*q.SOURCE_SECONDS)


def mux_candidate(store,assembly,expected_audio_receipt_sha256):
    """Continuous AAC + stream-copy candidate only, still requires independent
    native PCM reference and comprehensive final decoded video observations."""
    enabled();stage=_stage(store)
    longguard.check(stage,True)
    need(set(longguard.inventory(stage))=={MANIFEST,PCM,'audio-receipt.json'},'QA03_FINAL_ALREADY_ATTEMPTED')
    need(store.anchor==assembly.state_sha256 and store.snapshot()==(assembly.ledger,frozenset()))
    _manifest_matches(stage,assembly)
    receipt=_checked_audio_receipt(store,assembly,stage,expected_audio_receipt_sha256)
    _recheck_sources(store,assembly,stage)
    need(not (stage/AUDIO).exists() and not (stage/FINAL).exists(),'QA03_FINAL_ALREADY_ATTEMPTED')
    longguard.checked_run(continuous_aac_command(stage),stage,6*60,128*1024)
    audio_id=_hash_file(stage,AUDIO,longguard.AAC_CAP,private=True)
    audio=_probe_streams(stage,AUDIO)
    need(len(audio)==1);_audio_stream(audio[0]);reference_count,reference_digest=_pcm_digest(stage,AUDIO)
    # Recheck the exact complete certified part inventory before passing the
    # fixed concat manifest to ffmpeg. No part is staged or re-encoded.
    longguard.check(stage,True)
    need(store.snapshot()==(assembly.ledger,frozenset()));_manifest_matches(stage,assembly)
    longguard.checked_run(mux_command(stage),stage,6*60,128*1024)
    size,sha=_hash_file(stage,FINAL,q.MAX_TOTAL_BYTES,private=True)
    streams=_probe_streams(stage,FINAL)
    need(len(streams)==2 and streams[0].get('codec_type')=='video'
         and q.signature(streams[0])==assembly.ledger.records[0].stream
         and str(streams[0].get('nb_frames'))==str(q.TOTAL_FRAMES))
    _audio_stream(streams[1])
    final_count,final_digest=_pcm_digest(stage,FINAL)
    need((final_count,final_digest)==(reference_count,reference_digest),'QA03_AUDIO_MISMATCH')
    need(_hash_file(stage,AUDIO,longguard.AAC_CAP)==audio_id
         and _hash_file(stage,FINAL,q.MAX_TOTAL_BYTES)==(size,sha)
         and _checked_audio_receipt(store,assembly,stage,expected_audio_receipt_sha256)==receipt
         and store.snapshot()==(assembly.ledger,frozenset()))
    _recheck_sources(store,assembly,stage)
    _manifest_matches(stage,assembly)
    return {'binding':assembly.binding,'stateSha256':assembly.state_sha256,'executorSha256':assembly.executor_sha256,'size':size,'sha256':sha,
            'declaredVideoFrames':q.TOTAL_FRAMES,'declaredAudioSamples':q.TOTAL_SAMPLES,
            'decodedAudioSamples':final_count,'outputPcmSha256':final_digest,
            'streamCopyAudioMatchedOwnContinuousAAC':True,
            'nativeContinuousParityVerified':False,'allVideoWindowsVerified':False,'finalAccepted':False}


@dataclass(frozen=True)
class NativeReferenceObservation:
    # A typed explicit caller-supplied independent-native observation. This
    # prevents treating the candidate's own AAC receipt as a reference but
    # cannot attest how a caller actually produced the observations.
    binding: str
    project_revision: str
    state_sha256: str
    kind: str
    decoded_samples: int
    pcm_sha256: str


def validate_final_candidate(p,assembly,candidate,native_reference,independent_summary,windows):
    """Strict supplied-observation acceptance contract only. A future trusted
    verifier independently decodes all actual final windows, counts all frames/
    packets, confirms final bytes and compares against actual native continuous
    reference PCM. The mux candidate's own AAC hash is not that reference."""
    need(type(native_reference) is NativeReferenceObservation
         and native_reference.kind=='independent-native-continuous-output'
         and native_reference.binding==p.binding and native_reference.project_revision==p.revision
         and native_reference.state_sha256==assembly.state_sha256
         and type(native_reference.decoded_samples) is int
         and native_reference.decoded_samples==independent_summary['referenceDecodedAudioSamples']
         and q.matches(q.SHA,native_reference.pcm_sha256)
         and native_reference.pcm_sha256==independent_summary['referencePcmSha256'],
         'QA03_NATIVE_REFERENCE_REQUIRED')
    need(candidate['binding']==p.binding and candidate['stateSha256']==assembly.state_sha256
         and candidate['executorSha256']==assembly.executor_sha256 and candidate['finalAccepted'] is False
         and independent_summary['size']==candidate['size']
         and independent_summary['sha256']==candidate['sha256']
         and independent_summary['outputPcmSha256']==candidate['outputPcmSha256']
         and independent_summary['decodedAudioSamples']==candidate['decodedAudioSamples'])
    return q.validate_final_observations(p,assembly.ledger,independent_summary,windows)
