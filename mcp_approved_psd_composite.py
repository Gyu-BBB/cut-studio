"""One exact operator-approved simple Photoshop RGB composite into a private PNG asset."""
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from uuid import uuid4

import psd_io
from mcp_approved_video_import import MAX_METADATA, _ApprovedStagedImportStore, _fingerprint
from mcp_range_plan_store import _ordinary, _signature
from mcp_read_store import READ_FLAGS, ReadFault

MAX_EDGE=512
MAX_PSD=40+3*MAX_EDGE**2
MAX_PNG=2*1024**2


def _planes(raw):
    """No resources, layer records, external references, compression or alternate profiles."""
    hsize=psd_io.HEADER.size
    if not hsize+14<len(raw)<=MAX_PSD:
        raise ReadFault('PSD_COMPOSITE_UNSUPPORTED')
    magic,version,reserved,channels,h,w,depth,mode=psd_io.HEADER.unpack_from(raw)
    if ((magic,version,reserved,channels,depth,mode)!=(b'8BPS',1,bytes(6),3,8,3)
        or not 1<=w<=MAX_EDGE or not 1<=h<=MAX_EDGE
        or raw[hsize:hsize+14]!=bytes(14) or len(raw)!=hsize+14+3*w*h):
        raise ReadFault('PSD_COMPOSITE_UNSUPPORTED')
    n=w*h; rgb=memoryview(raw)[hsize+14:]
    expected=bytearray(b'\xff'*(4*n))
    expected[0::4],expected[1::4],expected[2::4]=rgb[:n],rgb[n:2*n],rgb[2*n:]
    return w,h,expected


class ApprovedPsdCompositeStore(_ApprovedStagedImportStore):
    prefix='PSD_COMPOSITE'
    source_suffix='.psd'
    label='승인된 PSD 합성 이미지.png'
    max_input=MAX_PSD

    def input_planes(self,raw):
        return _planes(raw)

    def decode(self,raw,target,folder,ffmpeg):
        psd_io.decode_composite(raw,target,folder,ffmpeg)

    def apply(self,approval_id):
        token,digest=self._approval
        if approval_id!=token:raise ReadFault(self.prefix+'_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._privacy()
            try:
                fd=self._media_import_fd; name=token+self.source_suffix
                before=os.stat(name,dir_fd=fd,follow_symlinks=False)
                if (not _ordinary(before) or before.st_uid!=os.geteuid()
                    or stat.S_IMODE(before.st_mode)&0o077 or before.st_size>self.max_input):
                    raise ReadFault(self.prefix+'_SOURCE_UNAVAILABLE')
                witnessed=_signature(before)
                with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as f:
                    if _signature(os.fstat(f.fileno()))!=witnessed:raise ReadFault(self.prefix+'_SOURCE_CHANGED')
                    raw=f.read(before.st_size+1)
                    if len(raw)!=before.st_size or _signature(os.fstat(f.fileno()))!=witnessed:
                        raise ReadFault(self.prefix+'_SOURCE_CHANGED')
                def unchanged():
                    if _signature(os.stat(name,dir_fd=fd,follow_symlinks=False))!=witnessed:
                        raise ReadFault(self.prefix+'_SOURCE_CHANGED')
                unchanged()
                from hashlib import sha256
                if sha256(raw).hexdigest()!=digest:raise ReadFault(self.prefix+'_DIGEST_MISMATCH')
                w,h,expected=self.input_planes(raw)
                from server import FFMPEG,file_input,store_media,write_json
                ident=uuid4().hex
                with tempfile.TemporaryDirectory(prefix='cut-mcp-raster-composite-') as d:
                    folder=Path(d); target=folder/'composite.png'
                    self.decode(raw,target,folder,FFMPEG)
                    if not 0<target.stat().st_size<=MAX_PNG:raise ReadFault(self.prefix+'_PNG_UNVERIFIED')
                    decoded=subprocess.run([FFMPEG,'-v','error','-xerror','-nostdin','-threads','1',
                        *file_input('.png'),'-c:v','png','-i',str(target),'-map','0:v:0','-frames:v','1',
                        '-pix_fmt','rgba','-threads','1','-f','rawvideo','pipe:1'],capture_output=True,timeout=8)
                    if decoded.returncode or decoded.stdout!=expected:raise ReadFault(self.prefix+'_PNG_UNVERIFIED')
                    asset=store_media(target,ident,self.label,media_dir=folder,
                                      source_ext='.png',preview_timeout=8,private_png_import=True)
                    png=folder/(ident+'.png'); meta=folder/(ident+'.json')
                    doc=json.loads(meta.read_text(encoding='utf-8'))
                    if (doc.get('id')!=ident or doc.get('filename')!=png.name or doc.get('type')!='image'
                        or (doc.get('width'),doc.get('height'))!=(w,h) or doc.get('hasAudio') is not False
                        or doc.get('url')!='/media/'+ident or {'previewFilename','previewUrl'}&doc.keys()
                        or _fingerprint(png)!=_fingerprint(target)):
                        raise ReadFault(self.prefix+'_PNG_UNVERIFIED')
                    doc['mcpApprovedImageImport']=True
                    write_json(meta,doc)
                    self._publish(ident,((png,'.png',MAX_PNG),(meta,'.json',MAX_METADATA)),check_inputs=unchanged)
            except ReadFault:raise
            except (OSError,ValueError,TypeError,KeyError,ArithmeticError,subprocess.SubprocessError):
                raise ReadFault(self.prefix+'_UNSUPPORTED_OR_UNAVAILABLE') from None
            return {'id':asset['id'],'width':w,'height':h}
