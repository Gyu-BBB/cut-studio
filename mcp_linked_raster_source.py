"""GFX-15 one exact compatible registered PNG replacement or restoration."""
from hashlib import sha256
from hmac import compare_digest
import os
import re
import stat
import struct
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,clip_fields_copy
from linked_source import normalize
from mcp_range_plan_store import _signature,_source_metadata,_technical_fields
from mcp_read_store import READ_FLAGS,REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result

DIGEST=re.compile(r'^[0-9a-f]{64}$')
MAX_BYTES=16*1024**2
_FIELDS={'projectId','clipId','trackId','expectedRevision'}
_EFFECTS={'sharpen':{'amount','radius','threshold'},'posterize':{'levels'},
          'photoGray':set(),'mirrorHorizontal':set(),'mirrorVertical':set()}


def checked(project_id,clip_id,track_id,target_asset_id,target_sha256,expected_revision):
    for identifier in (project_id,clip_id,track_id,target_asset_id):_id(identifier)
    if type(target_sha256) is not str or not DIGEST.fullmatch(target_sha256):
        raise ReadFault('INVALID_LINKED_RASTER_DIGEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'expectedRevision':expected_revision}


def _known_effects(fx):
    if type(fx) is not list or len(fx)>4:return False
    for row in fx:
        if type(row) is not dict or type(row.get('type')) is not str:return False
        keys=_EFFECTS.get(row['type'])
        if (keys is None or set(row)!=keys|{'type','enabled'} or type(row['enabled']) is not bool
            or any(type(row[k]) is not int for k in keys)):return False
    from server import normalize_effects
    return normalize_effects(fx)==fx


def _plan(store,request,target_asset_id):
    summary,_,_,project=store._read(request['projectId'],include_project=True)
    if summary['revision']!=request['expectedRevision']:raise ReadFault('REVISION_MISMATCH')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:raise ReadFault(error['error']['code'])
    saved,revision,clip,track,clips,assets=state
    current=clip.get('assetId')
    link=clip.get('linkedSource')
    try:normalize(link,current,assets);normalize(link,target_asset_id,assets)
    except ValueError:raise ReadFault('LINKED_RASTER_UNAVAILABLE') from None
    original=link['originalId']
    projected={key:val for key,val in clip.items() if key not in ('linkedSource','effects')}
    if error:=ordinary_visual_error(saved,projected,track,{**clips,clip['id']:projected},assets,kinds=('image',)):
        code=error['error']['code']
        raise ReadFault('LINKED_RASTER_COMPOSITE_UNSUPPORTED' if code=='OPACITY_COMPOSITE_UNSUPPORTED' else code)
    if not _known_effects(clip.get('effects',[])):
        raise ReadFault('LINKED_RASTER_EFFECTS_UNSUPPORTED')
    if current==target_asset_id:raise ReadFault('LINKED_RASTER_NO_CHANGE')
    selected={key:assets[key] for key in (original,current,target_asset_id)}
    for asset in selected.values():
        kind,_,audio,w,h=_technical_fields(asset)
        if kind!='image' or audio or asset.get('nativeHdr10') or asset.get('colorConversion'):
            raise ReadFault('LINKED_RASTER_UNAVAILABLE')
    target=selected[target_asset_id]
    return saved,selected,{'ok':True,'kind':'linked_raster_source_preview','projectId':saved['id'],
        'revision':revision,'clipId':clip['id'],'trackId':track['id'],'targetAssetId':target_asset_id,
        'restoresOriginal':target_asset_id==original,'width':target['width'],'height':target['height'],'filesVerified':False}


def preview_saved(store,project_id,clip_id,track_id,target_asset_id,target_sha256,expected_revision):
    request=checked(project_id,clip_id,track_id,target_asset_id,target_sha256,expected_revision)
    with store._lock:
        return _plan(store,request,target_asset_id)[2]


def _verify_media(fd,asset,digest=None):
    aid=asset['id'];name=aid+'.png';side=aid+'.json'
    side_stat=os.stat(side,dir_fd=fd,follow_symlinks=False)
    row=_source_metadata(fd,aid)
    if (row.get('filename')!=name or _technical_fields(row)!=_technical_fields(asset) or
        row.get('sourceMetadata')!=asset.get('sourceMetadata') or row.get('sourceColor')!=asset.get('sourceColor') or
        {'previewFilename','previewUrl','colorConversion','nativeHdr10'} & row.keys()):
        raise ReadFault('LINKED_RASTER_METADATA_MISMATCH')
    before=os.stat(name,dir_fd=fd,follow_symlinks=False)
    if (not stat.S_ISREG(before.st_mode) or before.st_nlink!=1 or before.st_uid!=os.geteuid()
        or not 33<=before.st_size<=MAX_BYTES):raise ReadFault('LINKED_RASTER_FILE_UNAVAILABLE')
    with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as stream:
        if _signature(os.fstat(stream.fileno()))!=_signature(before):
            raise ReadFault('LINKED_RASTER_FILE_CHANGED')
        header=stream.read(33)
        if (len(header)!=33 or header[:16]!=b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR' or
            struct.unpack('>II',header[16:24])!=(asset['width'],asset['height']) or header[24]!=8 or
            header[25] not in (2,6) or header[26:29]!=b'\x00\x00\x00'):
            raise ReadFault('LINKED_RASTER_UNSUPPORTED_PNG')
        if digest is not None:
            hasher=sha256(header);size=len(header)
            while data:=stream.read(min(65536,MAX_BYTES+1-size)):
                size+=len(data)
                if size>before.st_size:raise ReadFault('LINKED_RASTER_FILE_CHANGED')
                hasher.update(data)
            if size!=before.st_size:raise ReadFault('LINKED_RASTER_FILE_CHANGED')
            if not compare_digest(hasher.hexdigest(),digest):raise ReadFault('LINKED_RASTER_DIGEST_MISMATCH')
        if _signature(os.fstat(stream.fileno()))!=_signature(before):raise ReadFault('LINKED_RASTER_FILE_CHANGED')
    return {name:_signature(before),side:_signature(side_stat)}


class ApprovedLinkedRasterSourceCopyStore(PrivateApprovedCopyPublisher):
    """One compatible existing PNG change, without writing or decoding any asset."""
    def __init__(self,data_root,approval):
        checked(*approval)
        super().__init__(data_root,pin_media=True)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,target_asset_id,target_sha256,expected_revision):
        request=checked(project_id,clip_id,track_id,target_asset_id,target_sha256,expected_revision)
        if (project_id,clip_id,track_id,target_asset_id,target_sha256,expected_revision)!=self._approval:
            raise ReadFault('LINKED_RASTER_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            saved,assets,plan=_plan(self,request,target_asset_id)
            fd=self._media_fd
            signatures={}
            try:
                for aid,asset in assets.items():
                    signatures.update(_verify_media(fd,asset,target_sha256 if aid==target_asset_id else None))
                result,payload=_validated_result(clip_fields_copy(saved,plan|{'filesVerified':True},uuid4().hex,
                                                    {'assetId':target_asset_id},'linked_raster_source_copy'))
                if any(_signature(os.stat(name,dir_fd=fd,follow_symlinks=False))!=before
                       for name,before in signatures.items()):
                    raise ReadFault('LINKED_RASTER_FILE_CHANGED')
                self._publish(payload,result['projectId'],project_id,expected_revision)
            except OSError:
                raise ReadFault('LINKED_RASTER_FILE_UNAVAILABLE') from None
            return {k:v for k,v in result.items() if k!='project'}
