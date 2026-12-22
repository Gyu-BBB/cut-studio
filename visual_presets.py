
"""Portable, data-only visual effect presets. Never opens a supplied path."""
from __future__ import annotations
import hashlib, math, re, os, stat, uuid, contextlib
from motion import normalize_motion
from transform_keys import normalize_transform_keys
from lut_io import parse_cube

SCHEMA='cut-studio.visual-preset'
RANGES={'x':(0,1,.5),'y':(0,1,.5),'endX':(0,1,None),'endY':(0,1,None),
        'rotation':(-180,180,0),'scale':(.05,4,1),'opacity':(0,1,1),
        'brightness':(-.5,.5,0),'contrast':(.5,1.5,1),'saturation':(0,2,1),
        'cropLeft':(0,.45,0),'cropRight':(0,.45,0),'cropTop':(0,.45,0),'cropBottom':(0,.45,0)}
MAX_CUBE=1_300_000
MAX_PAYLOAD=2*1024**2

def label(v,fallback):
    if not isinstance(v,str):return fallback
    return ''.join(ch for ch in v if ch.isprintable()).strip()[:80] or fallback

def clean_settings(raw, normalize_effects, strict=False):
    if not isinstance(raw,dict):raise ValueError('지원하지 않는 프리셋 형식이에요.')
    keys=set(RANGES)|{'effects','motionKeys','transformKeys'}
    if strict and set(raw)-keys:raise ValueError('프리셋에 지원하지 않는 항목이 있어요.')
    result={}
    for k,(lo,hi,default) in RANGES.items():
        v=raw.get(k,default)
        if v is None and default is None:result[k]=None;continue
        if type(v) not in (int,float) or not lo<=v<=hi or not math.isfinite(v):
            raise ValueError('프리셋의 설정값이 허용 범위를 넘어요.')
        result[k]=v
    for k,norm,empty in [('effects',normalize_effects,[]),('motionKeys',normalize_motion,[]),('transformKeys',normalize_transform_keys,{})]:
        original=raw.get(k,empty)
        clean=norm(original)
        if strict and clean!=original:
            raise ValueError('프리셋에 지원하지 않는 항목이 있어요.')
        if k=='effects' and isinstance(original,list) and len(clean)!=len(original):
            raise ValueError('프리셋에 지원하지 않는 항목이 있어요.')
        result[k]=clean
    return result

def read_lut(id_,data):
    if not isinstance(id_,str) or not re.fullmatch(r'[0-9a-f]{64}',id_):
        raise ValueError('프리셋의 LUT를 찾지 못했어요.')
    p=data/'luts'/(id_+'.cube')
    if p.is_symlink() or not p.is_file() or p.stat().st_size>MAX_CUBE:
        raise ValueError('프리셋의 LUT를 찾지 못했어요.')
    return p.read_text(encoding='ascii')

def canonical_cube(text):
    if not isinstance(text,str) or len(text)>MAX_CUBE:raise ValueError('프리셋에 포함된 LUT가 너무 커요.')
    size,rows=parse_cube(text)
    return 'LUT_3D_SIZE '+str(size)+'\n'+'\n'.join(' '.join(f'{v:.8f}' for v in row) for row in rows)+'\n'

def release_label(value):
    if type(value) is not int or not 1<=value<=9999:
        raise ValueError('프리셋 개정 번호는 1~9999 사이 정수여야 해요.')
    return value

def export_preset(payload, data, normalize_effects):
    if not isinstance(payload,dict) or not isinstance(payload.get('clip'),dict):
        raise ValueError('지원하지 않는 프리셋 형식이에요.')
    c=payload['clip']
    if c.get('kind') not in ('image','video'):
        raise ValueError('사진이나 영상 클립을 선택하세요.')
    preset={'schema':SCHEMA,'version':1,'name':label(payload.get('name'),'Cut Studio preset'),
            'settings':clean_settings(c,normalize_effects)}
    if 'release' in payload:preset['release']=release_label(payload['release'])
    if c.get('lutId'):
        preset['lut']={'name':label(c.get('lutName'),'LUT'),'cube':canonical_cube(read_lut(c['lutId'],data))}
    return preset

class EmbeddedLutIssue(ValueError):
    def __init__(self,message,reason):
        super().__init__(message)
        self.reason=reason


def validate_preset(preset, normalize_effects):
    if (not isinstance(preset,dict) or preset.get('schema')!=SCHEMA or type(preset.get('version')) is not int
        or preset['version']!=1 or set(preset)-{'schema','version','name','settings','lut','release'}):
        raise ValueError('지원하지 않는 프리셋 형식이에요.')
    settings=clean_settings(preset.get('settings'),normalize_effects,strict=True)
    lut=preset.get('lut')
    if lut is not None:
        if not isinstance(lut,dict) or set(lut)!={'name','cube'}:
            reason='missing_embedded_lut' if isinstance(lut,dict) and 'cube' not in lut else 'invalid_embedded_lut'
            raise EmbeddedLutIssue('지원하지 않는 프리셋 형식이에요.',reason)
        try:cube=canonical_cube(lut['cube'])
        except ValueError as exc:
            value=lut['cube']
            reason='missing_embedded_lut' if value is None or type(value) is str and not value.strip() else 'invalid_embedded_lut'
            raise EmbeddedLutIssue(str(exc),reason) from None
        lut={'name':label(lut['name'],'LUT'),'cube':cube}
    return {'name':label(preset.get('name'),'Cut Studio preset'),'settings':settings,'lut':lut,
            'release':release_label(preset['release']) if 'release' in preset else None}

def lut_digest(valid):
    return hashlib.sha256(valid['lut']['cube'].encode('ascii')).hexdigest() if valid['lut'] else None


def check_summary(preset,normalize_effects):
    """The native file chooser and MCP both use this read-only preview."""
    valid=validate_preset(preset,normalize_effects);cfg=valid['settings']
    return {'name':valid['name'],'release':valid['release'],'effects':len(cfg['effects']),
            'motion':len(cfg['motionKeys']),'transform':sum(len(items) for items in cfg['transformKeys'].values()),
            'lut':bool(valid['lut']),'lutDigest':lut_digest(valid)}


def _install_lut(path,payload,key):
    issue='저장된 LUT의 무결성이 맞지 않아 프리셋을 적용하지 않았어요.'
    if path.is_symlink():
        raise ValueError(issue)
    path.mkdir(exist_ok=True)
    dst=path/(key+'.cube')
    def verified():
        fd=os.open(dst,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,'rb') as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode) or f.read(len(payload)+1)!=payload:
                raise ValueError(issue)
    try:
        verified()
        return
    except FileNotFoundError:
        pass
    except OSError:
        raise ValueError(issue) from None
    temp=path/('.'+uuid.uuid4().hex+'.cube')
    try:
        with temp.open('xb') as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        try:
            # Publish only a complete new file. Never replace unexpected data
            # already present under this content-addressed name.
            os.link(temp,dst,follow_symlinks=False)
        except FileExistsError:
            verified()
    except OSError:
        raise ValueError(issue) from None
    finally:
        with contextlib.suppress(FileNotFoundError):temp.unlink()


def apply_preset(preset,data,normalize_effects):
    valid=validate_preset(preset,normalize_effects)
    patch=valid['settings']
    # Applying replaces the supported visual settings as a single operation.
    patch.update(lutId=None,lutName=None)
    if valid['lut']:
        payload=valid['lut']['cube'].encode('ascii')
        key=lut_digest(valid)
        _install_lut(data/'luts',payload,key)
        patch.update(lutId=key,lutName=valid['lut']['name'])
    return patch
