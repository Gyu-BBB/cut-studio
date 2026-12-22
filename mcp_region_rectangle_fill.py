"""GFX-12 exact recolor of an existing approved opaque PNG rectangle selection."""
from hashlib import sha256
from hmac import compare_digest
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip
from edit_split_copy import _reserved_ids
from mcp_range_plan_store import _signature,_source_metadata,_technical_fields
from mcp_read_store import READ_FLAGS,ReadFault,snapshot_revision
from mcp_solid_fill_color import GeneratedRasterCopyPublisher,valid as valid_color
from mcp_split_copy_store import _validated_result
from mcp_vector_rectangle_bounds import _aligned,_KEYS,checked as check_bounds
from native_tone import MAX_BYTES,MAX_EDGE,ToneError,decode,encode
from region_fill import normalize

DIGEST=re.compile(r'^[0-9a-f]{64}$')


def checked(project_id,clip_id,track_id,bounds,color_hex,source_sha256,expected_revision):
    request=check_bounds(project_id,clip_id,track_id,bounds,expected_revision)
    if not valid_color(color_hex):raise ReadFault('INVALID_REGION_RECT_COLOR')
    if type(source_sha256) is not str or not DIGEST.fullmatch(source_sha256):
        raise ReadFault('INVALID_REGION_RECT_DIGEST')
    return request


def _plan(store,request,bounds,color):
    summary,_,_,project=store._read(request['projectId'],include_project=True)
    if summary['revision']!=request['expectedRevision']:raise ReadFault('REVISION_MISMATCH')
    state,error=_checked_clip(project,request,set(request))
    if error:raise ReadFault(error['error']['code'])
    saved,revision,clip,track,clips,assets=state
    projected={k:v for k,v in clip.items() if k!='regionDocument'}
    if error:=ordinary_visual_error(saved,projected,track,{**clips,clip['id']:projected},assets,kinds=('image',)):
        code=error['error']['code']
        raise ReadFault('REGION_RECT_COMPOSITE_UNSUPPORTED' if code=='OPACITY_COMPOSITE_UNSUPPORTED' else code)
    if (track.get('muted') or len(assets)!=2 or any(c['kind']!='text' and c['id']!=clip['id'] for c in clips.values())
        or any(c.get('trackMatte') for c in clips.values())):
        raise ReadFault('REGION_RECT_SCOPE_UNSUPPORTED')
    raster=assets[clip['assetId']]
    try:doc=normalize(clip.get('regionDocument'),raster,assets)
    except ValueError:raise ReadFault('REGION_RECT_UNAVAILABLE') from None
    source=assets[doc['originalId']];w,h=source['width'],source['height']
    if doc['mode']!='rectangle' or doc['invert'] or doc['vertices'] or not valid_color(doc['color']) or max(w,h)>MAX_EDGE:
        raise ReadFault('REGION_RECT_UNAVAILABLE')
    saved_bounds={k:round(value*10_000) for k,value in zip(_KEYS,doc['bounds'])}
    if any(saved_bounds[k]/10_000!=v for k,v in zip(_KEYS,doc['bounds'])) or not _aligned(saved_bounds,w,h):
        raise ReadFault('REGION_RECT_OFF_PIXEL_GRID')
    if saved_bounds!=bounds:raise ReadFault('REGION_RECT_BOUNDS_CANNOT_CHANGE')
    if doc['color']==color:raise ReadFault('REGION_RECT_NO_CHANGE')
    return (saved,clip,raster,source,doc),{'ok':True,'kind':'region_rectangle_fill_preview','projectId':saved['id'],
        'revision':revision,'clipId':clip['id'],'trackId':track['id'],'bounds':saved_bounds,
        'beforeColorHex':doc['color'],'targetColorHex':color,'width':w,'height':h,'filesVerified':False}


def preview_saved(store,project_id,clip_id,track_id,bounds,color_hex,source_sha256,expected_revision):
    request=checked(project_id,clip_id,track_id,bounds,color_hex,source_sha256,expected_revision)
    with store._lock:
        return _plan(store,request,bounds,color_hex)[1]


