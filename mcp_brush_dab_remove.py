"""GFX-05: remove only an isolated painted dab from transparent native artwork."""
from math import ceil,floor
import os
from pathlib import Path
import subprocess
import tempfile
from uuid import uuid4

from brush_strokes import normalize
from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip
from edit_split_copy import _reserved_ids
from mcp_range_plan_store import _signature
from mcp_read_store import REVISION,ReadFault,_id,snapshot_revision
from mcp_region_rectangle_fill import DIGEST,_registered_png
from mcp_solid_fill_color import GeneratedRasterCopyPublisher
from mcp_split_copy_store import _validated_result
from native_tone import encode

MAX_EDGE=1280
MAX_PIXELS=1280*720


def checked(project_id,clip_id,track_id,stroke_number,source_sha256,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):raise ReadFault('INVALID_REVISION')
    if type(stroke_number) is not int or not 1<=stroke_number<=8:
        raise ReadFault('BRUSH_DAB_INVALID_NUMBER')
    if type(source_sha256) is not str or not DIGEST.fullmatch(source_sha256):
        raise ReadFault('BRUSH_DAB_INVALID_DIGEST')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'expectedRevision':expected_revision}


def _bounds(stroke,w,h):
    # A single built-in dab occupies at most its width in both axes. Include a
    # two-pixel border for subpixel coverage; require full disjointness anyway.
    if stroke['erase'] or len(stroke['points'])!=1 or not stroke.get('tip') or 'bitmap' in stroke['tip']:
        raise ReadFault('BRUSH_DAB_UNSUPPORTED_STROKE')
    x,y,_=stroke['points'][0];r=stroke['width']/2+2
    return max(0,floor(x-r)),max(0,floor(y-r)),min(w,ceil(x+r)),min(h,ceil(y+r))


def _artwork(store,request,*,minimum=2):
    summary,_,_,project=store._read(request['projectId'],include_project=True)
    if summary['revision']!=request['expectedRevision']:raise ReadFault('REVISION_MISMATCH')
    state,error=_checked_clip(project,request,set(request))
    if error:raise ReadFault(error['error']['code'])
    saved,revision,clip,track,clips,assets=state
    editable={k:v for k,v in clip.items() if k!='brushDocument'}
    if ordinary_visual_error(saved,editable,track,{clip['id']:editable},assets,kinds=('image',)):
        raise ReadFault('BRUSH_DAB_COMPOSITE_UNSUPPORTED')
    if track.get('muted') or len(clips)!=1 or len(assets)!=1:
        raise ReadFault('BRUSH_DAB_ONLY_TRANSPARENT_ARTWORK')
    asset=assets[clip['assetId']]
    try:doc=normalize(clip.get('brushDocument'),asset)
    except ValueError:raise ReadFault('BRUSH_DAB_DOCUMENT_UNAVAILABLE') from None
    w,h=doc['width'],doc['height']
    if max(w,h)>MAX_EDGE or w*h>MAX_PIXELS or not minimum<=len(doc['strokes'])<=8:
        raise ReadFault('BRUSH_DAB_DOCUMENT_UNSUPPORTED')
    boxes=[_bounds(s,w,h) for s in doc['strokes']]
    _disjoint(boxes)
    return saved,revision,clip,track,asset,doc,boxes


def _disjoint(boxes):
    for i,(a,b,c,d) in enumerate(boxes):
        if a>=c or b>=d or any(max(a,j)<min(c,l) and max(b,k)<min(d,m) for j,k,l,m in boxes[:i]):
            raise ReadFault('BRUSH_DAB_OVERLAP_UNSUPPORTED')


def _plan(store,request,stroke_number):
    saved,revision,clip,track,asset,doc,boxes=_artwork(store,request)
    if stroke_number>len(boxes):raise ReadFault('BRUSH_DAB_DOCUMENT_UNSUPPORTED')
    return (saved,clip,asset,doc,boxes),{'ok':True,'kind':'brush_dab_remove_preview','projectId':saved['id'],
        'revision':revision,'clipId':clip['id'],'trackId':track['id'],'strokeNumber':stroke_number,
        'remainingStrokeCount':len(boxes)-1,'filesVerified':False}


