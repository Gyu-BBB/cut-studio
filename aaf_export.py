"""Export a narrowly scoped offline AAF timing document, no file locator or essence."""
import json
import math
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile

# The worker uses -I. Load only its named, app-owned sibling rather than extending sys.path.
from importlib.util import module_from_spec, spec_from_file_location
_gain_spec=spec_from_file_location('cut_studio_aaf_gain',Path(__file__).with_name('aaf_gain.py'))
aaf_gain=module_from_spec(_gain_spec)
_gain_spec.loader.exec_module(aaf_gain)
_stereo_spec=spec_from_file_location('cut_studio_aaf_stereo',Path(__file__).with_name('aaf_stereo.py'))
aaf_stereo=module_from_spec(_stereo_spec)
_stereo_spec.loader.exec_module(aaf_stereo)

FPS=(24,25,30)
RATE=48_000
MAX_CUTS={'video':4,'audio':4}
PAIRED_MAX_CUTS={'video':2,'audio':4}
MAX_SOURCES=2
AUDIO_ONLY_MAX_SOURCES=2
AUDIO_ONLY_MAX_CUTS=4
MAX_BYTES=4*1024**2
PIN='1.7.1'
KEYS={'id','kind','assetId','trackId','start','duration','sourceIn'}
DEFAULTS={
    'x':.5,'y':.5,'endX':None,'endY':None,'scale':1,'opacity':1,'rotation':0,'brightness':0,
    'volume':1,'contrast':1,'saturation':1,'cropLeft':0,'cropTop':0,'cropRight':0,'cropBottom':0,
    'maskShape':'none','maskX':.5,'maskY':.5,'maskWidth':.7,'maskHeight':.7,
    'maskInvert':False,'maskFeather':0,'fadeIn':0,'fadeOut':0,'audioFadeIn':0,'audioFadeOut':0,
    'ratePercent':100,'blendMode':'normal','effects':[],'transformKeys':{},'motionKeys':[],
}


class ExportError(ValueError):
    pass


def pcm_metadata(d,kind,ext):
    # Stored during ordinary media registration. The AAF exporter itself
    # never opens a source file or invokes a subprocess to inspect essence.
    outputs=d.get('streams',[])
    if kind!='audio' or ext!='.wav' or len(outputs)!=1:return None
    s=outputs[0]
    if (s.get('codec_type')!='audio' or s.get('codec_name')!='pcm_s16le' or s.get('time_base')!='1/48000'
        or s.get('sample_rate')!='48000' or s.get('start_pts',0)!=0 or s.get('channels') not in (1,2)):
        return None
    n=s.get('duration_ts')
    return {'samples':n} if type(n) is int and 0<n<=86_400*RATE else None


def stereo_pcm_metadata(d,kind,ext):
    streams=d.get('streams',[])
    if kind!='audio' or ext!='.wav' or len(streams)!=1:return None
    s=streams[0]
    bits={'pcm_s16le':16,'pcm_s24le':24}.get(s.get('codec_name'))
    n=s.get('duration_ts')
    if (s.get('codec_type')!='audio' or bits is None or s.get('bits_per_sample')!=bits or
        s.get('time_base')!='1/48000' or s.get('sample_rate')!='48000' or s.get('start_pts',0)!=0 or
        s.get('channels')!=2 or s.get('channel_layout') not in (None,'','unknown','stereo') or
        type(n) is not int or not 0<n<=86_400*RATE):return None
    return {'samples':n,'bits':bits}


def stereo_pcm_source(asset):
    if asset.get('aafStereoSource') is not True:return None
    proof=asset.get('aafStereoPcmSource')
    if proof is not None:
        if (type(proof) is dict and proof.keys()=={'samples','bits'} and
            type(proof['samples']) is int and 0<proof['samples']<=86_400*RATE and type(proof['bits']) is int and
            proof['bits'] in (16,24)):return proof
        return None
    # Older app registrations only attached aafStereoSource to PCM16 metadata.
    legacy=asset.get('aafPcmSource')
    n=legacy.get('samples') if type(legacy) is dict else None
    return {'samples':n,'bits':16} if type(n) is int and 0<n<=86_400*RATE else None