def _registered_png(fd,asset,digest=None,*,opaque=True,max_edge=MAX_EDGE,max_pixels=MAX_EDGE**2,error_tag="REGION_RECT"):
    aid=asset['id'];stem=aid+'.png';side=aid+'.json'
    side_stat=os.stat(side,dir_fd=fd,follow_symlinks=False)
    meta=_source_metadata(fd,aid)
    if (meta.get('filename')!=stem or _technical_fields(meta)!=_technical_fields(asset)
        or meta.get('hasAudio') is not False or any(meta.get(k)!=asset.get(k) for k in ('sourceMetadata','sourceColor'))
        or {'previewFilename','previewUrl','colorConversion','nativeHdr10'}&meta.keys()):
        raise ReadFault(error_tag+'_SOURCE_METADATA_MISMATCH')
    st=os.stat(stem,dir_fd=fd,follow_symlinks=False)
    if (not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_uid!=os.geteuid()
        or not 0<st.st_size<=MAX_BYTES):raise ReadFault(error_tag+'_SOURCE_UNAVAILABLE')
    with os.fdopen(os.open(stem,READ_FLAGS,dir_fd=fd),'rb') as stream:
        if _signature(os.fstat(stream.fileno()))!=_signature(st):raise ReadFault(error_tag+'_SOURCE_CHANGED')
        raw=stream.read(MAX_BYTES+1)
        if len(raw)!=st.st_size or _signature(os.fstat(stream.fileno()))!=_signature(st):raise ReadFault(error_tag+'_SOURCE_CHANGED')
    if digest is not None and not compare_digest(sha256(raw).hexdigest(),digest):
        raise ReadFault(error_tag+'_SOURCE_DIGEST_MISMATCH')
    try:w,h,profile,pixels=decode(raw,max_edge=max_edge,max_pixels=max_pixels)
    except ToneError:raise ReadFault(error_tag+'_SOURCE_UNSUPPORTED_PNG') from None
    if (w,h)!=(asset['width'],asset['height']) or (opaque and any(a!=255 for a in pixels[3::4])):
        raise ReadFault(error_tag+'_SOURCE_NOT_OPAQUE')
    return (w,h,profile,pixels),{stem:_signature(st),side:_signature(side_stat)}


def _recolor(w,h,pixels,bounds,color):
    x,y,width,height=(bounds[k]*side//10_000 for k,side in zip(_KEYS,(w,h,w,h)))
    band=(bytes.fromhex(color[1:])+b'\xff')*width
    out=bytearray(pixels)
    for row in range(y,y+height):
        offset=(row*w+x)*4
        out[offset:offset+len(band)]=band
    return bytes(out)


class ApprovedRegionRectangleFillCopyStore(GeneratedRasterCopyPublisher):
    """One exact recolor of the original covered rectangle, then private project publication."""
    _media_error_tag='REGION_RECT'

    def __init__(self,data_root,approval):
        checked(*approval)
        super().__init__(data_root,pin_media=True)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        pid,cid,tid,bounds,color,digest,rev=approval
        self._approval=(pid,cid,tid,bounds.copy(),color,digest,rev)
        self._used=False

    def apply(self,project_id,clip_id,track_id,bounds,color_hex,source_sha256,expected_revision):
        request=checked(project_id,clip_id,track_id,bounds,color_hex,source_sha256,expected_revision)
        if (project_id,clip_id,track_id,bounds,color_hex,source_sha256,expected_revision)!=self._approval:
            raise ReadFault('REGION_RECT_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            (project,clip,raster,source,doc),plan=_plan(self,request,bounds,color_hex)
            try:
                fd=self._media_fd
                (w,h,profile,pixels),signatures=_registered_png(fd,source,source_sha256)
                (_,_,_,old),old_signatures=_registered_png(fd,raster)
                signatures.update(old_signatures)
                if _recolor(w,h,pixels,bounds,doc['color'])!=old:raise ReadFault('REGION_RECT_RASTER_MISMATCH')
                pid,aid=uuid4().hex,uuid4().hex
                if pid==aid or _reserved_ids(project).intersection((pid,aid)):raise ReadFault('ID_COLLISION')
                from server import store_media
                with tempfile.TemporaryDirectory(prefix='cut-region-rect-') as td:
                    temp=Path(td);rendered=temp/'generated.png'
                    raw=encode(w,h,profile,_recolor(w,h,pixels,bounds,color_hex));rendered.write_bytes(raw)
                    asset=store_media(rendered,aid,'선택 영역 채우기.png',media_dir=temp,source_ext='.png')
                    png=(temp/(aid+'.png')).read_bytes();sidecar=(temp/(aid+'.json')).read_bytes()
                    if (png!=raw or not 0<len(sidecar)<=64*1024 or
                        (asset['type'],asset['width'],asset['height'],asset['hasAudio'])!=('image',w,h,False)
                        or asset.get('previewUrl')):
                        raise ReadFault('REGION_RECT_GENERATION_FAILED')
                    project['id']=pid;project['assets']=[source,asset]
                    clip['assetId']=aid
                    clip['regionDocument']=normalize(doc|{'color':color_hex},asset,{source['id']:source,aid:asset})
                    media_bin=project.get('mediaBin')
                    assignments=media_bin.get('assignments') if type(media_bin) is dict else None
                    if type(assignments) is dict and raster['id'] in assignments:
                        assignments[aid]=assignments.pop(raster['id'])
                    result,payload=_validated_result(plan|{'kind':'region_rectangle_fill_copy','projectId':pid,
                        'sourceProjectId':project_id,'sourceRevision':expected_revision,'filesVerified':True,
                        'revision':snapshot_revision(project),'project':project})
                    if any(_signature(os.stat(n,dir_fd=fd,follow_symlinks=False))!=v for n,v in signatures.items()):
                        raise ReadFault('REGION_RECT_SOURCE_CHANGED')
                    self._publish_generated(png,sidecar,aid,payload,pid,project_id,expected_revision)
            except ReadFault:raise
            except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError):
                raise ReadFault('REGION_RECT_GENERATION_FAILED') from None
            return {key:value for key,value in result.items() if key!='project'}
