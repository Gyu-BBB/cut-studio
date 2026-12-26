"""Project planning from explicitly selected local assets and exact offline AAF metadata."""
import hashlib
import hmac
import json
import re
import uuid

import aaf_inspect
import aaf_gain
from aaf_export import stereo_pcm_source

ID=re.compile(r'[A-Za-z0-9_-]{1,64}')
SIZES={'1280x720','1920x1080','1080x1920','1080x1080','720x1280','720x720','3840x2160','2160x3840'}


def check(data,*,audio_only_gain=False):
    if type(audio_only_gain) is not bool:raise aaf_inspect.InspectorError('structure')
    report=aaf_inspect.inspect(data,offline=True,**({"audio_only_gain":True} if audio_only_gain else {}))
    if audio_only_gain and report.get("audioOnlyGain") is not True or not audio_only_gain and "audioOnlyGain" in report:raise aaf_inspect.InspectorError("structure")
    return {**report,'revision':hashlib.sha256(data).hexdigest()}


def relink(data,video,audio,size,revision,read_asset,validate,*,source_map=None,check_report=None,audio_only_gain=False):
    if type(audio_only_gain) is not bool:raise aaf_inspect.InspectorError('structure')
    if not re.fullmatch('[0-9a-f]{64}',revision) or not hmac.compare_digest(revision,hashlib.sha256(data).hexdigest()):
        raise aaf_inspect.InspectorError('revision')
    if size not in SIZES:raise aaf_inspect.InspectorError('selection')
    report=aaf_inspect.inspect(data,offline=True,bindings=True,**({"audio_only_gain":True} if audio_only_gain else {}))
    if audio_only_gain and report.get("audioOnlyGain") is not True or not audio_only_gain and "audioOnlyGain" in report:raise aaf_inspect.InspectorError("structure")
    if check_report is not None:check_report(report)
    audio_only=report.get('audioOnly') is True
    if audio_only and (report['fps']!=25 or report['tracks'].keys()!={'audio'}):raise aaf_inspect.InspectorError('structure')
    fps=report['fps'];clips=[];registered={}
    specs={kind:(info.get('sources') or [{'key':kind+'-1','sourceTotal':info['sourceTotal'],'sourceBits':info.get('sourceBits',16)}])
           for kind,info in report['tracks'].items()}
    expected={entry['key'] for group in specs.values() for entry in group}
    if source_map is None:
        if audio_only and video:raise aaf_inspect.InspectorError('selection')
        mapping={'audio-1':audio} if audio_only else {'video-1':video,'audio-1':audio}
    else:
        if video or audio or len(source_map)>512:raise aaf_inspect.InspectorError('selection')
        def unique(pairs):
            result=dict(pairs)
            if len(result)!=len(pairs):raise ValueError
            return result
        try:mapping=json.loads(source_map,object_pairs_hook=unique)
        except (ValueError,RecursionError) as exc:raise aaf_inspect.InspectorError('selection') from exc
    if (type(mapping) is not dict or mapping.keys()!=expected or
            any(type(v) is not str or not ID.fullmatch(v) for v in mapping.values()) or
            len(set(mapping.values()))!=len(mapping)):
        raise aaf_inspect.InspectorError('selection')
    for kind,info in report['tracks'].items():
        for spec in specs[kind]:
            aid=mapping[spec['key']];total=spec['sourceTotal']
            try:asset,_=read_asset(aid)
            except (ValueError,OSError) as exc:raise aaf_inspect.InspectorError('selection') from exc
            if kind=='video':
                valid=(asset.get('type')=='video' and not asset.get('hasAudio') and
                       asset.get('rgbVideoSource')=={'fps':fps,'frames':total})
            else:
                valid=asset.get('type')=='audio' and asset.get('aafPcmSource')=={'samples':total}
                if audio_only:valid=valid and asset.get('aafMonoSource') is True and asset.get('hasAudio') is True
                if info.get('pairedStereo') is True:
                    valid=asset.get('type')=='audio' and stereo_pcm_source(asset)=={'samples':total,'bits':spec.get('sourceBits',16)}
                if not info.get('pairedStereo') and (
                        len(info.get('cuts',[info]))>2 or 'trackGainPpm' in info or 'linearDissolveSamples' in info or
                        any('linearGainPpm' in c and c.get('sourceKey','audio-1')==spec['key'] for c in info.get('cuts',[info]))):
                    valid=valid and asset.get('aafMonoSource') is True
            if not valid:raise aaf_inspect.InspectorError(kind)
            registered[aid]=asset
        unit=info['unit']*fps
        for index,cut in enumerate(info.get('cuts',[info])):
            fade=({'audioCrossfade':{'fromId':clips[-1]['id'],'kind':'gain',
                                     'duration':round(info['linearDissolveSamples']/48_000,8)}}
                  if index==1 and 'linearDissolveSamples' in info else {})
            aid=mapping[cut.get('sourceKey',kind+'-1')]
            gain=cut.get('linearGainPpm',aaf_gain.SCALE)/aaf_gain.SCALE
            clips.append({'id':uuid.uuid4().hex,'kind':kind,'assetId':aid,'trackId':'aaf-'+kind,
                          'start':cut['offset']/unit,'duration':cut['length']/unit,'sourceIn':cut['sourceStart']/unit,'volume':gain,**fade})
    width,height=map(int,size.split('x'))
    tracks=[{'id':'aaf-audio','type':'audio'}] if audio_only else [{'id':'aaf-video','type':'visual'},{'id':'aaf-audio','type':'audio'}]
    track_gain=report['tracks']['audio'].get('trackGainPpm')
    if track_gain is not None:tracks[-1]['audioGainDb']=aaf_gain.TRACK_GAINS[track_gain]/10
    start=report.get('compositionStartFrame')
    clock={'aafTimecode':{'fps':fps,'startFrame':start}} if start is not None else {}
    identity=report.get('referenceBindings')
    if identity and all(registered[mapping[spec['key']]].get('aafMonoSource') is True for spec in specs['audio']):
        if type(identity) is not dict or identity.keys()!=specs.keys():raise aaf_inspect.InspectorError('structure')
        bound={}
        for kind,group in specs.items():
            lane=identity[kind]
            if len(group)==1 and type(lane) is dict:refs=[lane]
            elif len(group)==2 and type(lane) is list and len(lane)==2:refs=lane
            else:raise aaf_inspect.InspectorError('structure')
            entries=[]
            for meta,spec in zip(refs,group,strict=True):
                if (type(meta) is not dict or meta.keys()!={'masterId','masterSlot','sourceId','sourceSlot','span'}
                    or meta['span']!=spec['sourceTotal']):raise aaf_inspect.InspectorError('structure')
                entries.append({**meta,'assetId':mapping[spec['key']]})
            bound[kind]=entries[0] if len(entries)==1 else entries
        clock['aafReferenceBinding']=bound
    try:
        out=validate({'version':1,'id':uuid.uuid4().hex,'name':'AAF cuts','width':width,'height':height,'fps':fps,
                      'tracks':tracks,
                      'assets':[{'id':aid} for aid in mapping.values()],'clips':clips,**clock})
    except ValueError as exc:raise aaf_inspect.InspectorError('selection') from exc
    if any(out.get(k)!=meta for k,meta in clock.items()):raise aaf_inspect.InspectorError('timing')
    if track_gain is not None and out['tracks'][-1].get('audioGainDb',0)!=tracks[-1]['audioGainDb']:
        raise aaf_inspect.InspectorError('timing')
    if len(clips)!=len(out['clips']):raise aaf_inspect.InspectorError('timing')
    for original,checked in zip(clips,out['clips'],strict=True):
        if original.get('audioCrossfade')!=checked.get('audioCrossfade') or any(original[k]!=checked[k] for k in ('start','duration','sourceIn','assetId','trackId','kind','volume')):
            raise aaf_inspect.InspectorError('timing')
    return out
