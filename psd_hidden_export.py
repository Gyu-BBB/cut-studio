"""Native opt-in hidden-layer PSD snapshot: opaque visible-only parity lane.

No caller media path, effect stripping, rendering or project write. Private
registered originals are opened only after explicit acknowledgement and a
strict three ordinary active image-layer snapshot has been admitted.
"""
import json
import os
import shutil
import struct
import tempfile
import threading
from math import floor

from edit_preflight import _FPS,_frame,_index,_number
from mcp_region_rectangle_fill import _registered_png
from mcp_range_plan_store import _signature,_source_metadata,_technical_fields
from mcp_read_store import DIR_FLAGS,ReadFault,_pairs,_unknown_constant
from mcp_still_psd_export import W,H,MAX_FRAME
import psd_export_layers
import psd_icc
from psd_io import PSD_MIME

PARITY_ERROR='Visible Canvas composite differs from the verified hidden PSD model; no file was saved.'


class ParityError(ValueError):pass


ERROR='Hidden layer PSD requires two fully opaque, unscaled visible PNG layers and one muted binary-alpha PNG layer at 1280×720. Hidden pixels remain recoverable.'
LOCK=threading.BoundedSemaphore(1)
MAX_MANIFEST=2*1024**2
COMPOSITE_BYTES=W*H*4
# The new route must not silently normalize unsupported content away: allow
# only the native base image clip fields plus documented exact neutral
# defaults populated by server.validate() when reopening an ordinary save.
PROJECT_FIELDS={'version','id','name','width','height','fps','tracks','assets','clips',
                'markers','exportRange','mediaBin'}
TRACK_FIELDS={'id','name','type','muted','locked','syncRipple','editOff','insertTarget'}
REQUIRED_CLIP={'id','assetId','trackId','kind','start','duration'}
GEOMETRY={'x','y','scale','opacity'}
NEUTRAL={
    'sourceIn':0,'rotation':0,'brightness':0,'volume':1,'endX':None,'endY':None,
    'contrast':1,'saturation':1,'cropLeft':0,'cropRight':0,'cropTop':0,'cropBottom':0,
    'maskShape':'none','maskX':.5,'maskY':.5,'maskWidth':.7,'maskHeight':.7,
    'maskFeather':0,'maskInvert':False,'fadeIn':0,'fadeOut':0,
    'audioFadeIn':0,'audioFadeOut':0,
}


def _need(ok):
    if not ok:raise ValueError(ERROR)


def _neutral(value,want):
    if type(want) is bool or want is None:return value is want
    if type(want) in (int,float):return _number(value) and value==want
    return type(value) is type(want) and value==want


def project_rows(p,frame):
    """Native-only admission. Do not expand the existing MCP raster lane."""
    tracks=_index(p['tracks'],3,3);clips=_index(p['clips'],3,3);assets=_index(p['assets'],3,3)
    _need(tracks is not None and clips is not None and assets is not None)
    by_track={}
    for c in clips.values():
        asset,track=assets[c['assetId']],tracks[c['trackId']]
        _need(c['trackId'] not in by_track and asset.get('type')=='image'
              and asset.get('hasAudio') is False and asset.get('url')=='/media/'+asset['id']
              and not any(k in asset for k in ('nativeHdr10','previewUrl','previewFilename','colorConversion'))
              and isinstance(asset.get('name'),str) and asset['name'].lower().endswith('.png'))
        start,count=_frame(c['start'],p['fps']),_frame(c['duration'],p['fps'])
        _need(start is not None and count is not None and count>=1 and start<=frame<start+count)
        w,h=asset.get('width'),asset.get('height')
        _need(all(type(v) is int and v>0 for v in (w,h)) and ((w,h)==(W,H) or max(w,h)<=320))
        x,y,scale,opacity=(c.get(k,v) for k,v in (('x',.5),('y',.5),('scale',1),('opacity',1)))
        visible=track.get('muted',False) is False
        _need(all(_number(v) for v in (x,y,scale,opacity))
              and .05<=scale<=4 and 0<=x<=1 and 0<=y<=1
              and opacity in (.25,.5,.75,1) and (not visible or opacity==1)
              and min(W/w,H/h)*scale==1)
        left,top=x*W-w/2,y*H-h/2
        _need(0<=left<=W-w and 0<=top<=H-h and left==int(left) and top==int(top))
        name=track.get('name')
        _need(isinstance(name,str) and 0<len(name)<=80)
        by_track[c['trackId']]=(asset,name,int(left),int(top),w,h,opacity,visible)
    rows=[by_track[t] for t in tracks]
    return sum(r[-1] for r in rows),rows


