"""Explicit exact three-layer PSD preserving one muted ordinary PNG raster.

Never selected by the default visible-only snapshot. The operator separately
authorizes exporting hidden pixel data into the private output.
"""
from math import floor

from mcp_read_store import ReadFault
from mcp_region_rectangle_fill import _registered_png
from mcp_three_layer_psd import ApprovedThreeLayerPsdStore, plan
from mcp_still_psd_export import W,H
import psd_export_layers


def hidden_plan(store,pid,frame,digests,rev):
    # Read the exact revision before projection: malformed truthy strings
    # must not become exportable hidden content via Python truthiness.
    summary,_,_,project=store._read(pid,include_project=True)
    if summary['revision']!=rev:raise ReadFault('REVISION_MISMATCH')
    tracks=project.get('tracks',[])
    if (type(tracks) is not list or any(type(t.get('muted',False)) is not bool for t in tracks)
            or sum(t.get('muted',False) is True for t in tracks)!=1):
        raise ReadFault('HIDDEN_PSD_REQUIRES_ONE_MUTED_RASTER')
    info,rows=plan(store,pid,frame,digests,rev)
    # The ordinary route can omit one hidden source; here precisely one is
    # required. No inactive/additional/unknown source is brought into scope.
    if info['hiddenOmitted']!=1 or info['layerCount']!=2:
        raise ReadFault('HIDDEN_PSD_REQUIRES_ONE_MUTED_RASTER')
    return {k:v for k,v in info.items() if k not in ('kind','hiddenOmitted','layerCount')}|{
        'kind':'hidden_psd_export_preview','layerCount':3,'hiddenIncluded':1,
        'hiddenPixelsRemainInFile':True},rows


def prepare_hidden(store,rows,digests):
    composite=bytearray(b'\x00\x00\x00\xff'*(W*H))
    layers=[];signatures={};opacities=[];visible_flags=[]
    for (asset,name,left,top,w,h,opacity,visible),digest in zip(rows,digests):
        (_,_,_,pixels),source=_registered_png(store._media_fd,asset,digest,opaque=False,
                                             max_edge=W,max_pixels=W*H,error_tag='HIDDEN_PSD')
        signatures.update(source)
        # Same exact binary-alpha and RGB endpoint domain as visible-only
        # approved export. Refuse invisible RGB under zero pixel alpha.
        if (any(v not in (0,255) for v in pixels)
                or any(not pixels[i+3] and any(pixels[i:i+3]) for i in range(0,len(pixels),4))
                or not any(pixels[3::4])):
            raise ReadFault('HIDDEN_PSD_SOURCE_PIXEL_PROFILE_UNSUPPORTED')
        a=floor(opacity*255+.5)
        layer=bytearray(W*H*4)
        for y in range(h):
            base=4*((top+y)*W+left)
            for x in range(w):
                i=(y*w+x)*4
                if not pixels[i+3]:continue
                j=base+x*4
                rgb=pixels[i:i+3]
                # Preserve source alpha and independent PSD opacity metadata;
                # never mix the muted layer into the embedded composite.
                layer[j:j+4]=rgb+b'\xff'
                if visible:
                    for ch in range(3):
                        composite[j+ch]=(composite[j+ch]*(255-a)+rgb[ch]*a+127)//255
        layers.append((name,memoryview(layer)))
        opacities.append(a);visible_flags.append(visible)
    if visible_flags.count(False)!=1 or len(visible_flags)!=3:
        raise ReadFault('HIDDEN_PSD_REQUIRES_ONE_MUTED_RASTER')
    return memoryview(composite),(layers,opacities,visible_flags),signatures


class ApprovedHiddenLayerPsdStore(ApprovedThreeLayerPsdStore):
    plan=staticmethod(hidden_plan)
    prepare=staticmethod(prepare_hidden)
    receipt_kind='hidden_psd_export_receipt'

    def preview(self,pid,frame,digests,rev):
        if (pid,frame,tuple(digests),rev)!=self._approval:
            raise ReadFault('STILL_PSD_NOT_APPROVED')
        with self._lock:
            self._private()
            return self.plan(self,pid,frame,digests,rev)[0]

    def encode(self,target,composite,data,profile):
        layers,opacities,visible_flags=data
        psd_export_layers.encode(target,W,H,composite,layers,opacities=opacities,profile=profile,
                                 visibilities=visible_flags)
