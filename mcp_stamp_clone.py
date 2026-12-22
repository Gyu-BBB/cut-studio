"""GFX-08: one exact approved clone circle on verified two-color geometric artwork."""
import os
from pathlib import Path
import subprocess
import tempfile
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip
from clone_stamp import normalize
from edit_split_copy import _reserved_ids
from mcp_range_plan_store import _signature
from mcp_read_store import REVISION,ReadFault,_id,snapshot_revision
from mcp_region_rectangle_fill import DIGEST,_registered_png
from mcp_solid_fill_color import GeneratedRasterCopyPublisher
from mcp_split_copy_store import _validated_result
from native_tone import MAX_EDGE,encode


def checked(project_id,clip_id,track_id,source_x,source_y,target_x,target_y,radius,source_sha256,expected_revision):
    for item in (project_id,clip_id,track_id):_id(item)
    if type(radius) is not int or not 2<=radius<=32:raise ReadFault('STAMP_CLONE_INVALID_RADIUS')
    if any(type(v) is not int or not radius<=v<MAX_EDGE-radius for v in (source_x,source_y,target_x,target_y)):
        raise ReadFault('STAMP_CLONE_INVALID_POINTS')
    if abs(source_x-target_x)<=2*radius and abs(source_y-target_y)<=2*radius:
        raise ReadFault('STAMP_CLONE_OVERLAPPING_POINTS')
    if type(source_sha256) is not str or not DIGEST.fullmatch(source_sha256):raise ReadFault('STAMP_CLONE_INVALID_DIGEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):raise ReadFault('INVALID_REVISION')
    return dict(projectId=project_id,clipId=clip_id,trackId=track_id,expectedRevision=expected_revision)


def _plan(store,request,source,target,radius):
    summary,_,_,project=store._read(request['projectId'],include_project=True)
    if summary['revision']!=request['expectedRevision']:raise ReadFault('REVISION_MISMATCH')
    state,error=_checked_clip(project,request,set(request))
    if error:raise ReadFault(error['error']['code'])
    saved,revision,clip,track,clips,assets=state
    if (len(clips)!=1 or len(assets)!=1 or track.get('muted') or 'stampDocument' in clip
        or clip.get('frei0rStillInvert') or ordinary_visual_error(saved,clip,track,clips,assets,kinds=('image',))):
        raise ReadFault('STAMP_CLONE_SCOPE_UNSUPPORTED')
    asset=assets[clip['assetId']]
    w,h=asset.get('width'),asset.get('height')
    if (any(type(n) is not int or not 1<=n<=MAX_EDGE for n in (w,h))
        or any(not (radius<=x<w-radius and radius<=y<h-radius) for x,y in (source,target))):
        raise ReadFault('STAMP_CLONE_POINTS_OUT_OF_RANGE')
    return (saved,clip,asset),{'ok':True,'kind':'stamp_clone_preview','projectId':saved['id'],'revision':revision,
          'clipId':clip['id'],'trackId':track['id'],'radius':radius,'filesVerified':False}


def preview_saved(store,project_id,clip_id,track_id,source_x,source_y,target_x,target_y,radius,source_sha256,expected_revision):
    request=checked(project_id,clip_id,track_id,source_x,source_y,target_x,target_y,radius,source_sha256,expected_revision)
    with store._lock:return _plan(store,request,(source_x,source_y),(target_x,target_y),radius)[1]


def _artwork_clone(w,h,pixels,source,target,radius):
    """Require two opaque colors with one solid inset rectangle on a flat field."""
    sx,sy=source;tx,ty=target
    base=pixels[:4];offset=(sy*w+sx)*4;accent=pixels[offset:offset+4]
    if (base==accent or base[3]!=255 or accent[3]!=255):raise ReadFault('STAMP_CLONE_ARTWORK_ONLY')
    left,top,right,bottom=w,h,-1,-1;count=0
    for y in range(h):
        for x in range(w):
            i=4*(y*w+x);pixel=pixels[i:i+4]
            if pixel==base:continue
            if pixel!=accent:raise ReadFault('STAMP_CLONE_ARTWORK_ONLY')
            left=min(left,x);right=max(right,x);top=min(top,y);bottom=max(bottom,y);count+=1
    if (not 0<left<=sx-radius<=sx+radius<=right<w-1 or not 0<top<=sy-radius<=sy+radius<=bottom<h-1
        or count!=(right-left+1)*(bottom-top+1)
        or not (tx+radius<left or tx-radius>right or ty+radius<top or ty-radius>bottom)):
        raise ReadFault('STAMP_CLONE_ARTWORK_ONLY')
    out=bytearray(pixels)
    for y in range(-radius,radius+1):
        for x in range(-radius,radius+1):
            if x*x+y*y<=radius*radius:
                s=4*((sy+y)*w+sx+x);t=4*((ty+y)*w+tx+x)
                out[t:t+4]=pixels[s:s+4]
    return bytes(out)


class ApprovedStampCloneCopyStore(GeneratedRasterCopyPublisher):
    _media_error_tag='STAMP_CLONE'

    def __init__(self,data_root,approval):
        checked(*approval)
        super().__init__(data_root,pin_media=True)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=tuple(approval)
        self._used=False

    def apply(self,project_id,clip_id,track_id,source_x,source_y,target_x,target_y,radius,source_sha256,expected_revision):
        args=(project_id,clip_id,track_id,source_x,source_y,target_x,target_y,radius,source_sha256,expected_revision)
        request=checked(*args)
        if args!=self._approval:raise ReadFault('STAMP_CLONE_NOT_APPROVED')
        source,target=(source_x,source_y),(target_x,target_y)
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            (project,clip,original),plan=_plan(self,request,source,target,radius)
            try:
                fd=self._media_fd
                (w,h,profile,pixels),signatures=_registered_png(fd,original,source_sha256,error_tag='STAMP_CLONE')
                raw=encode(w,h,profile,_artwork_clone(w,h,pixels,source,target,radius))
                pid,aid,lid=uuid4().hex,uuid4().hex,uuid4().hex
                if len({pid,aid,lid})!=3 or _reserved_ids(project).intersection((pid,aid,lid)):raise ReadFault('ID_COLLISION')
                from server import store_media
                with tempfile.TemporaryDirectory(prefix='cut-stamp-clone-') as td:
                    temp=Path(td);rendered=temp/'art.png';rendered.write_bytes(raw)
                    asset=store_media(rendered,aid,'Clone stamp.png',media_dir=temp,source_ext='.png')
                    png=(temp/(aid+'.png')).read_bytes();sidecar=(temp/(aid+'.json')).read_bytes()
                    if (png!=raw or not 0<len(sidecar)<=64*1024 or
                        (asset['type'],asset['width'],asset['height'],asset['hasAudio'])!=('image',w,h,False)
                        or asset.get('previewUrl')):
                        raise ReadFault('STAMP_CLONE_GENERATION_FAILED')
                    project['id']=pid;project['assets']=[original,asset]
                    clip['assetId']=aid
                    recipe={'version':4,'originalId':original['id'],'rasterId':aid,
                            'layer':{'id':lid,'name':'리터칭 레이어','visible':True},
                            'operations':[{'mode':'clone','enabled':True,'source':list(source),'target':list(target),'radius':radius}]}
                    clip['stampDocument']=normalize(recipe,aid,{original['id']:original,aid:asset})
                    result,payload=_validated_result(plan|{'kind':'stamp_clone_copy','projectId':pid,
                        'sourceProjectId':project_id,'sourceRevision':expected_revision,'filesVerified':True,
                        'revision':snapshot_revision(project),'project':project})
                    if any(_signature(os.stat(n,dir_fd=fd,follow_symlinks=False))!=v for n,v in signatures.items()):
                        raise ReadFault('STAMP_CLONE_SOURCE_CHANGED')
                    self._publish_generated(png,sidecar,aid,payload,pid,project_id,expected_revision)
            except ReadFault:raise
            except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError):
                raise ReadFault('STAMP_CLONE_GENERATION_FAILED') from None
            return {key:value for key,value in result.items() if key!='project'}
