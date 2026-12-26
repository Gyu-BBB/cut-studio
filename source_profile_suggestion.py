"""Explicit read-only suggestion for a deliberately bounded native source profile."""
import re
import subprocess
from fractions import Fraction
import fcpxml_opacity as existing
from source_technical import validated

PROFILES={(1920,1080,25),(720,1280,50)}
ERROR='지원되는 원본 네이티브 프로필을 확인하지 못했어요.'
ID=re.compile(r'[0-9a-f]{32}')

def request_id(raw):
    if type(raw)is not dict or set(raw)!={'assetId'} or type(raw['assetId'])is not str or not ID.fullmatch(raw['assetId']):
        raise ValueError(ERROR)
    return raw['assetId']

def candidate(asset):
    technical=validated(asset.get('sourceTechnical'))
    if (asset.get('type')!='video' or asset.get('hasAudio') is not False or not technical
        or technical['container'] not in ('mp4','mov') or technical['videoCodec'] not in ('h264','prores')
        or any(type(asset.get(k)) is not int for k in ('width','height'))
        or technical['declaredRate'] not in ('25/1','50/1')):
        raise ValueError(ERROR)
    fps=int(Fraction(technical['declaredRate']))
    profile=(asset['width'],asset['height'],fps)
    if profile not in PROFILES:raise ValueError(ERROR)
    return profile

def suggest(raw,media,ffprobe,validate,*,registry=existing.registry,probe=existing.probe_opacity_fd):
    aid=request_id(raw)
    try:
        # Reuse the exact existing held-file and bounded CFR proof, including
        # native square/progressive, time zero, no rotation, metadata/bytes
        # identity before and after, forced MOV demux and no external drefs.
        # It is stricter than a declared fps or ordinary registry hint.
        with registry(media,[aid],ffprobe,validate,probe) as (read,_,known,verify,paths):
            asset,_=read(aid)
            width,height,fps=candidate(asset)
            info=verify(aid,fps,(width,height))
            if info['streams'][0].get('side_data_list'):
                raise ValueError(ERROR)
            result={'assetId':aid,'profile':{'width':width,'height':height,'fps':fps}}
        return result
    except (ValueError,OSError,KeyError,TypeError,ZeroDivisionError,subprocess.SubprocessError):
        raise ValueError(ERROR) from None
