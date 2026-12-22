"""Native still-image hard shadow, currently implemented by the still compositor."""
import re

INVALID='이미지 레이어 그림자 설정이 올바르지 않아요.'
UNSUPPORTED='활성 이미지 그림자는 프레임 이미지에서만 지원해요. 영상·PNG 시퀀스를 내보내려면 그림자를 끄세요.'
EXCHANGE='편집 가능한 이미지 그림자는 교환 파일로 보낼 수 없어요.'
COLOR=re.compile(r'#[0-9a-fA-F]{6}')

def normalize(doc):
    if (type(doc) is not dict or set(doc)!={'version','enabled','color','opacity','x','y'}
        or type(doc['version']) is not int or doc['version']!=1 or type(doc['enabled']) is not bool
        or type(doc['color']) is not str or not COLOR.fullmatch(doc['color'])
        or type(doc['opacity']) is not int or not 0<=doc['opacity']<=100
        or any(type(doc[k]) is not int or not -256<=doc[k]<=256 for k in ('x','y'))):
        raise ValueError(INVALID)
    return {**doc,'color':doc['color'].lower()}

def active(clip):
    doc=clip.get('layerShadow')
    return bool(doc and doc['enabled'] and doc['opacity'])

def require_video_supported(project, region=None):
    muted={t['id'] for t in project['tracks'] if t['muted']}
    def intersects(c):
        if region is None:return True
        fps=project['fps']
        start=round(c['start']*fps)
        return start<region[1] and start+round(c['duration']*fps)>region[0]
    if any(active(c) and c['trackId'] not in muted and intersects(c) for c in project['clips']):
        raise ValueError(UNSUPPORTED)
