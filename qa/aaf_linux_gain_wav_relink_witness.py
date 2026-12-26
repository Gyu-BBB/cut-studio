"""Actual typed clip-gain AAF relink against fixed WAVs; no app render."""
import hashlib,io,json,struct,sys,wave
from fractions import Fraction
from pathlib import Path
ROOT=Path('/app');SDK=Path('/sdk');SCRATCH=Path('/scratch');META=SDK/'pyaaf2-1.7.1.dist-info'
PINS={'aaf_export.py': 'd5789dbe89324a617955d7b8cd9f59ccf0237e9e39ea298c10dbde55e17c0705', 'aaf_inspect.py': '45b4ac58626f70a37228f9ae96cc6b736274d4b813e9123ce5add077b82dd9f4', 'aaf_gain.py': 'a95d50e8022bcf598c50ecc5ea7505f79e7261381b3e3c4e5547a8c70eba1cd9', 'aaf_stereo.py': 'd69458f52f10a61db087dc791dd9fef6a2b5d178afa657d6b2ab9749727f41d1', 'audio_copy_provenance.py': '5be8fdc30a4bd9730771c386cf7308a8d6eda4c7aab44e181b38fed7505dd078', 'aaf_relink.py': 'a71042c3cc3e673ebdc001604998be9cfc51f5f63ec5dbe0ed274f13fdd9975f', 'native_wav_clock.py': 'f329bccd0f448e0b12273cf386f4d7baca8d9fce14e0fc33d95c157ac6c6b81c'}
CLOCK=48000;FPS=25;U=1920;TOTALS=(86400,53760);IDS=('synthetic-long','synthetic-short')
# Bounded authored nonmusical integer signals. No recordings or melodies.
def sample(i,n):return (((n*(139+62*i)+4289+11213*i)%8191)-4095)*4
def need(x):
    if not x:raise RuntimeError('gain WAV relink proof refused')
def sha(b):return hashlib.sha256(b).hexdigest()
def wave_bytes(index,total):
    data=io.BytesIO()
    with wave.open(data,'wb') as f:
        f.setnchannels(1);f.setsampwidth(2);f.setframerate(CLOCK);f.writeframes(struct.pack('<'+'h'*total,*(sample(index,n) for n in range(total))))
    return data.getvalue()
def parse_wav(raw):
    # Check canonical RIFF sizes and PCM16 mono declaration independently of wave module.
    need(len(raw)>=44 and raw[:4]==b'RIFF' and raw[8:16]==b'WAVEfmt ' and raw[36:40]==b'data')
    size,fmt,kind,ch,rate,byte_rate,align,bits,chunk=struct.unpack_from('<I8xIHHIIHH4xI',raw,4)
    need(size==len(raw)-8 and (fmt,kind,ch,rate,byte_rate,align,bits)==(16,1,1,CLOCK,CLOCK*2,2,16) and chunk==len(raw)-44 and chunk%2==0)
    with wave.open(io.BytesIO(raw),'rb') as f:
        need((f.getnchannels(),f.getsampwidth(),f.getframerate(),f.getcomptype())==(1,2,CLOCK,'NONE'))
        total=f.getnframes();pcm=f.readframes(total);need(not f.readframes(1))
    need(chunk==total*2 and pcm==raw[44:] and 0<total<=max(TOTALS));return total,pcm

def read_registry(exp,wav_clock,paths,originals,aid):
    if aid not in paths:raise FileNotFoundError('fixed source missing')
    p=paths[aid];raw=p.read_bytes();need(sha(raw)==originals[aid]);total,_=parse_wav(raw)
    # This is a wave-parsed equivalent of the fields consumed by product's
    # registration predicates; FFprobe and actual register endpoint not invoked.
    info={'format':{'format_name':'wav'},'streams':[{'codec_type':'audio','codec_name':'pcm_s16le','sample_rate':'48000','time_base':'1/48000','channels':1,'start_pts':0,'duration_ts':total}]}
    pcm=exp.pcm_metadata(info,'audio','.wav');need(pcm=={'samples':total} and wav_clock.sample_count(info,'.wav')==total)
    return {'id':aid,'type':'audio','hasAudio':True,'name':aid+'.wav','duration':total/CLOCK,'aafMonoSource':True,'aafPcmSource':pcm,'nativeWavSamples':total},p

