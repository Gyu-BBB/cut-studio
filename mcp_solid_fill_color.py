"""GFX-14 existing opaque native solid fill recolor with a new generated PNG."""
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import tempfile
from uuid import uuid4
import zlib

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,_error
from edit_preflight import snapshot_revision
from edit_split_copy import _reserved_ids
from fill_layers import normalize
from mcp_range_plan_store import _source_metadata
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result

COLOR_PATTERN=r'^#[0-9a-f]{6}$'
_FIELDS={'projectId','clipId','trackId','colorHex','expectedRevision'}
MAX_PIXELS=1920*1080


def valid(color):
    return type(color) is str and re.fullmatch(COLOR_PATTERN,color) is not None


def _preview(project,request):
    if type(request) is not dict or not valid(request.get('colorHex')):
        return None,_error('BAD_SOLID_FILL_COLOR_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_SOLID_FILL_COLOR_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error
    saved,revision,clip,track,clips,assets=state
    projected={k:v for k,v in clip.items() if k!='fillDocument'}
    if error:=ordinary_visual_error(saved,projected,track,{**clips,clip['id']:projected},assets,kinds=('image',)):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':error=_error('SOLID_FILL_COMPOSITE_UNSUPPORTED')
        return None,error
    if (track.get('muted') or len(assets)!=1 or any(c['kind']!='text' and c['id']!=clip['id'] for c in clips.values())
        or any(c.get('trackMatte') for c in clips.values())):
        return None,_error('SOLID_FILL_SCOPE_UNSUPPORTED')
    source=assets[clip['assetId']]
    try:doc=normalize(clip.get('fillDocument'),source)
    except ValueError:return None,_error('SOLID_FILL_UNAVAILABLE')
    if (doc['mode']!='solid' or doc['opacity']!=1 or not valid(doc['first']) or
        doc['width']*doc['height']>MAX_PIXELS or source.get('hasAudio') is not False):
        return None,_error('SOLID_FILL_UNAVAILABLE')
    if doc['first']==request['colorHex']:return None,_error('SOLID_FILL_COLOR_NO_CHANGE')
    return (saved,clip,source,doc),{'ok':True,'kind':'solid_fill_color_preview','projectId':saved['id'],'revision':revision,
          'clipId':clip['id'],'trackId':track['id'],'beforeColorHex':doc['first'],'targetColorHex':request['colorHex'],
          'width':doc['width'],'height':doc['height']}


def checked_request(project_id,clip_id,track_id,color_hex,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not valid(color_hex):raise ReadFault('BAD_SOLID_FILL_COLOR_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'colorHex':color_hex,'expectedRevision':expected_revision}


def _plan(store,request):
    summary,_,_,project=store._read(request['projectId'],include_project=True)
    if summary['revision']!=request['expectedRevision']:raise ReadFault('REVISION_MISMATCH')
    state,result=_preview(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return state,result


def preview_saved(store,project_id,clip_id,track_id,color_hex,expected_revision):
    request=checked_request(project_id,clip_id,track_id,color_hex,expected_revision)
    with store._lock:
        return _plan(store,request)[1]


def _png(width,height,color):
    rgb=bytes.fromhex(color[1:])+b'\xff'
    comp=zlib.compressobj(3)
    row=b'\x00'+rgb*width
    blocks=[comp.compress(row) for _ in range(height)]
    blocks.append(comp.flush())
    def chunk(tag,data):
        return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data))
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,6,0,0,0))+
            chunk(b'IDAT',b''.join(blocks))+chunk(b'IEND',b''))


def _registered_original(fd,source):
    aid=source['id']
    meta=_source_metadata(fd,aid)
    if (meta.get('filename')!=aid+'.png' or {'previewFilename','previewUrl'}&meta.keys() or
        any(meta.get(k)!=source.get(k) for k in ('id','type','width','height','hasAudio','sourceMetadata'))):
        raise ReadFault('SOLID_FILL_ORIGINAL_UNAVAILABLE')
    info=os.stat(aid+'.png',dir_fd=fd,follow_symlinks=False)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_uid!=os.geteuid() or not 0<info.st_size<=12*1024**2:
        raise ReadFault('SOLID_FILL_ORIGINAL_UNAVAILABLE')


