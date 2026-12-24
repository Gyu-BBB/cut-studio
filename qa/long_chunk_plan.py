"""QA03: exact neutral 50-source checkpoint plan and certificate ledger.

Pure functions only: no media reads, filesystem writes, subprocess, resource
sampling or render submission. The caller must still independently certify the
actual source, bind a trusted saved snapshot, hash actual file bytes, use an
unchanged resource guard, and execute/verify the long export. A ledger is a
bounded description, not authorization and not a completed-media receipt.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import re

from bounded_cut_mix import candidate
from mask_extent_store import decode
from rec709_export import NEUTRAL

PROFILE = 'qa03-neutral-50x12-4k30-1s-v1'
WIDTH, HEIGHT, FPS = 3840, 2160, 30
SOURCE_WIDTH, SOURCE_HEIGHT = 320, 180
SOURCE_COUNT, SOURCE_SECONDS, SEGMENT_SECONDS = 50, 12, 1
SAMPLE_RATE, TICK_RATE = 48000, 15360
FRAME_TICKS = TICK_RATE // FPS
SEGMENT_FRAMES = FPS * SEGMENT_SECONDS
SEGMENT_COUNT = SOURCE_COUNT * SOURCE_SECONDS // SEGMENT_SECONDS
TOTAL_FRAMES = SEGMENT_COUNT * SEGMENT_FRAMES
TOTAL_SAMPLES = SEGMENT_COUNT * SAMPLE_RATE
TOTAL_TICKS = TOTAL_FRAMES * FRAME_TICKS
MAX_SOURCE_BYTES = 8 * 1024**2
MAX_SEGMENT_BYTES = 16 * 1024**2  # same short checkpoint per-file ceiling
MAX_TOTAL_BYTES = 256 * 1024**2   # existing full QA03 output ceiling
MAX_PROJECT_BYTES = 2 * 1024**2
MAX_LEDGER_BYTES = 512 * 1024

ID = re.compile(r'[A-Za-z0-9_-]{1,64}\Z', re.ASCII)
SHA = re.compile(r'[a-f0-9]{64}\Z', re.ASCII)
MD5 = re.compile(r'[a-f0-9]{32}\Z', re.ASCII)
EXTRA = re.compile(r'SHA256:[a-fA-F0-9]{64}\Z', re.ASCII)
COLOR_FIELDS = ('color_range', 'color_space', 'color_transfer',
                'color_primaries', 'chroma_location', 'sample_aspect_ratio')
STREAM_FIELDS = ('codec_name', 'profile', 'width', 'height', 'pix_fmt',
                 *COLOR_FIELDS, 'r_frame_rate', 'avg_frame_rate', 'time_base',
                 'codec_tag_string', 'extradata_hash')
SIGNATURE_EXPECTED = {'codec_name':'hevc','profile':'Main','width':WIDTH,
                      'height':HEIGHT,'pix_fmt':'yuv420p','r_frame_rate':'30/1',
                      'avg_frame_rate':'30/1','time_base':'1/15360',
                      'codec_tag_string':'hvc1'}
ERROR = 'QA03_LONG_PLAN_REFUSED'


def require(ok, code=ERROR):
    if not ok:
        raise ValueError(code)


def exact(obj, fields):
    require(type(obj) is dict and set(obj) == set(fields))


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def matches(regex, value):
    return type(value) is str and regex.fullmatch(value) is not None


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(body):
    return sha256(body).hexdigest()


@dataclass(frozen=True)
class Source:
    asset_id: str
    metadata_sha256: str
    body_sha256: str
    size: int


@dataclass(frozen=True)
class Segment:
    index: int
    source_index: int
    source_id: str
    source_start_frame: int
    project_start_frame: int
    frames: int
    project_start_tick: int
    project_start_sample: int

    @property
    def filename(self):
        return f'part{self.index:03d}.mp4'


@dataclass(frozen=True)
class Plan:
    project_id: str
    revision: str
    config_sha256: str
    sources: tuple
    binding: str

    def segment(self, index):
        require(integer(index, 0, SEGMENT_COUNT-1))
        source, local = divmod(index, SOURCE_SECONDS)
        start = index * SEGMENT_FRAMES
        return Segment(index, source, self.sources[source].asset_id,
                       local * SEGMENT_FRAMES, start, SEGMENT_FRAMES,
                       start * FRAME_TICKS, index * SAMPLE_RATE)


def plan(project_bytes, source_records, config_sha256):
    """Bind only the exact whole benchmark topology; source hashes are supplied
    by the caller after independent file/registration checks, not inferred."""
    require(type(project_bytes) is bytes and 0 < len(project_bytes) <= MAX_PROJECT_BYTES
            and matches(SHA, config_sha256))
    try:
        p = decode(project_bytes)
        require(type(p) is dict and matches(ID, p.get('id')) and
                (p.get('width'), p.get('height'), p.get('fps')) == (WIDTH, HEIGHT, FPS))
        require(all(type(p[k]) is int for k in ('width','height','fps')))
        require(p.get('exportRange') in (None, {}))
        require(type(p['clips']) is list and len(p['clips']) == SOURCE_COUNT
                and type(p['assets']) is list and len(p['assets']) == SOURCE_COUNT
                and type(p['tracks']) is list and 1 <= len(p['tracks']) <= 16)
        for items in (p['clips'], p['assets'], p['tracks']):
            keys = [row['id'] for row in items]
            require(all(matches(ID, v) for v in keys) and len(set(keys)) == len(keys))
        selected = candidate(p)
        require(selected is not None)
        clips, dims = selected
        require(dims == (SOURCE_WIDTH, SOURCE_HEIGHT))
        for i, c in enumerate(clips):
            require(all(type(c[k]) in (int,float) for k in ('start','duration','sourceIn'))
                    and (c['start'], c['duration'], c['sourceIn']) ==
                    (i * SOURCE_SECONDS, SOURCE_SECONDS, 0))
            for k,v in NEUTRAL.items():
                if type(v) in (int,float):require(type(c.get(k)) in (int,float))
                else:require(type(c.get(k)) is type(v))
        require(type(source_records) in (tuple,list) and len(source_records)==SOURCE_COUNT)
        by_id={}
        for row in source_records:
            exact(row, ('assetId','metadataSha256','sourceSha256','size'))
            ident=row['assetId']
            require(matches(ID, ident) and ident not in by_id
                    and matches(SHA,row['metadataSha256']) and matches(SHA,row['sourceSha256'])
                    and integer(row['size'],1,MAX_SOURCE_BYTES))
            by_id[ident]=Source(ident,row['metadataSha256'],row['sourceSha256'],row['size'])
        require(set(by_id)=={c['assetId'] for c in clips})
        sources=tuple(by_id[c['assetId']] for c in clips)
    except (TypeError,KeyError,AttributeError,IndexError,OverflowError,ValueError):
        raise ValueError(ERROR) from None
    revision=digest(project_bytes)
    binding=digest(canonical({'profile':PROFILE,'projectId':p['id'],'revision':revision,
                              'config':config_sha256,'sources':[list((s.asset_id,s.metadata_sha256,s.body_sha256,s.size))
                                                                for s in sources]}))
    return Plan(p['id'],revision,config_sha256,sources,binding)


def signature(stream):
    require(type(stream) is dict and all(type(stream.get(k)) is type(v) and stream.get(k)==v
                                         for k,v in SIGNATURE_EXPECTED.items()))
    require(matches(EXTRA,stream.get('extradata_hash')))
    for k in COLOR_FIELDS:
        v=stream.get(k)
        require(v is None or type(v) is str and 0 < len(v) <= 64 and re.fullmatch(r'[A-Za-z0-9_:/-]+',v))
    require(stream.get('sample_aspect_ratio') == '1:1')
    return tuple(stream.get(k) for k in STREAM_FIELDS)


def observed_video_digest(stream, frames, packets, decoded, start_frame):
    """Validate independently observed one-second packet/frame/hash windows.
    decoded rows must be normalized from decoder frame timestamps (1/30 ticks),
    not inferred from packet sequence. No raw frame or media file is opened here.
    Frame hashes are in display order; packets may be reordered by codec."""
    sig=signature(stream)
    require(integer(start_frame,0,TOTAL_FRAMES-SEGMENT_FRAMES))
    require(all(type(x) in (list,tuple) and len(x)==SEGMENT_FRAMES
                for x in (frames,packets,decoded)))
    expected=[(start_frame+i)*FRAME_TICKS for i in range(SEGMENT_FRAMES)]
    require(all(type(f) is dict and type(f.get('best_effort_timestamp')) is int
                and f.get('media_type')=='video' and f.get('width')==WIDTH
                and f.get('height')==HEIGHT and f.get('pix_fmt')=='yuv420p'
                for f in frames))
    require([f['best_effort_timestamp'] for f in frames]==expected
            and type(frames[0].get('key_frame')) is int and frames[0]['key_frame']==1)
    require(all(type(p) is dict and p.get('codec_type')=='video'
                and type(p.get('pts')) is int and type(p.get('duration')) is int
                and type(p.get('flags')) is str for p in packets))
    require(sorted((p['pts'],p['duration']) for p in packets)==[(t,FRAME_TICKS) for t in expected]
            and any(p['pts']==expected[0] and 'K' in p['flags'] for p in packets))
    normalized=[]
    for i,(f,row) in enumerate(zip(frames,decoded)):
        exact(row,('frame','md5'))
        require(type(row['frame']) is int and row['frame']==start_frame+i
                and matches(MD5,row['md5']))
        colors=[]
        for k in COLOR_FIELDS:
            v=f.get(k)
            require(v is None or type(v) is str and 0 < len(v) <= 64 and re.fullmatch(r'[A-Za-z0-9_:/-]+',v))
            colors.append(v)
        normalized.append([row['md5'],colors])
    return sig,digest(canonical(normalized))


@dataclass(frozen=True)
class Record:
    binding: str
    index: int
    source_start_frame: int
    source_sha256: str
    file_sha256: str
    size: int
    stream: tuple
    video_digest: str


@dataclass(frozen=True)
class Ledger:
    binding: str
    records: tuple = ()

    @property
    def total_bytes(self):
        return sum(r.size for r in self.records)

    @property
    def complete(self):
        return len(self.records)==SEGMENT_COUNT


def certify_chunk(p, index, source_metadata_sha256, source_body_sha256, source_size,
                  source_start_frame, source_frame_count, chunk_body, stream, frames, packets, decoded):
    """Caller must supply actual staged source hashes, independently verified
    source frame range and final observations. Bind
    original source, exact position and output byte digest, not filename."""
    seg=p.segment(index); source=p.sources[seg.source_index]
    require(source.metadata_sha256==source_metadata_sha256
            and source.body_sha256==source_body_sha256 and type(source_size) is int
            and source.size==source_size, 'QA03_SOURCE_CHANGED')
    require(type(source_start_frame) is int and source_start_frame==seg.source_start_frame
            and type(source_frame_count) is int and source_frame_count==seg.frames,'QA03_SOURCE_RANGE_CHANGED')
    require(type(chunk_body) is bytes and 0<len(chunk_body)<=MAX_SEGMENT_BYTES)
    sig,video=observed_video_digest(stream,frames,packets,decoded,0)
    return Record(p.binding,index,seg.source_start_frame,source.body_sha256,digest(chunk_body),len(chunk_body),sig,video)


def checked_record(p,record,index,prior_signature):
    seg=p.segment(index)
    require(type(record) is Record and record.binding==p.binding
            and type(record.source_start_frame) is int and record.source_start_frame==seg.source_start_frame
            and type(record.index) is int and record.index==index
            and matches(SHA,record.file_sha256) and matches(SHA,record.video_digest)
            and integer(record.size,1,MAX_SEGMENT_BYTES)
            and record.source_sha256==p.sources[seg.source_index].body_sha256)
    require(type(record.stream) is tuple and len(record.stream)==len(STREAM_FIELDS))
    require(signature(dict(zip(STREAM_FIELDS,record.stream)))==record.stream)
    require(prior_signature is None or record.stream==prior_signature,'QA03_STREAM_CHANGED')


def initial(p):
    return Ledger(p.binding)


def validate(p,ledger):
    require(type(ledger) is Ledger and ledger.binding==p.binding
            and type(ledger.records) is tuple and len(ledger.records)<=SEGMENT_COUNT,
            'QA03_BINDING_CHANGED')
    prior=None; total=0
    for i,r in enumerate(ledger.records):
        checked_record(p,r,i,prior)
        prior=r.stream;total+=r.size
        require(total<=MAX_TOTAL_BYTES,'QA03_TOTAL_BYTES_EXCEEDED')


def append(p,ledger,record):
    """Immutable append: refusal returns no updated state or checkpoint."""
    validate(p,ledger)
    n=len(ledger.records); require(n<SEGMENT_COUNT)
    checked_record(p,record,n,ledger.records[0].stream if n else None)
    require(ledger.total_bytes+record.size<=MAX_TOTAL_BYTES,'QA03_TOTAL_BYTES_EXCEEDED')
    return Ledger(ledger.binding,ledger.records+(record,))


def encode(p,ledger):
    validate(p,ledger)
    raw=canonical({'profile':PROFILE,'binding':ledger.binding,'records':[
        [r.binding,r.index,r.source_start_frame,r.source_sha256,r.file_sha256,r.size,list(r.stream),r.video_digest] for r in ledger.records]})
    require(len(raw)<=MAX_LEDGER_BYTES)
    return raw


def reopen(p,raw,expected_state_sha256):
    """Require caller's independently recorded exact prior state SHA-256;
    a self-consistent but modified ledger is not automatically approved."""
    require(type(raw) is bytes and 0<len(raw)<=MAX_LEDGER_BYTES
            and matches(SHA,expected_state_sha256) and digest(raw)==expected_state_sha256,
            'QA03_STATE_CHANGED')
    data=decode(raw);exact(data,('profile','binding','records'))
    require(data['profile']==PROFILE and data['binding']==p.binding
            and type(data['records']) is list and len(data['records'])<=SEGMENT_COUNT)
    records=[]
    for row in data['records']:
        require(type(row) is list and len(row)==8 and type(row[6]) is list)
        records.append(Record(row[0],row[1],row[2],row[3],row[4],row[5],tuple(row[6]),row[7]))
    state=Ledger(p.binding,tuple(records))
    validate(p,state)
    require(encode(p,state)==raw,'QA03_STATE_NOT_CANONICAL')
    return state


def concat_expectations(p,ledger):
    """Data-only final plan. Use ordered verified local names; no path handling
    or ffmpeg command execution. Final mux needs a separately guarded stream
    copy and continuous audio path; full file can exceed legacy 16 MiB cap."""
    validate(p,ledger); require(ledger.complete,'QA03_CHECKPOINT_INCOMPLETE')
    return {'binding':p.binding,'partCount':SEGMENT_COUNT,
            'files':tuple(p.segment(i).filename for i in range(SEGMENT_COUNT)),
            'partBytes':ledger.total_bytes,'maxFinalBytes':MAX_TOTAL_BYTES,
            'videoFrames':TOTAL_FRAMES,'videoEndTickExclusive':TOTAL_TICKS,
            'audioSamplesDeclared':TOTAL_SAMPLES,'sourceVerificationRequired':True,
            'finalMuxVerified':False,'continuousAudioVerified':False}


def verify_part_body(p,ledger,index,body):
    validate(p,ledger)
    require(integer(index,0,len(ledger.records)-1))
    r=ledger.records[index]
    require(type(body) is bytes and len(body)==r.size and digest(body)==r.file_sha256,
            'QA03_CHUNK_CHANGED')


def verify_final_window(p,ledger,index,stream,frames,packets,decoded):
    """Compare one global final-mux window to its certified local segment.
    Final acceptance must additionally prove exact complete frame/packet counts,
    contiguous windows, actual file byte bound, source recheck and PCM equality."""
    validate(p,ledger);require(ledger.complete,'QA03_CHECKPOINT_INCOMPLETE')
    seg=p.segment(index);r=ledger.records[index]
    sig,video=observed_video_digest(stream,frames,packets,decoded,seg.project_start_frame)
    require(sig==r.stream and video==r.video_digest,'QA03_JOIN_MISMATCH')


def verify_audio_expectation(declared_samples,decoded_samples,output_pcm_sha256,reference_pcm_sha256):
    """Compare whole decoded stereo 48k s16le PCM digest against independently
    rendered continuous reference, never per-segment AAC priming. Allows only
    the existing bounded AAC padding convention; no audio generated here."""
    require(type(declared_samples) is int and declared_samples==TOTAL_SAMPLES
            and integer(decoded_samples,TOTAL_SAMPLES,TOTAL_SAMPLES+1024)
            and matches(SHA,output_pcm_sha256) and output_pcm_sha256==reference_pcm_sha256,
            'QA03_AUDIO_MISMATCH')


def verify_all_part_bodies(p,ledger,parts):
    """Consume every certified part once in order (bounded bytes per part).
    The caller should hold the private checkpoint lease during observations and
    recheck identity before publishing. This function does not open a path."""
    validate(p,ledger);require(ledger.complete,'QA03_CHECKPOINT_INCOMPLETE')
    count=0
    for index,body in parts:
        require(type(index) is int and index==count and index<SEGMENT_COUNT,'QA03_PART_SET_CHANGED')
        record=ledger.records[index]
        require(type(body) is bytes and len(body)==record.size and digest(body)==record.file_sha256,
                'QA03_CHUNK_CHANGED')
        count+=1
    require(count==SEGMENT_COUNT,'QA03_PART_SET_CHANGED')


def validate_final_observations(p,ledger,summary,windows):
    """Validate complete, independently supplied final observations in a
    streaming iterator (index, stream, frames, packets, decoded). A caller
    must actually run probes/decoder, hash files and recheck the plan/media
    under its unchanged resource gate; these data-only checks cannot attest
    that the caller performed any of those actions."""
    validate(p,ledger);require(ledger.complete,'QA03_CHECKPOINT_INCOMPLETE')
    exact(summary,('size','sha256','videoFrames','videoPackets','streamCount',
                   'declaredAudioSamples','decodedAudioSamples','referenceDecodedAudioSamples',
                   'audioCodec','audioSampleRate','audioChannels','audioTimeBase',
                   'outputPcmSha256','referencePcmSha256'))
    require(integer(summary['size'],1,MAX_TOTAL_BYTES) and matches(SHA,summary['sha256'])
            and all(type(summary[k]) is int and summary[k]==v for k,v in
                    (('videoFrames',TOTAL_FRAMES),('videoPackets',TOTAL_FRAMES),('streamCount',2),
                     ('audioChannels',2)))
            and summary['audioCodec']=='aac' and summary['audioSampleRate']=='48000'
            and summary['audioTimeBase']=='1/48000'
            and type(summary['referenceDecodedAudioSamples']) is int
            and summary['referenceDecodedAudioSamples']==summary['decodedAudioSamples'],
            'QA03_FINAL_SUMMARY_MISMATCH')
    verify_audio_expectation(summary['declaredAudioSamples'],summary['decodedAudioSamples'],
                             summary['outputPcmSha256'],summary['referencePcmSha256'])
    count=0
    for index,stream,frames,packets,decoded in windows:
        require(type(index) is int and index==count and index<SEGMENT_COUNT,'QA03_FINAL_WINDOW_SET_CHANGED')
        rec=ledger.records[index];start=p.segment(index).project_start_frame
        sig,video=observed_video_digest(stream,frames,packets,decoded,start)
        require(sig==rec.stream and video==rec.video_digest,'QA03_JOIN_MISMATCH')
        count+=1
    require(count==SEGMENT_COUNT,'QA03_FINAL_WINDOW_SET_CHANGED')
    return {'binding':p.binding,'stateSha256':digest(encode(p,ledger)),
            'suppliedObservationsValid':True,'videoFrames':TOTAL_FRAMES,
            'decodedAudioSamples':summary['decodedAudioSamples'],
            'suppliedFinalSha256':summary['sha256'],
            'independentMediaVerificationPerformed':False}