REFERENCE_FIELDS={'masterId','masterSlot','sourceId','sourceSlot'}
REFERENCE_ID=re.compile(r'urn:smpte:umid:060a2b34(?:\.[0-9a-f]{8}){7}')


def _references(lane):
    # Preserve the legacy single dict representation. The only new shape
    # is an ordered two-entry list. Never accept an ambiguous list of one.
    if type(lane) is dict:return [lane]
    if type(lane) is list and len(lane)==2:return lane
    raise ValueError('referenceBinding')


def _check_ids(item,serialized):
    if any(type(item[k]) is not int or not 1<=item[k]<=65535 for k in ('masterSlot','sourceSlot')):
        raise ValueError('referenceBinding')
    for key in ('masterId','sourceId'):
        mob=item[key]
        if type(mob) is not str or not REFERENCE_ID.fullmatch(mob) or mob in serialized:
            raise ValueError('referenceBinding')
        serialized.add(mob)


def reference_binding(value,assets):
    # Private project metadata from explicit manual relinking, never a
    # locator/path, and never a media identity inference from equal lengths.
    problem='AAF 원본 식별자 정보 또는 연결된 미디어가 맞지 않아요.'
    if type(value) is not dict or value.keys()!={'video','audio'}:raise ValueError(problem)
    result={};serialized=set();asset_ids=set()
    try:
        for kind,lane in value.items():
            refs=_references(lane);entries=[]
            for item in refs:
                if (type(item) is not dict or item.keys()!=(REFERENCE_FIELDS|{'span','assetId'})
                    or type(item['assetId']) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',item['assetId'])
                    or item['assetId'] in asset_ids or type(item['span']) is not int or not 0<item['span']<=2**31-1):
                    raise ValueError('referenceBinding')
                _check_ids(item,serialized);asset_ids.add(item['assetId']);entries.append(dict(item))
            result[kind]=entries[0] if len(entries)==1 else entries
    except ValueError as exc:raise ValueError(problem) from exc
    available=True
    for kind,lane in result.items():
        for item in _references(lane):
            asset=assets.get(item['assetId'])
            if not asset or asset.get('type')!=kind or (kind=='audio' and asset.get('aafMonoSource') is not True):
                available=False;continue
            clock=asset.get('rgbVideoSource' if kind=='video' else 'aafPcmSource')
            span=clock.get('frames' if kind=='video' else 'samples') if type(clock) is dict else None
            if type(span) is not int or item['span']!=span:raise ValueError(problem)
    return result if available else None


def _writer_bindings(plan):
    # Low-level generated plan must select an entire two-lane reference
    # profile or none. A malformed partial/duplicate plan must not mint or
    # overwrite an identity silently, including in the isolated worker.
    tracks=plan['tracks']
    enabled=any('referenceBinding' in spec or 'referenceBindings' in spec for spec in tracks.values())
    if not enabled:return {}
    result={};serialized=set()
    for kind in ('video','audio'):
        spec=tracks[kind]
        if spec.get('pairedStereo'):raise ExportError('referenceBinding')
        totals=spec.get('sourceTotals') if 'sourceTotals' in spec else [spec['sourceTotal']]
        if type(totals) is not list or any(type(full) is not int or not 0<full<=2**31-1 for full in totals):
            raise ExportError('referenceBinding')
        if len(totals)==1 and 'referenceBinding' in spec and 'referenceBindings' not in spec:
            refs=[spec['referenceBinding']]
        elif len(totals)==2 and 'referenceBindings' in spec and 'referenceBinding' not in spec:
            refs=spec['referenceBindings']
        else:raise ExportError('referenceBinding')
        if type(refs) is not list or len(refs)!=len(totals):
            raise ExportError('referenceBinding')
        # No unused identity or out-of-range source index may be written.
        # The low-level worker only accepts a complete referenced set.
        used=set();cuts=spec.get('cuts')
        if type(cuts) is not list or not cuts:raise ExportError('referenceBinding')
        for cut in cuts:
            if type(cut) is not list or not 3<=len(cut)<=5:raise ExportError('referenceBinding')
            index=cut[3] if len(cut)>=4 else 0
            if type(index) is not int or not 0<=index<len(totals):raise ExportError('referenceBinding')
            at,start,length=cut[:3]
            # Refuse malformed source ranges before opening the worker target.
            # The selected original, not the largest source in the lane,
            # defines the end boundary, and bool is not an AAF frame count.
            if (any(type(value) is not int for value in (at,start,length))
                or min(at,start)<0 or length<1 or at+length>2**31-1 or start+length>totals[index]):
                raise ExportError('referenceBinding')
            used.add(index)
        if used!=set(range(len(totals))):raise ExportError('referenceBinding')
        for item in refs:
            if type(item) is not dict or item.keys()!=REFERENCE_FIELDS:raise ExportError('referenceBinding')
            try:_check_ids(item,serialized)
            except ValueError as exc:raise ExportError('referenceBinding') from exc
        result[kind]=refs
    return result


