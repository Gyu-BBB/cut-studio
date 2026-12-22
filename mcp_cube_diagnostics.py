"""Read a strictly bounded owner-approved native 3D LUT and sample RGB8."""
import math

from lut_io import canonical_cube,parse_cube
from mcp_read_store import ReadFault
from mcp_staged_data_read import ApprovedStagedReadStore

MAX_BYTES=4096
MAX_SIZE=4


def _parse(raw):
    try:
        size,rows=parse_cube(raw.decode('ascii'))
        if not 2<=size<=MAX_SIZE:raise ValueError()
        # Match the native storage pipeline (the renderer reads canonical ASCII,
        # not the original undecimalized values or TITLE comments).
        return parse_cube(canonical_cube(size,rows).decode('ascii'))
    except (UnicodeError,ValueError,OverflowError):
        raise ReadFault('CUBE_NORMALIZED_3D_REQUIRED') from None


def _trilinear(size,rows,input_rgb):
    coords=[value*(size-1)/255 for value in input_rgb]
    lo=[math.floor(c) for c in coords]
    hi=[min(size-1,l+1) for l in lo]
    fraction=[x-l for x,l in zip(coords,lo)]
    rgb=[0.0]*3
    # Conventional .cube ordering: red index varies fastest, then green, blue.
    for bit_b in (0,1):
        for bit_g in (0,1):
            for bit_r in (0,1):
                bits=(bit_r,bit_g,bit_b)
                r,g,b=[hi[i] if bit else lo[i] for i,bit in enumerate(bits)]
                weight=math.prod(fraction[i] if bit else 1-fraction[i] for i,bit in enumerate(bits))
                values=rows[r+size*(g+size*b)]
                for channel,value in enumerate(values):rgb[channel]+=value*weight
    return [min(255,max(0,math.floor(v*255+.5))) for v in rgb]


class ApprovedCubeDiagnosticsStore(ApprovedStagedReadStore):
    prefix='CUBE_DIAGNOSTICS'
    suffix='.cube'
    max_bytes=MAX_BYTES

    def get_approved_cube_diagnostics(self,approval_id,red,green,blue):
        input_rgb=[red,green,blue]
        if any(type(v) is not int or not 0<=v<=255 for v in input_rgb):
            raise ReadFault('INVALID_CUBE_DIAGNOSTICS_ARGUMENTS')
        size,rows=_parse(self._approved_bytes(approval_id))
        return {'kind':'approved_3d_cube_diagnostics','gridSize':size,'gridPointCount':size**3,
                'interpolation':'trilinear','inputRgb8':input_rgb,'outputRgb8':_trilinear(size,rows,input_rgb),
                'registeredInEditor':False,'namesIncluded':False}
