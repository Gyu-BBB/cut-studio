"""Project planning from explicitly selected local assets and exact offline AAF metadata."""
import hashlib
import hmac
import re
import uuid

import aaf_inspect

ID=re.compile(r'[A-Za-z0-9_-]{1,64}')
SIZES={'1280x720','1920x1080','1080x1920','1080x1080','720x1280','720x720','3840x2160','2160x3840'}


def check(data):
    report=aaf_inspect.inspect(data,offline=True)
    return {**report,'revision':hashlib.sha256(data).hexdigest()}


def relink(data,video,audio,size,revision,read_asset,validate):
    if not re.fullmatch('[0-9a-f]{64}',revision) or not hmac.compare_digest(revision,hashlib.sha256(data).hexdigest()):
        raise aaf_inspect.InspectorError('revision')
    if video==audio or not ID.fullmatch(video) or not ID.fullmatch(audio) or size not in SIZES:
        raise aaf_inspect.InspectorError('selection')
    report=aaf_inspect.inspect(data,offline=True)
    fps=report['fps'];clips=[]
    for kind,aid in [('video',video),('audio',audio)]:
        info=report['tracks'][kind]
        try:asset,_=read_asset(aid)
        except (ValueError,OSError) as exc:raise aaf_inspect.InspectorError('selection') from exc
        if kind=='video':
            valid=(asset.get('type')=='video' and not asset.get('hasAudio') and
                   asset.get('rgbVideoSource')=={'fps':fps,'frames':info['sourceTotal']})
        else:
            valid=asset.get('type')=='audio' and asset.get('aafPcmSource')=={'samples':info['sourceTotal']}
        if not valid:raise aaf_inspect.InspectorError(kind)
        unit=info['unit']*fps
        for cut in info.get('cuts',[info]):
            clips.append({'id':uuid.uuid4().hex,'kind':kind,'assetId':aid,'trackId':'aaf-'+kind,
                          'start':cut['offset']/unit,'duration':cut['length']/unit,'sourceIn':cut['sourceStart']/unit})
    width,height=map(int,size.split('x'))
    try:
        out=validate({'version':1,'id':uuid.uuid4().hex,'name':'AAF cuts','width':width,'height':height,'fps':fps,
                      'tracks':[{'id':'aaf-video','type':'visual'},{'id':'aaf-audio','type':'audio'}],
                      'assets':[{'id':video},{'id':audio}],'clips':clips})
    except ValueError as exc:raise aaf_inspect.InspectorError('selection') from exc
    if len(clips)!=len(out['clips']):raise aaf_inspect.InspectorError('timing')
    for original,checked in zip(clips,out['clips'],strict=True):
        if any(original[k]!=checked[k] for k in ('start','duration','sourceIn')):
            raise aaf_inspect.InspectorError('timing')
    return out
