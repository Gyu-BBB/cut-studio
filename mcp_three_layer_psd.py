"""XCH-09: scoped three registered binary-alpha RGB PNGs, native placed PSD layers."""
from math import floor
from clip_opacity_edit import ordinary_visual_error
from edit_preflight import _frame,_index,_number
from mcp_approved_render import _private
from mcp_read_store import REVISION,ReadFault,_id
from mcp_region_rectangle_fill import DIGEST,_registered_png
from mcp_still_psd_export import ApprovedStillPsdExportStore,W,H,MAX_FRAME,_NEUTRAL
import psd_export_layers

def checked(pid,frame,digests,rev):
    _id(pid)
    if type(frame) is not int or not 0<=frame<=MAX_FRAME or type(digests) is not list or len(digests)!=3 or any(type(d) is not str or not DIGEST.fullmatch(d) for d in digests):
        raise ReadFault('THREE_PSD_INVALID_APPROVAL')
    if type(rev) is not str or not REVISION.fullmatch(rev):raise ReadFault('INVALID_REVISION')

def plan(store,pid,frame,digests,rev):
    checked(pid,frame,digests,rev)
    summary,_,_,project=store._read(pid,include_project=True)
    if summary['revision']!=rev:raise ReadFault('REVISION_MISMATCH')
    if (project.get('width'),project.get('height'))!=(W,H) or not 0<=frame<summary['durationFrames'] or project.get('stillWorkingColor'):
        raise ReadFault('THREE_PSD_PROJECT_FRAME_UNSUPPORTED')
    tracks=_index(project.get('tracks'),3,1);clips=_index(project.get('clips'),3,1);assets=_index(project.get('assets'),3,1)
    if not tracks or not clips or not assets or not len(tracks)==len(clips)==len(assets)==3:
        raise ReadFault('THREE_PSD_REQUIRES_THREE_REGISTERED_IMAGES')
    rows={}
    for c in clips.values():
        tid,aid=c.get('trackId'),c.get('assetId')
        if type(tid) is not str or type(aid) is not str:raise ReadFault('THREE_PSD_SCOPE_UNSUPPORTED')
        track,asset=tracks.get(tid),assets.get(aid)
        if (tid in rows or not track or not asset or asset.get('hasAudio') is not False
            or ordinary_visual_error(project,c,track,clips,assets,kinds=('image',))
            or any(c.get(k,v)!=v for k,v in _NEUTRAL.items() if k!='opacity')
            or any(c.get(k) for k in ('frei0rVideoInvert','frei0rStillInvert','overlays','maskSourceSpan','frameInterpolation','privacyMosaic','maskFeather','maskInvert'))
            or asset.get('url')!='/media/'+aid or any(asset.get(k) for k in ('nativeHdr10','previewUrl','colorConversion'))
            or not isinstance(asset.get('name'),str) or not asset['name'].lower().endswith('.png')):
            raise ReadFault('THREE_PSD_SCOPE_UNSUPPORTED')
        start,count=_frame(c.get('start'),project['fps']),_frame(c.get('duration'),project['fps'])
        if start is None or count is None or not start<=frame<start+count:raise ReadFault('THREE_PSD_LAYER_NOT_ACTIVE')
        w,h=asset.get('width'),asset.get('height')
        if not all(type(d) is int and d>0 for d in (w,h)) or (w,h)!=(W,H) and max(w,h)>320:
            raise ReadFault('THREE_PSD_SOURCE_SIZE_UNSUPPORTED')
        x,y,scale,opacity=(c.get(k,v) for k,v in (('x',.5),('y',.5),('scale',1),('opacity',1)))
        if (not all(_number(v) for v in (x,y,scale,opacity)) or not .05<=scale<=4 or not 0<=x<=1 or not 0<=y<=1
            or opacity not in (.25,.5,.75,1) or min(W/w,H/h)*scale!=1):
            raise ReadFault('THREE_PSD_GEOMETRY_UNSUPPORTED')
        left,top=x*W-w/2,y*H-h/2
        if not 0<=left<=W-w or not 0<=top<=H-h or left!=int(left) or top!=int(top):raise ReadFault('THREE_PSD_GEOMETRY_UNSUPPORTED')
        name=track.get('name')
        if not isinstance(name,str) or not name or len(name)>80:raise ReadFault('THREE_PSD_TRACK_LABEL_UNSUPPORTED')
        rows[tid]=(asset,name,int(left),int(top),w,h,opacity,not track.get('muted'))
    if {r[0]['id'] for r in rows.values()}!=set(assets):raise ReadFault('THREE_PSD_SCOPE_UNSUPPORTED')
    visible=sum(r[-1] for r in rows.values())
    if visible<2:raise ReadFault('THREE_PSD_VISIBLE_COUNT_UNSUPPORTED')
    return {'ok':True,'kind':'three_psd_export_preview','projectId':pid,'revision':rev,'frame':frame,
            'layerCount':visible,'width':W,'height':H,'hiddenOmitted':3-visible},[rows[t] for t in tracks]

def prepare(store,rows,digests):
    composite=bytearray(b'\x00\x00\x00\xff'*(W*H));layers=[];signatures={};opacities=[]
    for (asset,name,left,top,w,h,opacity,visible),digest in zip(rows,digests):
        (_,_,_,pixels),source=_registered_png(store._media_fd,asset,digest,opaque=False,max_edge=W,max_pixels=W*H,error_tag='THREE_PSD')
        signatures.update(source)
        # Bounded native Canvas parity: binary alpha and RGB channel endpoints.
        # Reject any hidden RGB even when alpha is zero, rather than preserving unseen content.
        if any(v not in (0,255) for v in pixels) or any(not pixels[i+3] and any(pixels[i:i+3]) for i in range(0,len(pixels),4)):
            raise ReadFault('THREE_PSD_SOURCE_PIXEL_PROFILE_UNSUPPORTED')
        if not visible:continue
        if not any(pixels[3::4]):raise ReadFault('THREE_PSD_EMPTY_SOURCE_UNSUPPORTED')
        a=floor(opacity*255+.5);raw_opacity=(w,h)==(W,H)
        layer=bytearray(W*H*4)
        for y in range(h):
            base=4*((top+y)*W+left)
            for x in range(w):
                i=(y*w+x)*4
                if not pixels[i+3]:continue
                j=base+x*4
                rgb=pixels[i:i+3]
                layer[j:j+4]=rgb+bytes((255 if raw_opacity else a,))
                for ch in range(3):composite[j+ch]=(composite[j+ch]*(255-a)+rgb[ch]*a+127)//255
        layers.append((name,memoryview(layer)));opacities.append(a if raw_opacity else 255)
    return memoryview(composite),(layers,opacities),signatures

class ApprovedThreeLayerPsdStore(ApprovedStillPsdExportStore):
    check=staticmethod(checked)
    plan=staticmethod(plan)
    prepare=staticmethod(prepare)
    receipt_kind='three_psd_export_receipt'
    def _private(self):
        if not all(_private(fd) for fd in (self._fd,self._media_fd,self._render_output_fd)):raise ReadFault('THREE_PSD_ROOT_NOT_PRIVATE')
    def encode(self,target,composite,data,profile):
        layers,opacities=data
        psd_export_layers.encode(target,W,H,composite,layers,opacities=opacities,profile=profile)
    def preview(self,pid,frame,digests,rev):
        if (pid,frame,tuple(digests),rev)!=self._approval:raise ReadFault('STILL_PSD_NOT_APPROVED')
        with self._lock:
            self._private();return plan(self,pid,frame,digests,rev)[0]