def prepare_native(fd,rows):
    # The registered PNG decoder accepts only 8-bit RGB/RGBA with optional
    # sRGB/pHYs, no gamma/ICC/animation/orientation conversion. Opaque visible
    # source pixels at integer native dimensions require replacement, not
    # fractional source-over arithmetic. Hidden raster never enters composite.
    composite=bytearray(b'\0\0\0\xff'*(W*H))
    layers=[];opacities=[];visibilities=[];signatures={}
    for asset,name,left,top,w,h,opacity,visible in rows:
        (_,_,_,pixels),source=_registered_png(fd,asset,opaque=visible,
                                              max_edge=W,max_pixels=W*H,error_tag='NATIVE_HIDDEN_PSD')
        signatures.update(source)
        _need(all(v in (0,255) for v in pixels)
              and not any(not pixels[i+3] and any(pixels[i:i+3]) for i in range(0,len(pixels),4))
              and any(pixels[3::4]))
        layer=bytearray(COMPOSITE_BYTES)
        for y in range(h):
            off=4*((top+y)*W+left)
            row=pixels[y*w*4:(y+1)*w*4]
            layer[off:off+w*4]=row
            if visible:composite[off:off+w*4]=row
        layers.append((name,memoryview(layer)));opacities.append(floor(opacity*255+.5));visibilities.append(visible)
    _need(len(visibilities)==3 and visibilities.count(False)==1)
    return memoryview(composite),(layers,opacities,visibilities),signatures

def request_project(data):
    _need(type(data) is dict and data.keys()=={'project','frame','includeHidden'}
          and data['includeHidden'] is True and type(data['frame']) is int and 0<=data['frame']<=MAX_FRAME)
    p=data['project']
    _need(type(p) is dict and p.keys()-{'binMetadata','binSubclips'}<=PROJECT_FIELDS and type(p.get('version')) is int and p['version']==1
          and type(p.get('width')) is int and type(p.get('height')) is int and (p['width'],p['height'])==(W,H)
          and type(p.get('fps')) is int and p['fps'] in _FPS)
    tracks=_index(p.get('tracks'),3,3)
    clips=_index(p.get('clips'),3,3)
    assets=_index(p.get('assets'),3,3)
    _need(tracks is not None and clips is not None and assets is not None)
    _need(all(t.keys()<=TRACK_FIELDS and t.get('type')=='visual' and type(t.get('muted',False)) is bool
              and type(t.get('locked',False)) is bool and type(t.get('syncRipple',False)) is bool
              for t in tracks.values()) and sum(t.get('muted',False) is True for t in tracks.values())==1)
    for c in clips.values():
        _need(REQUIRED_CLIP<=c.keys()<=REQUIRED_CLIP|GEOMETRY|NEUTRAL.keys() and c['kind']=='image'
              and type(c['assetId']) is str and type(c['trackId']) is str
              and c['assetId'] in assets and c['trackId'] in tracks
              and all(_number(c[k]) for k in ('start','duration'))
              and all(_number(c[k]) for k in GEOMETRY if k in c)
              and all(_neutral(c[k],v) for k,v in NEUTRAL.items() if k in c))
    _need({c['assetId'] for c in clips.values()}==set(assets)
          and {c['trackId'] for c in clips.values()}==set(tracks))
    # Verify geometry and active-frame constraints using caller-declared
    # metadata before touching registered files. Canonical metadata is pinned
    # and the same projection repeated immediately afterward.
    visible,_=project_rows(p,data['frame'])
    _need(visible==2)
    return p,data['frame']


