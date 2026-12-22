"""Read ordered normal fixed RGB colors from exactly approved staged ASE bytes."""
import math
import struct

from mcp_read_store import ReadFault
from mcp_staged_data_read import ApprovedStagedReadStore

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


class ApprovedASEPaletteStore(ApprovedStagedReadStore):
    prefix='ASE_PALETTE'
    suffix='.ase'
    max_bytes=MAX_BYTES

    def get_approved_ase_palette(self,approval_id):
        parsed=colors(self._approved_bytes(approval_id))
        return {'kind':'approved_ase_fixed_rgb_palette','version':'1.0','colors':parsed,'colorCount':len(parsed),
                'namesIncluded':False,'storedInEditor':False}