def validate_registry(raw,reader):
    # Narrow injected validator; intentionally not native server.validate.
    # Validate asset identity, explicit source lengths, exact cut/timecode shape.
    need(set(raw)<={'version','id','name','width','height','fps','tracks','assets','clips','aafTimecode'} and raw['version']==1 and raw['fps']==FPS)
    need(raw['width']==1280 and raw['height']==720 and raw['tracks']==[{'id':'aaf-audio','type':'audio'}])
    ids=[a['id'] for a in raw['assets']];need(set(ids)==set(IDS) and len(ids)==2)
    assets=[reader(aid)[0] for aid in ids];totals={a['id']:a['aafPcmSource']['samples'] for a in assets}
    need(len(raw['clips'])==4 and len({c['id'] for c in raw['clips']})==4)
    cursor=0
    for c in raw['clips']:
        need(set(c)=={'id','kind','assetId','trackId','start','duration','sourceIn','volume'} and c['trackId']=='aaf-audio' and c['kind']=='audio' and type(c['volume']) in (int,float) and c['volume'] in (0,.5,.75,1,1.25,2) and c['assetId'] in totals)
        at,start,span=(round(c[k]*CLOCK) for k in ('start','sourceIn','duration'))
        need(at>=cursor and start>=0 and span>0 and start+span<=totals[c['assetId']] and all(x%U==0 for x in (at,start,span)))
        need(all(c[k]==v/CLOCK for k,v in zip(('start','sourceIn','duration'),(at,start,span),strict=True)))
        cursor=at+span
    return {**raw,'assets':assets}

def materialize_native(raw,reader):
    # Witness-only PCM slicer applies the actual relinked clip metadata to
    # the actual registered source bytes; not application audio rendering.
    # Fixed source values are multiples of four so all selected gains are
    # exactly representable signed PCM16 with no rounding/clipping ambiguity.
    cursor=0;out=bytearray()
    for c in raw['clips']:
        at,start,span=(round(c[k]*CLOCK) for k in ('start','sourceIn','duration'))
        need(at>=cursor);asset,path=reader(c['assetId']);total,pcm=parse_wav(path.read_bytes());need(total==asset['aafPcmSource']['samples'] and start+span<=total)
        out.extend(b'\0\0'*(at-cursor))
        gain=Fraction(str(c['volume']));scaled=[]
        for sample_tuple in struct.iter_unpack('<h',pcm[start*2:(start+span)*2]):
            value=gain*sample_tuple[0];need(value.denominator==1 and -32768<=value.numerator<=32767)
            scaled.append(value.numerator)
        out.extend(struct.pack('<'+'h'*len(scaled),*scaled));cursor=at+span
    need(len(out)==cursor*2);return bytes(out)

def independent_pcm(rows,gains):
    # Separate fixed integer oracle: no registry, native document or WAV
    # slices. Assert exact ppm division and no clipping at each source sample.
    end=(rows[-1][0]+rows[-1][2])*U;values=[0]*end
    for (at,start,span,index),gain in zip(rows,gains,strict=True):
        ppm=1000000 if gain is None else gain
        scaled=[]
        for n in range(start*U,(start+span)*U):
            base=(((n*(139+62*index)+4289+11213*index)%8191)-4095)*4
            value,remainder=divmod(base*ppm,1000000);need(remainder==0 and -32768<=value<=32767);scaled.append(value)
        values[at*U:(at+span)*U]=scaled
    return struct.pack('<'+'h'*len(values),*values)

