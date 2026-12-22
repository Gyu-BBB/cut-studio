"""Exact staged native RGB16 PSD and one original (never edited) layer PNG16."""
import hashlib
import os
from pathlib import Path
import stat
import struct
import tempfile
from uuid import uuid4

import colorsync_rgb16
import psd_icc
import psd_rgb16_copy
import psd_rgb16_layer_proof
from mcp_approved_render import _copy_bytes,_private
from mcp_approved_video_import import DIGEST,TOKEN
from mcp_range_plan_store import _ordinary,_signature
from mcp_read_store import ProjectStore,READ_FLAGS,ReadFault

MAX_PSD=2*1024**2
MAX_PNG=1024**2
CANVAS=(1280,720)


class ApprovedPsd16LayerStore(ProjectStore):
    def __init__(self,root,approval):
        token,index,source_hash=approval
        if not TOKEN.fullmatch(token) or type(index) is not int or not 0<=index<=2 or not DIGEST.fullmatch(source_hash):
            raise ReadFault('INVALID_PSD16_LAYER_APPROVAL')
        super().__init__(root,pin_render_output=True,pin_media_import=True)
        try:self._private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def _private(self):
        if not all(_private(fd) for fd in (self._fd,self._render_output_fd,self._media_import_fd)):
            raise ReadFault('PSD16_LAYER_ROOT_NOT_PRIVATE')

    def apply(self,approval_id):
        token,index,digest=self._approval
        if approval_id!=token:raise ReadFault('PSD16_LAYER_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._private()
            fd=self._media_import_fd;name=token+'.psd'
            try:
                info=os.stat(name,dir_fd=fd,follow_symlinks=False)
                if (not _ordinary(info) or info.st_uid!=os.geteuid()
                    or stat.S_IMODE(info.st_mode)&0o077 or info.st_size>MAX_PSD):
                    raise ReadFault('PSD16_LAYER_INPUT_UNAVAILABLE')
                signature=_signature(info)
                with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as f:
                    if _signature(os.fstat(f.fileno()))!=signature:raise ReadFault('PSD16_LAYER_INPUT_CHANGED')
                    raw=f.read(info.st_size+1)
                    if len(raw)!=info.st_size or _signature(os.fstat(f.fileno()))!=signature:
                        raise ReadFault('PSD16_LAYER_INPUT_CHANGED')
                if hashlib.sha256(raw).hexdigest()!=digest:raise ReadFault('PSD16_LAYER_DIGEST_MISMATCH')
                cw,ch,profile,layer=psd_rgb16_copy.read(raw,3,CANVAS,original_layer=index)
                if profile==psd_icc.srgb():kind='srgb'
                elif profile==colorsync_rgb16.p3():kind='display_p3'
                else:raise ReadFault('PSD16_LAYER_UNSUPPORTED')
                x,y,w,h=layer['bounds']
                if not (1<=w<=256 and 1<=h<=256) or layer['blendMode']!='normal':
                    raise ReadFault('PSD16_LAYER_UNSUPPORTED')
                def unchanged():
                    self._private()
                    if _signature(os.stat(name,dir_fd=fd,follow_symlinks=False))!=signature:
                        raise ReadFault('PSD16_LAYER_INPUT_CHANGED')
                with tempfile.TemporaryDirectory(prefix='cut-mcp-psd16-source-layer-') as stage:
                    out=Path(stage)/'layer.png'
                    psd_rgb16_layer_proof.write(out,cw,ch,profile,layer)
                    with out.open('rb') as f:
                        header=f.read(26)
                    if (len(header)!=26 or header[:16]!=b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'
                        or struct.unpack('>IIBB',header[16:])!=(w,h,16,6)):
                        raise ReadFault('PSD16_LAYER_OUTPUT_UNVERIFIED')
                    output=self._publish(out,unchanged)
            except ReadFault:raise
            except (OSError,ValueError,TypeError,KeyError,ArithmeticError,struct.error):
                raise ReadFault('PSD16_LAYER_UNSUPPORTED_OR_UNAVAILABLE') from None
            return {'ok':True,'kind':'approved_original_psd16_layer','outputId':output,'layerIndex':index,
                    'bitDepth':16,'profile':kind,'width':w,'height':h,'left':x,'top':y,
                    'opacityByte':layer['opacity'],'visible':layer['visible']}

    def _publish(self,source,check_inputs):
        ident=uuid4().hex
        fd=self._render_output_fd; temp='.'+uuid4().hex+'.pending'
        handle=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
        try:
            with os.fdopen(handle,'wb') as out,source.open('rb') as f:
                _copy_bytes(f,out,source.stat().st_size,MAX_PNG)
                out.flush()
                os.fsync(out.fileno())
            check_inputs()
            os.link(temp,ident+'.png',src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
            self._used=True
        except FileExistsError:raise ReadFault('PSD16_LAYER_OUTPUT_CONFLICT') from None
        finally:
            try:os.unlink(temp,dir_fd=fd)
            except OSError:pass
        return ident