class GeneratedRasterCopyPublisher(PrivateApprovedCopyPublisher):
    """Private generated PNG pair; the project is the final visibility checkpoint."""
    _media_error_tag='SOLID_FILL'

    def _ensure_publisher_private(self):
        super()._ensure_publisher_private()
        info=os.fstat(self._media_fd)
        if info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)!=0o700:
            raise ReadFault(self._media_error_tag+'_MEDIA_ROOT_NOT_PRIVATE')

    def _publish_generated(self,png,sidecar,aid,payload,pid,source_id,revision):
        fd=self._media_fd
        staged=[];linked=[]
        try:
            for ext,raw in (('.png',png),('.json',sidecar)):
                name='.cut-solid-fill-'+uuid4().hex+'.pending'
                f=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
                staged.append((name,aid+ext))
                with os.fdopen(f,'wb') as stream:
                    stream.write(raw);stream.flush();os.fsync(stream.fileno())
            self._ensure_publisher_private()
            for name,target in staged:
                os.link(name,target,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
                linked.append((name,target))
            os.fsync(fd)
            # Existing private publisher verifies source revision immediately before
            # making the new project visible. It alone consumes the approval.
            self._publish(payload,pid,source_id,revision)
        except FileExistsError:
            raise ReadFault(self._media_error_tag+'_MEDIA_NAME_CONFLICT') from None
        finally:
            rollback_failed=False
            if not self._used:
                for name,target in linked:
                    try:
                        a=os.stat(name,dir_fd=fd,follow_symlinks=False);b=os.stat(target,dir_fd=fd,follow_symlinks=False)
                        if (a.st_dev,a.st_ino)==(b.st_dev,b.st_ino):os.unlink(target,dir_fd=fd)
                    except FileNotFoundError:pass
                    except OSError:rollback_failed=True
            for name,_ in staged:
                try:os.unlink(name,dir_fd=fd)
                except OSError:pass
            if rollback_failed:raise ReadFault(self._media_error_tag+'_ROLLBACK_FAILED') from None


class ApprovedSolidFillColorCopyStore(GeneratedRasterCopyPublisher):
    """Stage trusted generated PNG and sidecar; the final private project link commits the edit."""
    def __init__(self,data_root,approval):
        checked_request(*approval)
        super().__init__(data_root,pin_media=True)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,color_hex,expected_revision):
        request=checked_request(project_id,clip_id,track_id,color_hex,expected_revision)
        if (project_id,clip_id,track_id,color_hex,expected_revision)!=self._approval:
            raise ReadFault('SOLID_FILL_COLOR_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            (project,clip,source,doc),plan=_plan(self,request)
            try:
                _registered_original(self._media_fd,source)
                pid,aid=uuid4().hex,uuid4().hex
                if pid==aid or _reserved_ids(project).intersection((pid,aid)):raise ReadFault('ID_COLLISION')
                from server import store_media
                with tempfile.TemporaryDirectory(prefix='cut-solid-fill-') as td:
                    temp=Path(td);rendered=temp/'generated.png'
                    rendered.write_bytes(_png(doc['width'],doc['height'],color_hex))
                    asset=store_media(rendered,aid,'채우기 레이어.png',media_dir=temp,source_ext='.png')
                    png=(temp/(aid+'.png')).read_bytes();sidecar=(temp/(aid+'.json')).read_bytes()
                    if (png!=rendered.read_bytes() or not 0<len(sidecar)<=64*1024 or
                        (asset['type'],asset['width'],asset['height'],asset['hasAudio'])!=('image',doc['width'],doc['height'],False)
                        or asset.get('previewUrl')):
                        raise ReadFault('SOLID_FILL_GENERATION_FAILED')
                    project['id']=pid
                    project['assets']=[asset]
                    clip['assetId']=aid;clip['fillDocument']=doc|{'first':color_hex}
                    media_bin=project.get('mediaBin')
                    folders=media_bin.get('assignments') if type(media_bin) is dict else None
                    if type(folders) is dict and source['id'] in folders:folders[aid]=folders.pop(source['id'])
                    result,payload=_validated_result(plan|{'kind':'solid_fill_color_copy','projectId':pid,
                        'sourceProjectId':project_id,'sourceRevision':expected_revision,
                        'revision':snapshot_revision(project),'project':project})
                    self._publish_generated(png,sidecar,aid,payload,pid,project_id,expected_revision)
            except ReadFault:raise
            except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError):
                raise ReadFault('SOLID_FILL_GENERATION_FAILED') from None
            return {key:value for key,value in result.items() if key!='project'}
