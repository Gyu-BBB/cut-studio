"""Write one real PSD Invert adjustment and its original opaque raster."""
import json
import struct
import threading

import psd_icc
from psd_export_layers import label_bytes
from psd_invert_import import LIMIT, values
from psd_io import HEADER, PSD_MIME
from psd_matte_export import decode
from psd_layers import clean_name
from srgb_still import NEUTRAL, UNSUPPORTED

DENIED = 'Editable adjustment PSD requires one opaque full-canvas RGB8 PNG and a separate full-canvas Invert or Posterize track.'
VERIFY = threading.BoundedSemaphore(1)


def plan(project,frame):
    w,h,fps=(project[k] for k in ('width','height','fps'))
    if (type(frame) is not int or frame<0 or min(w,h)<2 or max(w,h)>1280 or w*h>921600
        or project.get('trackColorAdjustment') or any(c.get('transition') for c in project['clips'])):
        raise ValueError(DENIED)
    recipe=project.get('trackAdjustment',{})
    if recipe.get('operation') not in ('invert','posterize') or recipe.get('bounds')!=[0,0,1,1]:
        raise ValueError(DENIED)
    tracks={t['id']:t for t in project['tracks']}
    owner=recipe['ownerId']
    if any(c['trackId']==owner for c in project['clips']):
        raise ValueError(DENIED)
    active=[c for c in project['clips'] if not tracks[c['trackId']]['muted'] and
            round(c['start']*fps)<=frame<round((c['start']+c['duration'])*fps)]
    if len(active)!=1:
        raise ValueError(DENIED)
    c=active[0]
    ids=list(tracks)
    if ([c['trackId']]!=recipe['targetIds'] or ids.index(c['trackId'])>=ids.index(owner) or
        c['kind']!='image' or (c.get('x'),c.get('y'))!=(.5,.5) or
        any(c.get(k,v)!=v for k,v in NEUTRAL.items()) or any(c.get(k) for k in UNSUPPORTED) or
        c.get('freezeAt') is not None):
        raise ValueError(DENIED)
    return w,h,tracks[c['trackId']]['name'],tracks[owner]['name'],c['assetId'],recipe['enabled'] and not tracks[owner]['muted'],recipe.get('levels')


def block(data):
    return struct.pack('>I',len(data))+data


def encode(w,h,base_name,adjustment_name,rgba,enabled,profile,levels=None):
    if (min(w,h)<2 or max(w,h)>1280 or w*h>921600 or len(rgba)!=w*h*4
        or (levels is not None and (type(levels) is not int or not 2<=levels<=255))
        or rgba[3::4]!=b'\xff'*(w*h) or not profile
        or any(name!=clean_name(name,'Layer') or len(name.encode('utf-16-be'))>160
               for name in (base_name,adjustment_name))):
        raise ValueError(DENIED)
    def row(name,bounds,planes,flags,extra=b''):
        return (struct.pack('>iiiiH',*bounds,4)+
                b''.join(struct.pack('>hI',k,n) for k,n in zip((0,1,2,-1),planes,strict=True))+
                b'8BIMnorm'+bytes((255,0,flags,0))+block(bytes(8)+label_bytes(name)+extra))
    tag=b'8BIMnvrt'+bytes(4) if levels is None else b'8BIMpost'+block(struct.pack('>HH',levels,0))
    info=(b'\0\2'+row(base_name,(0,0,h,w),[w*h+2]*4,8)+
          row(adjustment_name,(0,0,0,0),[2]*4,24 if enabled else 26,tag)+
          b''.join(bytes(2)+rgba[k::4] for k in range(4))+bytes(8))
    info+=bytes(len(info)%2)
    table=values(enabled,levels)
    data=(HEADER.pack(b'8BPS',1,bytes(6),3,h,w,8,3)+bytes(4)+block(psd_icc.resource_bytes(profile))+
          block(block(info)+block(b''))+bytes(2)+b''.join(rgba[k::4].translate(table) for k in range(3)))
    if len(data)>LIMIT:raise ValueError(DENIED)
    return data


def dispatch(handler,validate,read_asset,ffmpeg):
    req=json.loads(handler.data(2*1024**2))
    if type(req) is not dict or req.keys()!={'project','frame'}:raise ValueError(DENIED)
    w,h,name,adjustment,asset,enabled,levels=plan(validate(req['project']),req['frame'])
    profile=psd_icc.srgb()
    if not profile or not VERIFY.acquire(blocking=False):raise ValueError(DENIED)
    try:
        raw=decode(*read_asset(asset),ffmpeg,w,h,profile)
        data=encode(w,h,name,adjustment,raw,enabled,profile,levels)
        handler.send_response(200);handler.safety()
        handler.send_header('Content-Type',PSD_MIME)
        handler.send_header('Content-Disposition','attachment; filename="cut-studio-adjustment.psd"')
        handler.send_header('Content-Length',str(len(data)));handler.end_headers()
        handler.wfile.write(data)
    finally:
        VERIFY.release()
