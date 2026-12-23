"""Prototype only: lossless v2 contract for a fresh creative alpha-mask timeline.

No server, editor or exchange endpoint is wired to this module. It rejects
everything except one independently registered protected source and a new
creative mask. The caller must attest protected-source registration by passing
the pinned metadata/token separately; this module performs no I/O.
"""
from __future__ import annotations

import hashlib
import json
import re

import mask_extent_workbench as core
from edit_preflight import _frame

SCHEMA='cut-studio.alpha-mask-extent-timeline.v2'
VERSION=2
FPS=30
PROJECT_SIZE=(1280,720)
MAX_START_FRAME=60
MAX_PROGRAM_FRAMES=120
ID=re.compile(r'[a-f0-9]{32}\Z',re.ASCII)
TOKEN=re.compile(r'[a-f0-9]{64}\Z',re.ASCII)
REVISION=re.compile(r'sha256:[a-f0-9]{64}\Z',re.ASCII)
PROJECT_KEYS={'schema','version','id','name','width','height','fps','tracks','assets','clips','markers','exportRange','alphaSourceBinding'}
TRACK_KEYS={'id','name','type','muted','locked'}
CLIP_KEYS={'id','trackId','assetId','kind','start','duration','sourceIn','maskShape','maskExtentKeys'}
BINDING_KEYS={'kind','assetId','sourceToken'}
SOURCE_FIELDS=('id','type','width','height','duration','hasAudio')
OUTPUT_KINDS={'native-preview','native-rgba-png-sequence'}

class TimelineExtentError(ValueError):
    """Safe fixed diagnostic; no source paths or labels in errors."""

def _need(ok,code='INVALID_ALPHA_EXTENT_TIMELINE'):
    if not ok:raise TimelineExtentError(code)

def _identifier(v):return type(v) is str and ID.fullmatch(v) is not None
def _token(v):return type(v) is str and TOKEN.fullmatch(v) is not None
def _name(v):return type(v) is str and 1<=len(v)<=80 and v==v.strip() and all(c.isprintable() for c in v)
def _integer(v,lo,hi):return type(v) is int and lo<=v<=hi

def _clone(value):
    try:return json.loads(json.dumps(value,allow_nan=False))
    except (TypeError,ValueError,RecursionError):raise TimelineExtentError('INVALID_ALPHA_EXTENT_TIMELINE') from None

def _public_asset(asset):
    _need(type(asset) is dict and all(k in asset for k in SOURCE_FIELDS) and _identifier(asset['id']),'ALPHA_EXTENT_SOURCE_SCOPE')
    result={k:asset[k] for k in SOURCE_FIELDS}
    if asset['type']=='video':result['reverseSource']=asset.get('reverseSource')
    return _clone(result)

