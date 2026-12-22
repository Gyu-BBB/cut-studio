"""GFX-13 exact native pixel-aligned filled rectangle geometry in private copies."""
import os
from pathlib import Path
import struct
import subprocess
import tempfile
from uuid import uuid4
import zlib

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip
from edit_split_copy import _reserved_ids
from mask_compound import _chunk
from mcp_read_store import REVISION,ReadFault,_id,snapshot_revision
from mcp_solid_fill_color import GeneratedRasterCopyPublisher,_registered_original,valid as valid_color
from mcp_split_copy_store import _validated_result
from vector_shapes import normalize

_KEYS=('x','y','width','height')
_FIELDS={'projectId','clipId','trackId','expectedRevision'}
_GRID=10_000
_MAX_PIXELS=4_000_000


def checked(project_id,clip_id,track_id,bounds,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if (type(bounds) is not dict or set(bounds)!=set(_KEYS)
        or any(type(bounds[k]) is not int or not 0<=bounds[k]<=_GRID for k in _KEYS)
        or min(bounds['width'],bounds['height'])<100
        or any(bounds[axis]+bounds[side]>_GRID for axis,side in (('x','width'),('y','height')))):
        raise ReadFault('INVALID_VECTOR_RECT_BOUNDS')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'expectedRevision':expected_revision}


def _aligned(bounds,w,h):
    return all(bounds[k]*side%_GRID==0 for k,side in zip(_KEYS,(w,h,w,h)))


def _plan(store,request,bounds):
    summary,_,_,project=store._read(request['projectId'],include_project=True)
    if summary['revision']!=request['expectedRevision']:raise ReadFault('REVISION_MISMATCH')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:raise ReadFault(error['error']['code'])
    saved,revision,clip,track,clips,assets=state
    projected={k:v for k,v in clip.items() if k!='vectorDocument'}
    if error:=ordinary_visual_error(saved,projected,track,{**clips,clip['id']:projected},assets,kinds=('image',)):
        code=error['error']['code']
        raise ReadFault('VECTOR_RECT_COMPOSITE_UNSUPPORTED' if code=='OPACITY_COMPOSITE_UNSUPPORTED' else code)
    if (track.get('muted') or len(assets)!=1 or any(c['kind']!='text' and c['id']!=clip['id'] for c in clips.values())
        or any(c.get('trackMatte') for c in clips.values())):
        raise ReadFault('VECTOR_RECT_SCOPE_UNSUPPORTED')
    source=assets[clip['assetId']]
    try:doc=normalize(clip.get('vectorDocument'),source)
    except ValueError:raise ReadFault('VECTOR_RECT_UNAVAILABLE') from None
    w,h=doc['width'],doc['height']
    if doc['kind']!='rectangle' or doc['stroke'] is not None or not valid_color(doc['fill']) or not doc['closed'] or w*h>_MAX_PIXELS:
        raise ReadFault('VECTOR_RECT_UNAVAILABLE')
    old={k:round(value*_GRID) for k,value in zip(_KEYS,doc['bounds'])}
    if (any(old[k]/_GRID!=v for k,v in zip(_KEYS,doc['bounds'])) or not _aligned(old,w,h)
        or not _aligned(bounds,w,h)):
        raise ReadFault('VECTOR_RECT_OFF_PIXEL_GRID')
    if old==bounds:raise ReadFault('VECTOR_RECT_NO_CHANGE')
    return (saved,clip,source,doc),{'ok':True,'kind':'vector_rectangle_bounds_preview','projectId':saved['id'],
            'revision':revision,'clipId':clip['id'],'trackId':track['id'],'beforeBounds':old,'targetBounds':bounds,
            'width':w,'height':h}


def preview_saved(store,project_id,clip_id,track_id,bounds,expected_revision):
    request=checked(project_id,clip_id,track_id,bounds,expected_revision)
    with store._lock:
        return _plan(store,request,bounds)[1]


def _png(width,height,bounds,color):
    x,y,w,h=(bounds[k]*side//_GRID for k,side in zip(_KEYS,(width,height,width,height)))
    outside=b'\x00'*(width*4+1);fill=b'\x00'*(x*4+1)+(bytes.fromhex(color[1:])+b'\xff')*w+b'\x00'*((width-x-w)*4)
    comp=zlib.compressobj(3)
    blocks=[comp.compress(fill if y<=row<y+h else outside) for row in range(height)]
    blocks.append(comp.flush())
    return (b'\x89PNG\r\n\x1a\n'+_chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,6,0,0,0))+
            _chunk(b'IDAT',b''.join(blocks))+_chunk(b'IEND',b''))


class ApprovedVectorRectangleBoundsCopyStore(GeneratedRasterCopyPublisher):
    """Publish a derived rectangle raster and its metadata before the new private project."""
    _media_error_tag='VECTOR_RECT'

    def __init__(self,data_root,approval):
        checked(*approval)
        super().__init__(data_root,pin_media=True)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        pid,cid,tid,bounds,rev=approval
        self._approval=(pid,cid,tid,bounds.copy(),rev)
        self._used=False

    def apply(self,project_id,clip_id,track_id,bounds,expected_revision):
        request=checked(project_id,clip_id,track_id,bounds,expected_revision)
        if (project_id,clip_id,track_id,bounds,expected_revision)!=self._approval:
            raise ReadFault('VECTOR_RECT_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            (project,clip,source,doc),plan=_plan(self,request,bounds)
            try:
                try:_registered_original(self._media_fd,source)
                except ReadFault:raise ReadFault('VECTOR_RECT_ORIGINAL_UNAVAILABLE') from None
                pid,aid=uuid4().hex,uuid4().hex
                if pid==aid or _reserved_ids(project).intersection((pid,aid)):raise ReadFault('ID_COLLISION')
                from server import store_media
                with tempfile.TemporaryDirectory(prefix='cut-vector-rect-') as td:
                    temp=Path(td);rendered=temp/'generated.png'
                    raw=_png(doc['width'],doc['height'],bounds,doc['fill']);rendered.write_bytes(raw)
                    asset=store_media(rendered,aid,'벡터 도형.png',media_dir=temp,source_ext='.png')
                    png=(temp/(aid+'.png')).read_bytes();sidecar=(temp/(aid+'.json')).read_bytes()
                    if (png!=raw or not 0<len(sidecar)<=64*1024 or
                        (asset['type'],asset['width'],asset['height'],asset['hasAudio'])!=('image',doc['width'],doc['height'],False)
                        or asset.get('previewUrl')):
                        raise ReadFault('VECTOR_RECT_GENERATION_FAILED')
                    project['id']=pid;project['assets']=[asset]
                    clip['assetId']=aid
                    clip['vectorDocument']=normalize(doc|{'bounds':[bounds[k]/_GRID for k in _KEYS]},asset)
                    media_bin=project.get('mediaBin')
                    assignments=media_bin.get('assignments') if type(media_bin) is dict else None
                    if type(assignments) is dict and source['id'] in assignments:
                        assignments[aid]=assignments.pop(source['id'])
                    result,payload=_validated_result(plan|{'kind':'vector_rectangle_bounds_copy','projectId':pid,
                        'sourceProjectId':project_id,'sourceRevision':expected_revision,
                        'revision':snapshot_revision(project),'project':project})
                    self._publish_generated(png,sidecar,aid,payload,pid,project_id,expected_revision)
            except ReadFault:raise
            except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError):
                raise ReadFault('VECTOR_RECT_GENERATION_FAILED') from None
            return {key:value for key,value in result.items() if key!='project'}
