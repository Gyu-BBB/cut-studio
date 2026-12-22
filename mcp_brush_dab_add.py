"""GFX-04: add a fixed native brush dab at an isolated pixel on transparent artwork."""
from math import floor,hypot
import subprocess

from mcp_brush_dab_remove import (_artwork,_bounds,_disjoint,_publish,_without_dab,
                                  MAX_EDGE,MAX_PIXELS,checked as checked_document)
from mcp_read_store import ReadFault
from mcp_region_rectangle_fill import _registered_png
from mcp_solid_fill_color import GeneratedRasterCopyPublisher
from native_tone import encode

# Pure RGB primaries retain exact RGBA through Canvas8 premultiplication;
# arbitrary RGB would require Chromium color-rounding parity.
COLORS=('#ff0000','#00ff00','#0000ff')
SIZE=48
RADIUS=SIZE//2
TIP={'curve':'linear','hardness':1,'texture':'smooth','spacing':.15}


def checked(project_id,clip_id,track_id,x,y,color_hex,diameter,source_sha256,expected_revision):
    request=checked_document(project_id,clip_id,track_id,1,source_sha256,expected_revision)
    if any(type(p) is not int or not RADIUS+2<=p<=MAX_EDGE-RADIUS-2 for p in (x,y)):
        raise ReadFault('BRUSH_DAB_INVALID_CENTER')
    if type(color_hex) is not str or color_hex not in COLORS or type(diameter) is not int or diameter!=SIZE:
        raise ReadFault('BRUSH_DAB_INVALID_STYLE')
    return request


def _plan(store,request,x,y,color_hex,diameter):
    saved,revision,clip,track,asset,doc,boxes=_artwork(store,request,minimum=1)
    w,h=doc['width'],doc['height']
    if len(boxes)>=8 or x>w-RADIUS-2 or y>h-RADIUS-2:raise ReadFault('BRUSH_DAB_DOCUMENT_UNSUPPORTED')
    stroke={'erase':False,'width':diameter,'color':color_hex,'points':[[x,y,1]],'tip':TIP.copy()}
    _disjoint([*boxes,_bounds(stroke,w,h)])
    return (saved,clip,asset,doc,boxes,stroke),{'ok':True,'kind':'brush_dab_add_preview','projectId':saved['id'],
        'revision':revision,'clipId':clip['id'],'trackId':track['id'],'strokeCount':len(boxes)+1,'filesVerified':False}


def preview_saved(store,project_id,clip_id,track_id,x,y,color_hex,diameter,source_sha256,expected_revision):
    request=checked(project_id,clip_id,track_id,x,y,color_hex,diameter,source_sha256,expected_revision)
    with store._lock:
        return _plan(store,request,x,y,color_hex,diameter)[1]


def _with_dab(pixels,w,boxes,x,y,color_hex):
    # Verify the source has no pixels beyond its prior authored dab boxes.
    out=bytearray(_without_dab(pixels,w,boxes,-1))
    rgb=bytes.fromhex(color_hex[1:])
    # Exact CutStudioBrushTip built-in 48x48, smooth hard tile, native size
    # and full mouse pressure: no browser interpolation or resampling.
    inner=TIP['hardness']*.98
    for j in range(SIZE):
        for i in range(SIZE):
            d=hypot(i+.5-RADIUS,j+.5-RADIUS)/RADIUS
            edge=1-max(0,min(1,(d-inner)/(1-inner)))
            alpha=floor(255*edge+.5)
            if alpha:
                offset=4*((y-RADIUS+j)*w+x-RADIUS+i)
                out[offset:offset+4]=rgb+bytes((alpha,))
    return bytes(out)


class ApprovedBrushDabAddCopyStore(GeneratedRasterCopyPublisher):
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

    def apply(self,project_id,clip_id,track_id,x,y,color_hex,diameter,source_sha256,expected_revision):
        args=(project_id,clip_id,track_id,x,y,color_hex,diameter,source_sha256,expected_revision)
        request=checked(*args)
        if args!=self._approval:raise ReadFault('BRUSH_DAB_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            (project,clip,old,doc,boxes,stroke),plan=_plan(self,request,x,y,color_hex,diameter)
            try:
                (w,h,profile,pixels),signatures=_registered_png(self._media_fd,old,source_sha256,opaque=False,
                    max_edge=MAX_EDGE,max_pixels=MAX_PIXELS,error_tag='BRUSH_DAB')
                raw=encode(w,h,profile,_with_dab(pixels,w,boxes,x,y,color_hex))
                doc['strokes'].append(stroke)
                result=_publish(self,project,clip,old,doc,plan,raw,w,h,signatures,
                                project_id,expected_revision,'brush_dab_add_copy')
            except ReadFault:raise
            except (ValueError,TypeError,KeyError,OSError,subprocess.SubprocessError):
                raise ReadFault('BRUSH_DAB_GENERATION_FAILED') from None
            return {k:v for k,v in result.items() if k!='project'}