def audio_only_ready(raw,validate,*,clip_gain=False):
    """Explicit native 25fps 1-2 distinct mono originals, 1-4 hard cuts."""
    if type(clip_gain) is not bool:raise ExportError('scope')
    allowed={'id','name','version','width','height','fps','tracks','assets','clips','markers','exportRange','aafTimecode'}
    if (type(raw) is not dict or raw.keys()-allowed or type(raw.get('fps')) is not int or raw['fps']!=25
            or raw.get('markers') or raw.get('exportRange')):
        raise ExportError('scope')
    ts,items,assets=(raw.get(k) for k in ('tracks','clips','assets'))
    if (type(ts) is not list or len(ts)!=1 or type(ts[0]) is not dict or
        ts[0].get('type')!='audio' or not isinstance(ts[0].get('id'),str) or
        ts[0].keys()-{'id','name','type','muted','locked','syncRipple','audioSolo','audioGainDb','editOff','insertTarget'} or
        any(ts[0].get(k) for k in ('muted','locked','syncRipple','audioSolo','audioGainDb')) or
        type(assets) is not list or not 1<=len(assets)<=AUDIO_ONLY_MAX_SOURCES or
        any(type(a) is not dict or not isinstance(a.get('id'),str) for a in assets) or
        type(items) is not list or not 1<=len(items)<=AUDIO_ONLY_MAX_CUTS or any(type(c) is not dict or c.get('kind')!='audio' or
        c.get('trackId')!=ts[0]['id'] or not isinstance(c.get('assetId'),str) or not isinstance(c.get('id'),str) for c in items)):
        raise ExportError('scope')
    ids={a['id'] for a in assets}
    if len(ids)!=len(assets) or {c['assetId'] for c in items}!=ids or len({c['id'] for c in items})!=len(items):raise ExportError('scope')
    for c in items:
        if any(k not in KEYS and not (clip_gain and k=='volume') and (k not in DEFAULTS or v!=DEFAULTS[k]) for k,v in c.items()):
            raise ExportError('unsupported')
        if clip_gain:
            try:aaf_gain.ppm(c.get('volume',1))
            except ValueError as exc:raise ExportError('unsupported') from exc
        if any(type(c.get(k)) not in (int,float) or not math.isfinite(c[k]) or
               abs(c[k]*25-round(c[k]*25))>1e-6 for k in ('start','duration','sourceIn')):
            raise ExportError('timing')
    try:project=validate(raw)
    except (ValueError,KeyError,TypeError) as exc:raise ExportError('scope') from exc
    from audio_copy_provenance import dependency
    if dependency(project['assets']):raise ExportError('unsupported')
    before={c['id']:c for c in items}
    if ({c['id'] for c in project['clips']}!=before.keys() or len(project['clips'])!=len(items)
            or project['fps']!=25 or len(project['tracks'])!=1 or len(project['assets'])!=len(ids)
            or {asset['id'] for asset in project['assets']}!=ids):
        raise ExportError('scope')
    totals={}
    for asset in project['assets']:
        clock=asset.get('aafPcmSource',{})
        total=clock.get('samples') if type(clock) is dict else None
        if (asset.get('type')!='audio' or asset.get('aafMonoSource') is not True or
            asset.get('hasAudio') is not True or type(total) is not int or not 0<total<=2**31-1):
            raise ExportError('audio')
        totals[asset['id']]=total
    cuts=[];sources={};cursor=0
    for c in sorted(project['clips'],key=lambda c:c['start']):
        old=before[c['id']]
        if any(c[k]!=old[k] for k in ('start','sourceIn','duration','assetId','trackId','kind')):
            raise ExportError('timing')
        at,src,dur=[round(c[k]*25)*1920 for k in ('start','sourceIn','duration')]
        total=totals[c['assetId']]
        if at<cursor or src<0 or dur<1 or src+dur>total or at+dur>1800*RATE:raise ExportError('timing')
        index=sources.setdefault(c['assetId'],len(sources))
        gain=aaf_gain.SCALE
        if clip_gain:
            try:gain=aaf_gain.ppm(old.get('volume',1));after_gain=aaf_gain.ppm(c['volume'])
            except (ValueError,KeyError,TypeError) as exc:raise ExportError('unsupported') from exc
            if after_gain!=gain:raise ExportError('timing')
        cuts.append([at,src,dur,index]+([gain] if gain!=aaf_gain.SCALE else []));cursor=at+dur
    plan={'fps':25,'audioOnly':True,'tracks':{'audio':{'sourceTotals':[totals[aid] for aid in sources],'cuts':cuts}}}
    if clip_gain:
        if not any(len(row)==5 for row in cuts):raise ExportError('scope')
        plan['audioOnlyGain']=True
    if 'aafTimecode' in raw:
        origin=raw['aafTimecode']
        if (type(origin) is not dict or origin.keys()!={'fps','startFrame'} or origin!=project.get('aafTimecode') or
            type(origin['fps']) is not int or origin['fps']!=25 or type(origin['startFrame']) is not int
            or not 0<origin['startFrame'] or origin['startFrame']+cursor//1920>86400*25):
            raise ExportError('timing')
        plan['compositionStartFrame']=origin['startFrame']
    check_audio_only_plan(plan)
    return plan


def check_audio_only_plan(plan):
    # Also called inside the isolated low-level writer. No additional AAF
    # structures enter the explicit audio-only profile via an internal plan.
    if (type(plan) is not dict or plan.keys()-{'fps','audioOnly','audioOnlyGain','tracks','compositionStartFrame'} or
        plan.get('audioOnly') is not True or type(plan.get('fps')) is not int or plan['fps']!=25 or
        type(plan.get('tracks')) is not dict or plan['tracks'].keys()!={'audio'}):
        raise ExportError('scope')
    gain_mode='audioOnlyGain' in plan
    if gain_mode and plan['audioOnlyGain'] is not True:raise ExportError('scope')
    lane=plan['tracks']['audio']
    if (type(lane) is not dict or lane.keys()!={'sourceTotals','cuts'} or type(lane['sourceTotals']) is not list or
        not 1<=len(lane['sourceTotals'])<=AUDIO_ONLY_MAX_SOURCES or
        any(type(total) is not int or not 0<total<=2**31-1 for total in lane['sourceTotals']) or
        type(lane['cuts']) is not list or not 1<=len(lane['cuts'])<=AUDIO_ONLY_MAX_CUTS):
        raise ExportError('scope')
    totals=lane['sourceTotals'];cursor=0;used=[]
    for row in lane['cuts']:
        if type(row) is not list or len(row) not in ((4,5) if gain_mode else (4,)) or any(type(v) is not int for v in row):raise ExportError('timing')
        if len(row)==5 and (not 0<=row[4]<=2*aaf_gain.SCALE or row[4]==aaf_gain.SCALE):raise ExportError('unsupported')
        at,src,dur,index=row[:4]
        if at<cursor or src<0 or dur<1 or not 0<=index<len(totals) or any(v%1920 for v in (at,src,dur)) or src+dur>totals[index] or at+dur>1800*RATE:
            raise ExportError('timing')
        if index not in used:
            if index!=len(used):raise ExportError('scope')
            used.append(index)
        cursor=at+dur
    if len(used)!=len(totals) or gain_mode and not any(len(row)==5 for row in lane['cuts']):raise ExportError('scope')
    origin=plan.get('compositionStartFrame',0)
    if type(origin) is not int or origin<0 or origin+cursor//1920>86400*25:raise ExportError('timing')


def ready(raw,validate,paired_stereo=False,*,preserve_references=False,audio_only=False,audio_only_gain=False):
    from audio_copy_provenance import dependency
    if isinstance(raw,dict) and isinstance(raw.get('assets'),list) and dependency(raw['assets']):raise ExportError('unsupported')
    if type(audio_only) is not bool or type(audio_only_gain) is not bool or audio_only_gain and not audio_only:raise ExportError('scope')
    if audio_only:
        if paired_stereo or preserve_references:raise ExportError('scope')
        return audio_only_ready(raw,validate,clip_gain=audio_only_gain)

    if type(raw) is not dict or raw.get('fps') not in FPS or type(raw['fps']) is not int:
        raise ExportError('scope')
    fields={'id','name','version','width','height','fps','tracks','assets','clips','markers','exportRange','mediaBin','binMetadata','binSubclips','aafTimecode','aafReferenceBinding'}
    if set(raw)-fields or raw.get('markers') or raw.get('exportRange'):raise ExportError('unsupported')
    items=raw.get('clips')
    limits=PAIRED_MAX_CUTS if paired_stereo else MAX_CUTS
    if not isinstance(items,list) or not 2<=len(items)<=sum(limits.values()) or any(type(c) is not dict or not isinstance(c.get('trackId'),str) for c in items):
        raise ExportError('scope')
    for kind in ('video','audio'):
        group=[c for c in items if c.get('kind')==kind]
        if not 1<=len(group)<=limits[kind] or any(type(c.get('assetId')) is not str for c in group):
            raise ExportError('scope')
        if len({c['trackId'] for c in group})!=1:raise ExportError('scope')
    if any(c.get('kind') not in ('video','audio') or type(c.get('id')) is not str for c in items):
        raise ExportError('scope')
    if len({c['id'] for c in items})!=len(items):raise ExportError('scope')
    ts=raw.get('tracks')
    if not isinstance(ts,list) or any(type(t) is not dict or not isinstance(t.get('id'),str) for t in ts):raise ExportError('scope')
    audio_track=next(c['trackId'] for c in items if c['kind']=='audio')
    track_gain=None
    used={c.get('trackId') for c in items if isinstance(c.get('trackId'),str)}
    for t in ts:
        if set(t)-{'id','name','type','muted','locked','syncRipple','audioSolo','audioGainDb','role','editOff','insertTarget'}:
            raise ExportError('unsupported')
        if t.get('role')=='caption' and t.get('id') in used:raise ExportError('unsupported')
        if t.get('muted') or t.get('audioSolo') or t.get('role') not in (None,'caption'):
            raise ExportError('unsupported')
        db=t.get('audioGainDb',0)
        if type(db) not in (int,float) or not -36<=db<=12 or db!=round(db,1):
            raise ExportError('unsupported')
        if db!=0:
            if t['id']!=audio_track or track_gain is not None:raise ExportError('unsupported')
            track_gain=aaf_gain.track_ppm(round(db*10))
    for c in items:
        for key,value in c.items():
            if key=='audioCrossfade' and c['kind']=='audio':continue
            if key=='volume' and c['kind']=='audio':
                try:aaf_gain.ppm(value)
                except ValueError as exc:raise ExportError('unsupported') from exc
                continue
            if key not in KEYS and (key not in DEFAULTS or value!=DEFAULTS[key]):
                raise ExportError('unsupported')
    try:project=validate(raw)
    except ValueError as exc:raise ExportError('scope') from exc
    from audio_copy_provenance import dependency
    if dependency(project['assets']):raise ExportError('unsupported')
    by_id={c['id']:c for c in items}
    if {c['id'] for c in project['clips']}!=by_id.keys():raise ExportError('scope')
    assets={a['id']:a for a in project['assets']}
    fps=project['fps']
    answer={'fps':fps,'tracks':{}}
    binding=project.get('aafReferenceBinding')
    if preserve_references:
        if paired_stereo or not binding:raise ExportError('referenceBinding')
        try:binding=reference_binding(binding,assets)
        except ValueError as exc:raise ExportError('referenceBinding') from exc
        if not binding:raise ExportError('referenceBinding')
    origin=project.get('aafTimecode')
    if origin:
        start=origin['startFrame']
        if start+max(round((c['start']+c['duration'])*fps) for c in project['clips'])>86400*fps:
            raise ExportError('timing')
        answer['compositionStartFrame']=start
    long_audio=sum(c['kind']=='audio' for c in items)>2
    transition=None
    raw_fades=[c for c in items if 'audioCrossfade' in c]
    if raw_fades:
        if len(raw_fades)!=1 or track_gain is not None:raise ExportError('unsupported')
        audio=sorted([c for c in project['clips'] if c['kind']=='audio'],key=lambda c:c['start'])
        if len(audio)!=2 or raw_fades[0]['id']!=audio[1]['id']:raise ExportError('unsupported')
        out,inc=audio
        fade=inc.get('audioCrossfade')
        raw_fade=raw_fades[0]['audioCrossfade']
        if (type(raw_fade) is not dict or set(raw_fade)!={'fromId','kind','duration'} or not fade or
            fade['kind']!='gain' or fade['fromId']!=out['id'] or
            any(a['volume']!=1 or (stereo_pcm_source(assets[a['assetId']]) is None if paired_stereo else
                                  assets[a['assetId']].get('aafMonoSource') is not True) for a in audio)):
            raise ExportError('unsupported')
        u=RATE//fps
        start=round(inc['start']*fps)*u
        span=(round((out['start']+out['duration'])*fps)-round(inc['start']*fps))*u
        if (not 768<=span<=120*RATE or abs(raw_fade['duration']-span/RATE)>1e-8 or
            not round(out['start']*fps)*u<start or
            span>=min(round(out['duration']*fps)*u,round(inc['duration']*fps)*u)):
            raise ExportError('timing')
        transition=(start,span)
    for c in project['clips']:
        old=by_id[c['id']]
        for k in ('start','sourceIn','duration'):
            v=old.get(k)
            if type(v) not in (int,float) or not math.isfinite(v) or abs(v-c[k])>1e-6:
                raise ExportError('timing')
        at,start,length=[round(c[k]*fps) for k in ('start','sourceIn','duration')]
        a=assets[c['assetId']]
        if c['kind']=='video':
            meta=a.get('rgbVideoSource',{})
            if a.get('hasAudio') or meta.get('fps')!=fps or type(meta.get('frames')) is not int:
                raise ExportError('video')
            unit,full=1,meta['frames']
        else:
            meta=stereo_pcm_source(a) if paired_stereo else a.get('aafPcmSource')
            if not meta or type(meta.get('samples')) is not int:
                raise ExportError('pairedStereo' if paired_stereo else 'audio')
            if long_audio and not paired_stereo and a.get('aafMonoSource') is not True:raise ExportError('audio')
            # The app's ordinary audio mix schedules delay in milliseconds.
            # Decline video-frame starts it rounds to a different sample.
            if at*1000%fps:raise ExportError('timing')
            unit,full=RATE//fps,meta['samples']
        if start*unit+length*unit>full or min(at,start)<0 or length<1 or at+length>1800*fps:
            raise ExportError('timing')
        gain=aaf_gain.ppm(c['volume'])
        if gain!=aaf_gain.SCALE and (c['kind']!='audio' or not paired_stereo and a.get('aafMonoSource') is not True):
            raise ExportError('unsupported')
        if c['kind']=='audio' and track_gain is not None:
            if ((not paired_stereo and a.get('aafMonoSource') is not True)
                or not aaf_gain.exact_stack(track_gain,gain)):
                raise ExportError('unsupported')
        group=answer['tracks'].setdefault(c['kind'],[])
        group.append((at*unit,start*unit,length*unit,c['assetId'],full,gain))
    for kind,group in answer['tracks'].items():
        sources={};cuts=[];cursor=0
        for at,start,length,aid,full,gain in sorted(group):
            if at<cursor and not (kind=='audio' and transition==(at,cursor-at) and len(cuts)==1):
                raise ExportError('timing')
            cursor=at+length
            index,old_full=sources.setdefault(aid,(len(sources),full))
            if full!=old_full or len(sources)>MAX_SOURCES:raise ExportError('scope')
            cuts.append([at,start,length,index]+([gain] if gain!=aaf_gain.SCALE else []))
        answer['tracks'][kind]={'sourceTotals':[full for _,full in sources.values()],'cuts':cuts}
        if preserve_references:
            # Match by explicit registered asset ID, not first-cut order in
            # the imported AAF. Moving cuts may renumber source keys without
            # changing the original reference identities.
            by_asset={meta['assetId']:meta for meta in _references(binding[kind])}
            if set(sources)!=set(by_asset) or any(full!=by_asset[aid]['span'] for aid,(_,full) in sources.items()):
                raise ExportError('referenceBinding')
            refs=[{k:by_asset[aid][k] for k in ('masterId','masterSlot','sourceId','sourceSlot')} for aid in sources]
            if len(refs)==1:answer['tracks'][kind]['referenceBinding']=refs[0]
            else:answer['tracks'][kind]['referenceBindings']=refs
        if kind=='audio' and paired_stereo:
            answer['tracks'][kind]['sourceBits']=[stereo_pcm_source(assets[aid])['bits'] for aid in sources]
    if paired_stereo:
        audio=answer['tracks']['audio']
        audio['pairedStereo']=True
    if transition is not None:answer['tracks']['audio']['linearDissolveSamples']=transition[1]
    if track_gain is not None:answer['tracks']['audio']['trackGainPpm']=track_gain
    return answer


def configured_worker():
    """Return the explicitly configured local executable, without running it."""
    configured=os.environ.get('CUT_STUDIO_AAF_PYTHON')
    if not configured:raise ExportError('parser')
    python=Path(configured)
    if not python.is_absolute() or not python.is_file() or not os.access(python,os.X_OK):
        raise ExportError('parser')
    return python


def preflight(raw,validate,paired_stereo=False,*,audio_only=False):
    """Use export's plan checks, without generating a file or invoking the worker."""
    reasons={'scope','unsupported','video','audio','timing','pairedStereo'}
    try:
        plan=ready(raw,validate,paired_stereo,audio_only=audio_only)
    except ExportError as exc:
        reason=str(exc)
        return {'status':'blocked','reason':reason if reason in reasons else 'scope'}
    summary={'videoCuts':len(plan['tracks'].get('video',{}).get('cuts',[])),
             'audioCuts':len(plan['tracks']['audio']['cuts']),
             'manualRelink':True}
    try:configured_worker()
    except ExportError:return {'status':'blocked','reason':'parser',**summary}
    return {'status':'review','worker':'configured-not-tested',**summary}


def export(plan):
    from aaf_inspect import LOCK
    python=configured_worker()
    if not LOCK.acquire(blocking=False):raise ExportError('limit')
    try:
        with tempfile.TemporaryDirectory(prefix='cut-aaf-export-') as d:
            command=Path(d)/'plan.json'; command.write_text(json.dumps(plan),encoding='utf-8')
            target=Path(d)/'offline.aaf'
            try:
                job=subprocess.run([str(python),'-I','-B',str(Path(__file__).resolve()),str(command),str(target)],
                    cwd=d,env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},capture_output=True,timeout=5)
            except (OSError,subprocess.TimeoutExpired) as exc:raise ExportError('limit') from exc
            if job.returncode or job.stdout!=b'ok\n' or not target.is_file():raise ExportError('parser')
            with target.open('rb') as stream:data=stream.read(MAX_BYTES+1)
            if not 512<=len(data)<=MAX_BYTES or not data.startswith(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'):
                raise ExportError('structure')
            return data
    finally:
        LOCK.release()


def write(aaf2,plan,target):
    fps=plan['fps']
    audio_only='audioOnly' in plan
    if audio_only:check_audio_only_plan(plan)
    bindings={} if audio_only else _writer_bindings(plan)
    last=0
    with aaf2.open(target,'w') as f:
        comp=f.create.CompositionMob('Cut Studio offline cuts')
        f.content.mobs.append(comp)
        for kind,medium,clock,label in [('video','picture',fps,'Video source'),('audio','sound',RATE,'Audio source')]:
            if audio_only and kind=='video':continue
            spec=plan['tracks'][kind]
            if kind=='audio' and spec.get('pairedStereo') is True:
                last=max(last,aaf_stereo.write(f,comp,spec,aaf_gain.wrap,aaf_gain.dissolve)*fps//clock)
                continue
            totals=spec['sourceTotals'] if 'sourceTotals' in spec else [spec['sourceTotal']]
            masters=[]
            for index,full in enumerate(totals):
                binding=bindings[kind][index] if bindings else None
                key=label if len(totals)==1 else f'{label} {index+1}'
                source=f.create.SourceMob(key+' essence offline')
                source.descriptor=f.create.ImportDescriptor()
                source_id=binding['sourceSlot'] if binding else 1
                master_id=binding['masterSlot'] if binding else 1
                if binding:
                    from aaf2.mobid import MobID
                    source.mob_id=MobID(binding['sourceId'])
                source_slot=source.create_timeline_slot(clock,source_id)
                source_slot.segment=f.create.Filler(medium,full)
                f.content.mobs.append(source)
                master=f.create.MasterMob(key)
                if binding:master.mob_id=MobID(binding['masterId'])
                master_slot=master.create_timeline_slot(clock,master_id)
                master_slot.segment=source.create_source_clip(source_id,start=0,length=full)
                f.content.mobs.append(master)
                masters.append(master)
            track=comp.create_timeline_slot(clock)
            sequence=f.create.Sequence(media_kind=medium)
            sequence['Components'].value=[]
            cursor=0
            for at,start,length,*ref in spec['cuts']:
                if at>cursor:sequence.components.append(f.create.Filler(medium,at-cursor))
                if at<cursor:sequence.components.append(aaf_gain.dissolve(f,spec['linearDissolveSamples']))
                index=ref[0] if ref else 0
                master=masters[index]
                binding=bindings[kind][index] if bindings else None
                clip=master.create_source_clip(binding['masterSlot'] if binding else 1,start=start,length=length)
                sequence.components.append(aaf_gain.wrap(f,clip,ref[1]) if len(ref)==2 else clip)
                cursor=at+length
            sequence.length=cursor
            track.segment=aaf_gain.wrap(f,sequence,spec['trackGainPpm']) if 'trackGainPpm' in spec else sequence
            last=max(last,cursor*fps//clock)
        timecode=comp.create_timeline_slot(fps)
        timecode.segment=f.create.Timecode(fps,False,last)
        start=plan.get('compositionStartFrame',0)
        if type(start) is not int or not 0<=start or start+last>86400*fps:raise ExportError('timing')
        timecode.segment.start=start


if __name__=='__main__':
    import resource
    try:
        resource.setrlimit(resource.RLIMIT_CPU,(3,3))
        import aaf2
        if aaf2.__version__!=PIN:raise ExportError('parser')
        d=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
        write(aaf2,d,sys.argv[2])
        print('ok')
    except Exception:
        sys.exit(1)