def _canonical_revision(doc):
    return 'sha256:'+hashlib.sha256(json.dumps(doc,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()

def _bind(project,asset,token):
    _need(_token(token),'ALPHA_EXTENT_SOURCE_APPROVAL')
    binding=project['alphaSourceBinding']
    _need(type(binding) is dict and set(binding)==BINDING_KEYS
          and binding['kind']=='fresh-protected-creative-alpha-v1'
          and binding['assetId']==asset.get('id') and binding['sourceToken']==token,'ALPHA_EXTENT_SOURCE_APPROVAL')
    return _public_asset(asset)

def _workbench(project,asset):
    c=project['clips'][0]
    length=_frame(c['duration'],FPS);source=_frame(c['sourceIn'],FPS)
    _need(length is not None and source is not None,'ALPHA_EXTENT_CLOCK')
    raw=dict(schema=core.SCHEMA,version=1,id=project['id'],assetId=c['assetId'],width=asset['width'],height=asset['height'],
             fps=FPS,sourceInFrame=source,durationFrames=length,shape=c['maskShape'],keys=c['maskExtentKeys'])
    try:return core.validate(raw,asset)
    except core.ExtentError as e:raise TimelineExtentError(str(e)) from None

def validate_project(raw,*,protected_asset,source_token):
    """Validate the v2 project against separately attested protected metadata.

    Exact shape only. No ordinary timeline import, privacy/redaction effect,
    extant mask parameters, hidden source, crop, speed, feather, polarity,
    overlay, transition, duplicate, extra layers, or source URI allowed.
    """
    _need(type(raw) is dict and set(raw)==PROJECT_KEYS and raw['schema']==SCHEMA
          and type(raw['version']) is int and raw['version']==VERSION and _identifier(raw['id']) and _name(raw['name'])
          and all(type(raw[k]) is int for k in ('width','height','fps'))
          and (raw['width'],raw['height'])==PROJECT_SIZE and raw['fps']==FPS
          and raw['markers']==[] and type(raw['markers']) is list and raw['exportRange']=={} and type(raw['exportRange']) is dict)
    _need(type(protected_asset) is dict,'ALPHA_EXTENT_SOURCE_SCOPE')
    asset=_bind(raw,protected_asset,source_token)
    _need(type(raw['assets']) is list and len(raw['assets'])==1 and type(raw['assets'][0]) is dict
          and raw['assets'][0]==asset and set(raw['assets'][0])==set(asset),'ALPHA_EXTENT_SOURCE_SCOPE')
    # Equality of 1/True or 32/32.0 is not an exact metadata binding.
    _need(json.dumps(raw['assets'][0],sort_keys=True,allow_nan=False)==json.dumps(asset,sort_keys=True,allow_nan=False),'ALPHA_EXTENT_SOURCE_SCOPE')
    _need(type(raw['tracks']) is list and len(raw['tracks'])==1 and type(raw['clips']) is list and len(raw['clips'])==1)
    t,c=raw['tracks'][0],raw['clips'][0]
    _need(type(t) is dict and set(t)==TRACK_KEYS and _identifier(t['id']) and _name(t['name'])
          and t['type']=='visual' and t['muted'] is False and t['locked'] is False)
    _need(type(c) is dict and set(c)==CLIP_KEYS and _identifier(c['id']) and c['trackId']==t['id']
          and c['assetId']==asset['id'] and c['kind']==asset['type'] and len({c['id'],t['id'],asset['id'],raw['id']})==4,
          'ALPHA_EXTENT_CLIP_SCOPE')
    start=_frame(c['start'],FPS)
    _need(start is not None and 0<=start<=MAX_START_FRAME,'ALPHA_EXTENT_CLOCK')
    work=_workbench(raw,protected_asset)
    _need(start+work['durationFrames']<=MAX_PROGRAM_FRAMES,'ALPHA_EXTENT_CLOCK')
    result=_clone(raw)
    result['assets']=[asset]
    result['clips'][0].update(start=start/FPS,duration=work['durationFrames']/FPS,sourceIn=work['sourceInFrame']/FPS,
                             maskShape=work['shape'],maskExtentKeys=work['keys'])
    return result

def create_project(*,project_id,track_id,clip_id,name,protected_asset,source_token,source_in_frame,duration_frames,
                   shape,keys,approve,start_frame=0):
    """Fresh project constructor only; caller attests freshly staged source."""
    _need(approve is True and _token(source_token),'ALPHA_EXTENT_SOURCE_APPROVAL')
    _need(_integer(start_frame,0,MAX_START_FRAME) and _integer(source_in_frame,0,core.MAX_SOURCE_FRAMES-1)
          and _integer(duration_frames,2,core.MAX_FRAMES),'ALPHA_EXTENT_CLOCK')
    asset=_public_asset(protected_asset)
    raw=dict(schema=SCHEMA,version=VERSION,id=project_id,name=name,width=PROJECT_SIZE[0],height=PROJECT_SIZE[1],fps=FPS,
        tracks=[dict(id=track_id,name='Creative alpha',type='visual',muted=False,locked=False)],assets=[asset],
        clips=[dict(id=clip_id,trackId=track_id,assetId=asset['id'],kind=asset['type'],start=start_frame/FPS,
                    sourceIn=source_in_frame/FPS,duration=duration_frames/FPS,maskShape=shape,maskExtentKeys=keys)],
        markers=[],exportRange={},alphaSourceBinding=dict(kind='fresh-protected-creative-alpha-v1',assetId=asset['id'],sourceToken=source_token))
    return validate_project(raw,protected_asset=protected_asset,source_token=source_token)

def revision(project,*,protected_asset,source_token):
    return _canonical_revision(validate_project(project,protected_asset=protected_asset,source_token=source_token))

def _approved(project,protected_asset,source_token,expected_revision,approve):
    _need(approve is True and type(expected_revision) is str and REVISION.fullmatch(expected_revision),'ALPHA_EXTENT_APPROVAL_REQUIRED')
    doc=validate_project(project,protected_asset=protected_asset,source_token=source_token)
    _need(_canonical_revision(doc)==expected_revision,'ALPHA_EXTENT_REVISION_CHANGED')
    return doc

def apply_edit(project,request,*,protected_asset,source_token,expected_revision,approve):
    """Central command gate. Only mask keys, whole-clip move or rename.

    No arbitrary patch object; trim/split/delete/duplicate/retime/source/mask
    removal never become supported by a missing or ignored field.
    """
    doc=_approved(project,protected_asset,source_token,expected_revision,approve)
    _need(type(request) is dict,'ALPHA_EXTENT_EDIT_UNSUPPORTED')
    action=request.get('action')
    if action=='extent' and set(request)=={'action','shape','keys'}:
        doc['clips'][0].update(maskShape=request['shape'],maskExtentKeys=request['keys'])
    elif action=='move' and set(request)=={'action','startFrame'}:
        _need(_integer(request['startFrame'],0,MAX_START_FRAME),'ALPHA_EXTENT_CLOCK')
        doc['clips'][0]['start']=request['startFrame']/FPS
    elif action=='rename' and set(request)=={'action','name'}:
        doc['name']=request['name']
    else:raise TimelineExtentError('ALPHA_EXTENT_EDIT_UNSUPPORTED')
    return validate_project(doc,protected_asset=protected_asset,source_token=source_token)

def sample_project_frame(project,frame,*,protected_asset,source_token):
    """Map native integer timeline frame to local mask frame/source ordinal."""
    doc=validate_project(project,protected_asset=protected_asset,source_token=source_token)
    _need(_integer(frame,0,MAX_PROGRAM_FRAMES-1),'ALPHA_EXTENT_CLOCK')
    c=doc['clips'][0];start=_frame(c['start'],FPS);work=_workbench(doc,protected_asset)
    local=frame-start
    if not 0<=local<work['durationFrames']:return None
    return dict(projectFrame=frame,localFrame=local,sourceFrame=0 if c['kind']=='image' else work['sourceInFrame']+local,
                shape=work['shape'],**core.sample(work,local))

def plan_output(project,kind,*,protected_asset,source_token,expected_revision,approve):
    """Explicit future renderer allowlist. Never produces media or exchange."""
    doc=_approved(project,protected_asset,source_token,expected_revision,approve)
    _need(type(kind) is str and kind in OUTPUT_KINDS,'ALPHA_EXTENT_OUTPUT_UNSUPPORTED')
    work=_workbench(doc,protected_asset);start=_frame(doc['clips'][0]['start'],FPS)
    return dict(kind=kind,projectId=doc['id'],revision=expected_revision,fps=FPS,width=doc['width'],height=doc['height'],
        startFrame=start,endFrameExclusive=start+work['durationFrames'],sourceInFrame=work['sourceInFrame'],workbench=work,
        sourceFileChecked=False,renderCreated=False)