def preview_saved(store,project_id,clip_id,track_id,stroke_number,source_sha256,expected_revision):
    request=checked(project_id,clip_id,track_id,stroke_number,source_sha256,expected_revision)
    with store._lock:
        return _plan(store,request,stroke_number)[1]


def _without_dab(pixels,w,boxes,index):
    # Copy only remaining disjoint artwork rectangles. Enforce that no data,
    # even hidden RGB, exists anywhere else before publishing.
    out=bytearray(len(pixels))
    original=bytearray(len(pixels))
    for i,(x,y,u,v) in enumerate(boxes):
        found=False
        for row in range(y,v):
            a,b=(row*w+x)*4,(row*w+u)*4
            band=pixels[a:b]
            found=found or any(band[3::4])
            original[a:b]=band
            if i!=index:out[a:b]=band
        if not found:raise ReadFault('BRUSH_DAB_RASTER_MISMATCH')
    if original!=pixels:raise ReadFault('BRUSH_DAB_RASTER_MISMATCH')
    return bytes(out)


class ApprovedBrushDabRemoveCopyStore(GeneratedRasterCopyPublisher):
    _media_error_tag='BRUSH_DAB'

    def __init__(self,data_root,approval):
        checked(*approval)
        super().__init__(data_root,pin_media=True)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=tuple(approval)
        self._used=False

    def apply(self,project_id,clip_id,track_id,stroke_number,source_sha256,expected_revision):
        args=(project_id,clip_id,track_id,stroke_number,source_sha256,expected_revision)
        request=checked(*args)
        if args!=self._approval:raise ReadFault('BRUSH_DAB_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            (project,clip,old,doc,boxes),plan=_plan(self,request,stroke_number)
            try:
                fd=self._media_fd
                (w,h,profile,pixels),signatures=_registered_png(fd,old,source_sha256,opaque=False,
                    max_edge=MAX_EDGE,max_pixels=MAX_PIXELS,error_tag='BRUSH_DAB')
                raw=encode(w,h,profile,_without_dab(pixels,w,boxes,stroke_number-1))
                doc['strokes'].pop(stroke_number-1)
                result=_publish(self,project,clip,old,doc,plan,raw,w,h,signatures,
                                project_id,expected_revision,'brush_dab_remove_copy')
            except ReadFault:raise
            except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError):
                raise ReadFault('BRUSH_DAB_GENERATION_FAILED') from None
            return {k:v for k,v in result.items() if k!='project'}


def _publish(store,project,clip,old,doc,plan,raw,w,h,signatures,project_id,expected_revision,kind):
    fd=store._media_fd
    pid,aid=uuid4().hex,uuid4().hex
    if pid==aid or _reserved_ids(project).intersection((pid,aid)):raise ReadFault('ID_COLLISION')
    from server import store_media
    with tempfile.TemporaryDirectory(prefix='cut-brush-dab-') as td:
        temp=Path(td);rendered=temp/'art.png';rendered.write_bytes(raw)
        asset=store_media(rendered,aid,'브러시 레이어.png',media_dir=temp,source_ext='.png')
        png=(temp/(aid+'.png')).read_bytes();sidecar=(temp/(aid+'.json')).read_bytes()
        if (png!=raw or not 0<len(sidecar)<=64*1024 or
            (asset['type'],asset['width'],asset['height'],asset['hasAudio'])!=('image',w,h,False)
            or asset.get('previewUrl')):
            raise ReadFault('BRUSH_DAB_GENERATION_FAILED')
        project['id']=pid;project['assets']=[asset]
        clip['assetId']=aid
        clip['brushDocument']=normalize(doc,asset)
        assignments=project.get('mediaBin',{}).get('assignments')
        if type(assignments) is dict and old['id'] in assignments:
            assignments[aid]=assignments.pop(old['id'])
        result,payload=_validated_result(plan|{'kind':kind,'projectId':pid,
            'sourceProjectId':project_id,'sourceRevision':expected_revision,'filesVerified':True,
            'revision':snapshot_revision(project),'project':project})
        if any(_signature(os.stat(n,dir_fd=fd,follow_symlinks=False))!=v for n,v in signatures.items()):
            raise ReadFault('BRUSH_DAB_SOURCE_CHANGED')
        store._publish_generated(png,sidecar,aid,payload,pid,project_id,expected_revision)
        return result
