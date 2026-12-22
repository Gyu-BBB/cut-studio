"""Read ordered normal fixed RGB colors from exactly approved staged ASE bytes."""
import hashlib
import math
import os
import stat
import struct

from mcp_approved_render import _private
from mcp_approved_video_import import DIGEST, TOKEN
from mcp_range_plan_store import _ordinary,_signature
from mcp_read_store import READ_FLAGS, ProjectStore, ReadFault

MAX_BYTES=4096
MAX_COLORS=16
MAX_UTF16_UNITS=121


def colors(raw):
    """Strict ASEF v1.0 flat normal RGB subset of the browser parser."""
    try:
        if not 12<len(raw)<=MAX_BYTES:raise ValueError()
        magic,major,minor,count=struct.unpack_from('>4sHHI',raw)
        if (magic,major,minor)!=(b'ASEF',1,0) or not 1<=count<=MAX_COLORS:raise ValueError()
        offset=12
        result=[]
        for _ in range(count):
            tag,size,units=struct.unpack_from('>HIH',raw,offset)
            stop=offset+6+size
            if tag!=1 or not 1<=units<=MAX_UTF16_UNITS or size!=2+units*2+18 or stop>len(raw):
                raise ValueError()
            text=offset+8;text_end=text+units*2
            if raw[text_end-2:text_end]!=b'\x00\x00':raise ValueError()
            raw[text:text_end-2].decode('utf-16-be','strict')
            model,red,green,blue,kind=struct.unpack_from('>4sfffH',raw,text_end)
            comps=(red,green,blue)
            if model!=b'RGB ' or kind!=2 or any(not math.isfinite(c) or not 0<=c<=1 for c in comps):
                raise ValueError()
            result.append('#'+''.join(f'{math.floor(c*255+.5):02x}' for c in comps))
            offset=stop
        if offset!=len(raw):raise ValueError()
        return result
    except (struct.error,ValueError):
        raise ReadFault('ASE_RGB_FIXED_PALETTE_REQUIRED') from None


class ApprovedASEPaletteStore(ProjectStore):
    def __init__(self,root,approval):
        token,digest=approval
        if type(token) is not str or not TOKEN.fullmatch(token) or type(digest) is not str or not DIGEST.fullmatch(digest):
            raise ReadFault('INVALID_ASE_PALETTE_APPROVAL')
        super().__init__(root,pin_media_import=True)
        try:self._privacy()
        except ReadFault:
            self.close()
            raise
        self._approval=approval

    def _privacy(self):
        if not _private(self._media_import_fd):
            raise ReadFault('ASE_PALETTE_ROOT_NOT_PRIVATE')

    def get_approved_ase_palette(self,approval_id):
        token,digest=self._approval
        if approval_id!=token:raise ReadFault('ASE_PALETTE_NOT_APPROVED')
        with self._lock:
            self._privacy()
            try:
                fd=self._media_import_fd;name=token+'.ase'
                with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as f:
                    before=os.fstat(f.fileno())
                    if (not _ordinary(before) or before.st_size>MAX_BYTES or before.st_uid!=os.geteuid()
                        or stat.S_IMODE(before.st_mode)&0o077):
                        raise ReadFault('ASE_PALETTE_SOURCE_UNAVAILABLE')
                    raw=f.read(MAX_BYTES+1)
                    after=os.fstat(f.fileno())
                if (len(raw)!=before.st_size or _signature(before)!=_signature(after)
                    or _signature(os.stat(name,dir_fd=fd,follow_symlinks=False))!=_signature(before)):
                    raise ReadFault('ASE_PALETTE_SOURCE_CHANGED')
                if hashlib.sha256(raw).hexdigest()!=digest:raise ReadFault('ASE_PALETTE_DIGEST_MISMATCH')
                parsed=colors(raw)
            except OSError:raise ReadFault('ASE_PALETTE_SOURCE_UNAVAILABLE') from None
        return {'kind':'approved_ase_fixed_rgb_palette','version':'1.0','colors':parsed,'colorCount':len(parsed),
                'namesIncluded':False,'storedInEditor':False}
