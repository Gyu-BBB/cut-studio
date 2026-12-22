"""Bounded format facts from the original registration probe, never user tags."""
from fractions import Fraction
import re

CONTAINERS=frozenset({'mov','mp4','mxf','unknown'})
CODECS=frozenset({'h264','hevc','prores','mpeg2video','unknown'})
PROFILES={
    'h264':{'High':'high','Main':'main','Baseline':'baseline','Constrained Baseline':'baseline'},
    'hevc':{'Main':'main','Main 10':'main10'},
    'prores':{'Proxy':'proxy','LT':'lt','Standard':'standard','HQ':'hq','4444':'4444','XQ':'xq'},
    'mpeg2video':{'4:2:2':'422','Main':'main'},
    'unknown':{},
}
AUDIO=frozenset({'aac','pcm_s16le','pcm_s16be','pcm_s24le','pcm_s24be','pcm_s32le','mp3','opus','unknown'})
RATIONAL=re.compile(r'[1-9][0-9]{0,6}/[1-9][0-9]{0,6}')
FIELDS={'container','videoCodec','videoProfile','declaredRate','clockStatus','audioTrackCount','audioCodecs'}


def _safe(token,values):
    return token if isinstance(token,str) and token in values else 'unknown'


def _rate(value):
    if not isinstance(value,str) or not RATIONAL.fullmatch(value):return None
    fraction=Fraction(value)
    return str(fraction.numerator)+'/'+str(fraction.denominator) if 1<=fraction<=240 else None


def from_probe(doc,video,suffix):
    fmt=doc.get('format',{})
    names=fmt.get('format_name','').split(',')
    brand=fmt.get('tags',{}).get('major_brand','')
    if suffix=='.mov' and 'mov' in names and brand=='qt  ':container='mov'
    elif suffix in {'.mp4','.m4v'} and 'mp4' in names and brand in {'isom','iso2','mp41','mp42','avc1','hvc1','M4V '}:container='mp4'
    elif suffix=='.mxf' and 'mxf' in names:container='mxf'
    else:container='unknown'
    codec=_safe(video.get('codec_name'),CODECS)
    profile=PROFILES[codec].get(video.get('profile'),'unknown')
    clock=video.get('time_base')
    clock_ok=isinstance(clock,str) and bool(re.fullmatch(r'1/[1-9][0-9]{0,6}',clock))
    aud=[row for row in doc.get('streams',[]) if row.get('codec_type')=='audio']
    return {'container':container,'videoCodec':codec,'videoProfile':profile,
            'declaredRate':_rate(video.get('avg_frame_rate')),
            'clockStatus':'timescale_reported' if clock_ok else 'unknown',
            'audioTrackCount':min(32,len(aud)),
            'audioCodecs':sorted({_safe(row.get('codec_name'),AUDIO) for row in aud[:32]})}


def validated(raw):
    if type(raw) is not dict or set(raw)!=FIELDS:return None
    container,codec,profile,rate,clock,total,audio=(
        raw[key] for key in ('container','videoCodec','videoProfile','declaredRate','clockStatus','audioTrackCount','audioCodecs'))
    if not all(isinstance(k,str) for k in (container,codec,profile,clock)):return None
    if (container not in CONTAINERS or codec not in CODECS
        or (profile!='unknown' and profile not in PROFILES[codec].values())
        or (rate is not None and (not isinstance(rate,str) or _rate(rate)!=rate))
        or clock not in ('timescale_reported','unknown') or type(total) is not int or not 0<=total<=32
        or type(audio) is not list or len(audio)>total or bool(audio)!=bool(total)
        or any(not isinstance(k,str) or k not in AUDIO for k in audio)
        or audio!=sorted(set(audio))):
        return None
    return dict(raw)
