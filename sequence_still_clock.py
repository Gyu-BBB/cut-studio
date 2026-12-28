"""Narrow integer program clock admission for ordinary PNG still sequence layers."""
import math

BASE=frozenset(('id','trackId','kind','assetId','start','duration','sourceIn',
    'x','y','scale','opacity','rotation','volume','brightness','contrast','saturation',
    'cropLeft','cropRight','cropTop','cropBottom','maskShape','maskX','maskY','maskWidth',
    'maskHeight','maskFeather','maskInvert','fadeIn','fadeOut','audioFadeIn','audioFadeOut',
    'endX','endY'))
NEUTRAL={'sourceIn':0,'x':.5,'y':.5,'scale':1,'opacity':1,'rotation':0,
         'brightness':0,'contrast':1,'saturation':1,'cropLeft':0,'cropRight':0,
         'cropTop':0,'cropBottom':0,'maskFeather':0,'fadeIn':0,'fadeOut':0,
         'audioFadeIn':0,'audioFadeOut':0}
ROOT_SPECIAL=frozenset(('trackAdjustment','trackColorAdjustment','trackGroups','nestedTimeline',
                        'schema','stillWorkingColor'))

def eligible(c,a,p,*,sequence,isolated,transitions,adjustments,mattes):
    # Only the documented normalized clip shape. Any effect, retime,
    # mask path/key, LUT, linked-source or other future field stays on the
    # existing sequence path; no existing opaque render lane changes.
    if (not sequence or isolated or transitions or adjustments or mattes
            or type(c)is not dict or type(a)is not dict or type(p)is not dict
            or ROOT_SPECIAL.intersection(p) or set(c)!=BASE or c['kind']!='image'
            or a.get('type')!='image' or not isinstance(a.get('name'),str)
            or not a['name'].lower().endswith('.png')
            or any(k in a for k in ('nativeHdr10','colorConversion'))
            or a.get('id')!=c['assetId'] or a.get('hasAudio') is not False):
        return False
    if (any(type(c[k]) not in (int,float) or c[k]!=v for k,v in NEUTRAL.items())
            or c['maskShape']!='none' or c['maskInvert'] is not False
            or c['endX'] is not None or c['endY'] is not None):
        return False
    tracks=p.get('tracks')
    if (type(tracks)is not list or any(type(t)is not dict or 'role' in t or 'psdRaster' in t for t in tracks)
            or not any(t.get('id')==c['trackId'] and t.get('type')=='visual' for t in tracks)):
        return False
    fps=p.get('fps')
    if type(fps)is not int or fps not in (24,25,30,50,60):return False
    def frame(v):
        if type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1800:return None
        n=round(v*fps)
        return n if abs(v*fps-n)<=1e-6 else None
    first,count=frame(c['start']),frame(c['duration'])
    return first is not None and count is not None and 1<=count and first+count<=1800*fps


TITLE_BASE=(BASE-frozenset(('assetId','maskFeather','maskInvert')))|frozenset(
    ('text','fontSize','fontFamily','textAlign','lineSpacing','color'))
TITLE_NEUTRAL={k:v for k,v in NEUTRAL.items() if k!='maskFeather'}|{'volume':1}

def title_frames(c,p,*,sequence,isolated,transitions,adjustments,mattes):
    """Exact half-open program ticks for a normalized ordinary native title.

    Unknown or special fields stay on the prior renderer path. No change
    to other formats, still assets, typography, compositing or animation.
    """
    if (not sequence or isolated or transitions or adjustments or mattes
            or type(c)is not dict or type(p)is not dict or ROOT_SPECIAL.intersection(p)
            or set(c)!=TITLE_BASE or c['kind']!='text'):
        return None
    if (any(type(c[k]) not in (int,float) or c[k]!=v for k,v in TITLE_NEUTRAL.items())
            or c['maskShape']!='none' or c['endX'] is not None or c['endY'] is not None
            or type(c['text']) is not str or not 0<len(c['text'])<=240
            or type(c['fontFamily']) is not str or not 0<len(c['fontFamily'])<=80
            or type(c['fontSize']) is not int or not 16<=c['fontSize']<=240
            or c['textAlign'] not in ('left','center','right')
            or type(c['lineSpacing']) is not int or not 0<=c['lineSpacing']<=120
            or type(c['color']) is not str or len(c['color'])!=7 or c['color'][0]!='#'
            or any(k not in '0123456789abcdefABCDEF' for k in c['color'][1:])):
        return None
    tracks=p.get('tracks')
    if (type(tracks)is not list or any(type(t)is not dict or 'role' in t or 'psdRaster' in t for t in tracks)
            or not any(t.get('id')==c['trackId'] and t.get('type')=='visual' for t in tracks)):
        return None
    fps=p.get('fps')
    if type(fps)is not int or fps not in (24,25,30,50,60):return None
    def frame(v):
        if type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1800:return None
        n=round(v*fps)
        return n if abs(v*fps-n)<=1e-6 else None
    first,count=frame(c['start']),frame(c['duration'])
    if first is None or count is None or count<1 or first+count>1800*fps:return None
    return first,count
