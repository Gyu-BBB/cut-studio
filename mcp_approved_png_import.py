"""Strict single-frame RGBA8 PNG import; no color/profile conversion or animation."""
import struct
import subprocess
import zlib

from mcp_approved_video_import import _ApprovedStagedImportStore
from mcp_read_store import ReadFault

MAX_PNG_BYTES=8*1024**2
PNG_MAGIC=b'\x89PNG\r\n\x1a\n'


def _shape(path, *, opaque_sequence=False):
    raw=path.read_bytes()
    if len(raw)>MAX_PNG_BYTES or not raw.startswith(PNG_MAGIC):
        raise ReadFault('PNG_IMPORT_UNSUPPORTED')
    offset=8
    dimensions=None
    idat=[]
    ended=False
    for index in range(96):
        if offset+12>len(raw):break
        size,tag=struct.unpack_from('>I4s',raw,offset)
        end=offset+12+size
        if end>len(raw):raise ReadFault('PNG_IMPORT_UNSUPPORTED')
        data=raw[offset+8:end-4]
        crc=struct.unpack_from('>I',raw,end-4)[0]
        if zlib.crc32(data,zlib.crc32(tag))!=crc:
            raise ReadFault('PNG_IMPORT_UNSUPPORTED')
        offset=end
        if tag==b'IHDR' and index==0 and size==13:
            w,h,depth,color,compression,filtering,interlace=struct.unpack('>IIBBBBB',data)
            if not 1<=w<=1920 or not 1<=h<=1080 or (depth,compression,filtering,interlace)!=(8,0,0,0) or color not in ((0,2) if opaque_sequence else (6,)):
                raise ReadFault('PNG_IMPORT_UNSUPPORTED')
            dimensions=(w,h)
        elif tag==b'IDAT' and dimensions and size:
            idat.append(data)
        elif tag==b'IEND' and idat and size==0 and end==len(raw):
            ended=True
            break
        else:raise ReadFault('PNG_IMPORT_UNSUPPORTED')
    if not ended:raise ReadFault('PNG_IMPORT_UNSUPPORTED')
    w,h=dimensions
    stride=w*{0:1,2:3,6:4}[color]+1
    expected=stride*h
    inflater=zlib.decompressobj()
    try:decoded=inflater.decompress(b''.join(idat),expected+1)
    except zlib.error:raise ReadFault('PNG_IMPORT_UNSUPPORTED') from None
    if (len(decoded)!=expected or not inflater.eof or inflater.unused_data or inflater.unconsumed_tail
        or any(x>4 for x in decoded[::stride])):
        raise ReadFault('PNG_IMPORT_UNSUPPORTED')
    return dimensions


class ApprovedPngImportStore(_ApprovedStagedImportStore):
    prefix='PNG_IMPORT'
    ext='.png'
    label='승인된 투명 이미지.png'
    profile_kw='private_png_import'
    kind='image'
    marker='mcpApprovedImageImport'
    max_bytes=MAX_PNG_BYTES
    receipt_keys=('id','width','height')

    def apply_approved_png_import(self,approval_id):
        return self._apply_approved_staged_import(approval_id)

    def _probe_source(self,source):
        w,h=_shape(source)
        from server import FFMPEG,file_input
        result=subprocess.run([FFMPEG,'-v','error','-xerror','-nostdin','-threads','1',
                               *file_input('.png'),'-c:v','png','-i',str(source),
                               '-map','0:v:0','-frames:v','1','-pix_fmt','rgba','-threads','1',
                               '-f','rawvideo','pipe:1'],capture_output=True,timeout=8)
        if result.returncode or len(result.stdout)!=w*h*4 or min(result.stdout[3::4])==255:
            raise ReadFault('PNG_IMPORT_UNSUPPORTED')
        return w,h

    def _matches(self,asset,source_proof):
        return (asset.get('width'),asset.get('height'))==source_proof and not asset.get('hasAudio')