def export(data,media,out,visible_capture):
    _need(type(visible_capture) is bytes and len(visible_capture)==COMPOSITE_BYTES)
    try:p,frame=request_project(data)
    except (ReadFault,ValueError,TypeError,KeyError,ArithmeticError,RecursionError):
        raise ValueError(ERROR) from None
    if not LOCK.acquire(blocking=False):raise ValueError(ERROR)
    fd=None
    try:
        fd=os.open(media,DIR_FLAGS)
        authoritative=[];signatures={}
        for claimed in p['assets']:
            aid=claimed['id'];side=aid+'.json';name=aid+'.png'
            side_before=os.stat(side,dir_fd=fd,follow_symlinks=False)
            source_before=os.stat(name,dir_fd=fd,follow_symlinks=False)
            actual=_source_metadata(fd,aid)
            _need(actual.get('filename')==name and actual.get('type')=='image'
                  and actual.get('hasAudio') is False
                  and _technical_fields(actual)==_technical_fields(claimed)
                  and actual.get('sourceMetadata')==claimed.get('sourceMetadata')
                  and actual.get('sourceColor')==claimed.get('sourceColor')
                  and actual.get('url')==claimed.get('url')=='/media/'+aid)
            signatures[side]=_signature(side_before);signatures[name]=_signature(source_before)
            authoritative.append({k:v for k,v in actual.items() if k not in ('filename','previewFilename')})
        visible,rows=project_rows(p|{'assets':authoritative},frame)
        _need(visible==2)
        # The app's exact existing decoder and compositing path is reused.
        # No external renderer, source file path supplied by caller, or
        # arbitrary hidden pixels are introduced by this route.
        composite,prepared,observed=prepare_native(fd,rows)
        _need(observed==signatures)
        # Untrusted browser capture is accepted only if it exactly matches
        # the independently reconstructed whole visible frame. No tolerance
        # or arbitrary pixel substitutions. If Canvas rounding differs,
        # refuse without any download until a model is independently proved.
        if composite!=visible_capture:raise ParityError(PARITY_ERROR)
        profile=psd_icc.srgb()
        _need(profile is not None)
        layers,opacities,visibility=prepared
        psd_export_layers.encode(out,W,H,memoryview(visible_capture),layers,opacities=opacities,
                                 profile=profile,visibilities=visibility)
        _need(all(_signature(os.stat(name,dir_fd=fd,follow_symlinks=False))==signature
                  for name,signature in signatures.items()))
    except ParityError:raise ValueError(PARITY_ERROR) from None
    except (OSError,ReadFault,ValueError,TypeError,KeyError,ArithmeticError,RecursionError):
        raise ValueError(ERROR) from None
    finally:
        if fd is not None:os.close(fd)
        LOCK.release()


def dispatch(handler,media):
    try:
        raw=handler.data(4+MAX_MANIFEST+COMPOSITE_BYTES)
        _need(type(raw) is bytes and len(raw)>4)
        size=struct.unpack_from('>I',raw)[0]
        _need(0<size<=MAX_MANIFEST and len(raw)==4+size+COMPOSITE_BYTES)
        data=json.loads(raw[4:4+size].decode('utf-8'),object_pairs_hook=_pairs,parse_constant=_unknown_constant)
        visible_capture=raw[4+size:]
    except (ValueError,TypeError,UnicodeError,RecursionError,struct.error):raise ValueError(ERROR) from None
    # No HTTP bytes are sent until the entire snapshot and file pin check
    # succeed; incomplete/changed input cannot produce a partial download.
    with tempfile.TemporaryFile(prefix='cut-hidden-raster-psd-') as out:
        export(data,media,out,visible_capture)
        size=out.tell();out.seek(0)
        handler.send_response(200)
        handler.send_header('Content-Type',PSD_MIME)
        handler.send_header('Content-Disposition','attachment; filename="cut-studio-includes-hidden-layers.psd"')
        handler.send_header('X-Content-Type-Options','nosniff')
        handler.send_header('Cache-Control','no-store')
        handler.send_header('Content-Length',str(size))
        handler.end_headers()
        shutil.copyfileobj(out,handler.wfile,length=1024*1024)