def main():
    need('aaf2' not in sys.modules and sys.path==['/usr/local/lib/python313.zip','/usr/local/lib/python3.13','/usr/local/lib/python3.13/lib-dynload'])
    sys.path.insert(0,str(ROOT));from aaf_linux_isolation import confine
    guards=confine();need(all(guards.values()))
    for name,pin in PINS.items():need(sha((ROOT/name).read_bytes())==pin)
    need(sha((META/'METADATA').read_bytes())=='3974d23d929e8ba4de0ec22bbc13d90295fe17a6e22a5420dcf4b0a54cce1e7f')
    sys.path.insert(0,str(SDK));import aaf2,aaf_inspect,aaf_export,aaf_relink,native_wav_clock
    import aaf_linux_typed_audio_only_gain_witness as oracle
    need(aaf2.__version__=='1.7.1' and Path(aaf2.__file__).is_relative_to(SDK/'aaf2'))
    need(oracle.TOTALS==TOTALS and oracle.ASSET_IDS==IDS and oracle.FPS==FPS)
    paths={aid:SCRATCH/(aid+'.wav') for aid in IDS};originals={}
    for i,aid in enumerate(IDS):
        raw=wave_bytes(i,TOTALS[i]);paths[aid].write_bytes(raw);total,pcm=parse_wav(raw);need(total==TOTALS[i]);originals[aid]=sha(raw)
    need(len(set(originals.values()))==2)
    def reader(aid):return read_registry(aaf_export,native_wav_clock,paths,originals,aid)
    def validator(raw):return validate_registry(raw,reader)
    original=SCRATCH/'original.aaf';edited=SCRATCH/'edited.aaf';oracle.author(aaf2,original)
    before=original.read_bytes();need(512<=len(before)<=oracle.MAX_BYTES)
    oracle.validate_typed(aaf2,original,oracle.ROWS,oracle.GAINS);oracle.verify_report(aaf_inspect,aaf2,original,oracle.ROWS,oracle.GAINS)
    active=original;actual_calls=0
    # The product relink function normally launches an isolated worker. The
    # existing seccomp guard prohibits subprocesses. Supply exact same-process
    # typed offline parser ONLY for the fixed active AAF bytes, with no fallback.
    original_parser=aaf_inspect.inspect
    def parser(body,*,offline=False,bindings=False,audio_only_gain=False):
        nonlocal actual_calls
        need(offline and bindings and audio_only_gain is True and body==active.read_bytes() and 512<=len(body)<=oracle.MAX_BYTES)
        actual_calls+=1;aaf_inspect.container_bounds(active);return aaf_inspect.offline_document(aaf2,active,bindings=True,audio_only_gain=True)
    def relink(body,mapping,revision=None):
        return aaf_relink.relink(body,'','','1280x720',revision or sha(body),reader,validator,source_map=json.dumps(mapping),audio_only_gain=True)
    mapping={'audio-1':IDS[0],'audio-2':IDS[1]}
    aaf_inspect.inspect=parser
    try:
        native=relink(before,mapping);need(aaf_export.ready(native,validator,audio_only=True,audio_only_gain=True)==oracle.expected_plan(oracle.ROWS,oracle.GAINS))
        pcm=materialize_native(native,reader);need(pcm==independent_pcm(oracle.ROWS,oracle.GAINS));first_digest=sha(pcm)
        bad_maps=({'audio-1':IDS[1],'audio-2':IDS[0]},{'audio-1':IDS[0],'audio-2':IDS[0]}, {'audio-1':IDS[0]},{'audio-1':IDS[0],'audio-2':'missing'},{'audio-1':IDS[0],'audio-2':IDS[1],'audio-3':'unused'})
        refused=0
        for bad,reason in zip(bad_maps,('audio','selection','selection','selection','selection'),strict=True):
            try:relink(before,bad)
            except aaf_inspect.InspectorError as e:need(str(e)==reason);refused+=1
            else:raise RuntimeError('wrong source map accepted')
        try:relink(before,mapping,'0'*64)
        except aaf_inspect.InspectorError as e:need(str(e)=='revision');refused+=1
        else:raise RuntimeError('wrong revision accepted')
        requested=oracle.native_edited(native);plan=aaf_export.ready(requested,validator,audio_only=True,audio_only_gain=True);need(plan==oracle.expected_plan(oracle.EDITED,oracle.EDITED_GAINS))
        aaf_export.write(aaf2,plan,str(edited));need(512<=edited.stat().st_size<=oracle.MAX_BYTES)
        oracle.validate_typed(aaf2,edited,oracle.EDITED,oracle.EDITED_GAINS);oracle.verify_report(aaf_inspect,aaf2,edited,oracle.EDITED,oracle.EDITED_GAINS)
        active=edited;after=edited.read_bytes();native_again=relink(after,mapping)
        need(aaf_export.ready(native_again,validator,audio_only=True,audio_only_gain=True)==plan)
        pcm2=materialize_native(native_again,reader);need(pcm2==independent_pcm(oracle.EDITED,oracle.EDITED_GAINS) and len(pcm2)==len(pcm) and sha(pcm2)!=first_digest)
        bad_plan=oracle.expected_plan(oracle.EDITED,oracle.EDITED_GAINS);bad_plan['tracks']['audio']['cuts'][1][1]=27*U
        try:aaf_export.check_audio_only_plan(bad_plan)
        except aaf_export.ExportError as e:need(str(e)=='timing')
        else:raise RuntimeError('second source overrun accepted')
        need(refused==6 and actual_calls==7 and original.read_bytes()==before and all(sha(paths[aid].read_bytes())==digest for aid,digest in originals.items()))
    finally:aaf_inspect.inspect=original_parser
    need(set(SCRATCH.iterdir())=={*paths.values(),original,edited})
    for p in (*paths.values(),original,edited):p.unlink()
    need(not list(SCRATCH.iterdir()))
    print(json.dumps({'schema':'cut-studio.aaf-linux-gain-wav-relink-proof.v1','guard':guards,'physicalFixtureWavVerified':True,'actualRelinkFunctionWithInjectedParserAndRegistry':True,'typedEditedReexportExact':True,'witnessPcmGainAndContinuityExact':True,'sourceGainValuesPpm':list(oracle.GAINS),'editedGainValuesPpm':list(oracle.EDITED_GAINS),'witnessNoRoundingOrClipping':True,'compositionStartFrame':oracle.ORIGIN,'sourceBytesUnchanged':True,'sourceSampleExtents':list(TOTALS),'pcmSamplesPerTimeline':len(pcm)//2,'audioCuts':4,'sourceMapAndRevisionRefusals':refused,'editedPlanSecondSourceOverrunRefused':True,'serverValidationVerified':False,'nativeRegistrationVerified':False,'workerSubprocessVerified':False,'applicationAudioRenderVerified':False,'nativeMacWorkerVerified':False,'hostVerified':False,'httpVerified':False,'mcpVerified':False,'qaCompleted':False},sort_keys=True))
if __name__=='__main__':main()
