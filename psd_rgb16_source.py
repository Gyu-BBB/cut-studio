"""Locally retained original for an unmodified RGB16 layer-copy stack."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import tempfile

MAX_RECEIPT = 4096
MAX_SOURCE = 24 * 1024**2
MAX_PNG = 9 * 1024**2
MAX_ARCHIVE_BYTES = 512 * 1024**2
DIR = 'psd-rgb16-sources'
DENIED = 'Only the original unedited PSD layer copy in this local project can download its exact 16-bit source.'
PROJECT_ID = re.compile(r'[a-zA-Z0-9_-]{1,64}')
ASSET_ID = re.compile(r'[0-9a-f]{32}')


def digest(body):
    return hashlib.sha256(body).hexdigest()


def read_bounded(path, limit, *, related_root=None):
    if path.parent.is_symlink() or (related_root is not None and path.parent.resolve() != related_root.resolve()):
        raise ValueError(DENIED)
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as file:
        st=os.fstat(file.fileno())
        if not stat.S_ISREG(st.st_mode) or not 0 < st.st_size <= limit:
            raise ValueError(DENIED)
        data=file.read(limit+1)
        if len(data)!=st.st_size:
            raise ValueError(DENIED)
        return data


def stage(body,stage_path,root,pid,fps,w,h,layers,*,media_stage=None):
    if not PROJECT_ID.fullmatch(pid) or fps not in (24,25,30,50,60):
        raise ValueError(DENIED)
    root.mkdir(mode=0o700,exist_ok=True)
    if root.is_symlink():
        raise ValueError(DENIED)
    total=sum(x.lstat().st_size for x in root.glob('*.source'))
    if total+len(body)+MAX_RECEIPT+4>MAX_ARCHIVE_BYTES:
        raise ValueError('The local 16-bit PSD source archive has reached its storage limit.')
    media_stage=media_stage if media_stage is not None else stage_path.parent/'stage'
    records=[]
    for layer in layers:
        ident=layer['asset']['id']
        rgba=read_bounded(media_stage/(ident+'.png'),MAX_PNG)
        records.append({'assetId':ident,'name':layer['name'],'visible':layer['visible'],
                        'opacity':layer['opacity'],'pngDigest':digest(rgba),'blendMode':layer.get('blendMode','normal')})
    receipt=json.dumps({'version':1,'originalDigest':digest(body),'originalSize':len(body),
        'pid':pid,'fps':fps,'width':w,'height':h,'layers':records},ensure_ascii=True,separators=(',',':')).encode()
    if len(receipt)>MAX_RECEIPT:
        raise ValueError(DENIED)
    with stage_path.open('xb') as f:
        f.write(struct.pack('>I',len(receipt))); f.write(receipt); f.write(body)
    return root/(records[0]['assetId']+'.source')


def untouched(actual,receipt,normalize,read_asset,media,*,layer_edits=False):
    context={'id':receipt['pid'],'width':receipt['width'],'height':receipt['height'],'fps':receipt['fps']}
    if any(actual[k]!=v for k,v in context.items()) or actual.get('trackAdjustment') or actual.get('trackColorAdjustment'):
        return False
    clips=actual['clips']
    by_track={c['trackId']:c for c in clips}
    if not 1<=len(clips)==len(by_track)==len(receipt['layers'])<=3:
        return False
    tracks=[t for t in actual['tracks'] if t['id'] in by_track]
    expected_tracks=[];expected_clips=[];ordered=[by_track[t['id']] for t in tracks]
    for index,(track,clip,item) in enumerate(zip(tracks,ordered,receipt['layers'])):
        if clip.get('assetId')!=item['assetId']:
            return False
        a,p=read_asset(item['assetId'])
        if not ASSET_ID.fullmatch(item['assetId']) or a['type']!='image' or p.name!=item['assetId']+'.png':
            return False
        if digest(read_bounded(p,MAX_PNG,related_root=media))!=item['pngDigest']:
            return False
        if layer_edits:
            opacity=round(clip['opacity']*255)
            if abs(opacity/255-clip['opacity'])>1e-10:
                return False
            label=track['name']
            if (not label or len(label.encode('utf-16-be'))>160 or label.strip()!=label
                or not all(c.isprintable() for c in label)):
                return False
        expected_tracks.append({'id':track['id'],'name':track['name'] if layer_edits else item['name'],
                                'type':'visual','muted':track['muted'] if layer_edits else not item['visible']})
        mode=clip.get('blendMode','normal') if layer_edits else item.get('blendMode','normal')
        if mode not in ('normal','multiply') or index==0 and mode!='normal':
            return False
        expected_clips.append({'id':clip['id'],'trackId':track['id'],'kind':'image','assetId':item['assetId'],
                               'start':0,'duration':4,'opacity':clip['opacity'] if layer_edits else item['opacity'],**({'blendMode':mode} if mode!='normal' else {})})
    expected=normalize({'version':1,**context,'tracks':expected_tracks,'clips':expected_clips,
                        'assets':[{'id':x['assetId']} for x in expected_clips]})
    return tracks==expected['tracks'] and ordered==expected['clips']


def original_for(actual,normalize,read_asset,media,*,layer_edits=False):
    visual={c['trackId']:c for c in actual['clips']}
    first=next(visual[t['id']] for t in actual['tracks'] if t['id'] in visual)
    ident=first.get('assetId') or ''
    if not ASSET_ID.fullmatch(ident):
        raise ValueError(DENIED)
    local=media.parent/DIR
    packed=read_bounded(local/(ident+'.source'),4+MAX_RECEIPT+MAX_SOURCE,related_root=local)
    n,=struct.unpack_from('>I',packed)
    if not 0<n<=MAX_RECEIPT or len(packed)<=n+4:
        raise ValueError(DENIED)
    receipt=json.loads(packed[4:4+n])
    original=packed[4+n:]
    if (receipt['version']!=1 or len(original)!=receipt['originalSize'] or digest(original)!=receipt['originalDigest']
            or not untouched(actual,receipt,normalize,read_asset,media,layer_edits=layer_edits)):
        raise ValueError(DENIED)
    return original


def archive_from_package(original,actual,normalize,local,working,media):
    # A sender's declarations and receipt are not sufficient on another Mac:
    # independently reconstruct the exact derived pixels/ICC/container.
    from psd_rgb16_copy import read
    from psd_layers import image
    w,h,profile,records=read(original,3,(actual['width'],actual['height']))
    by_track={c['trackId']:c for c in actual['clips']}
    ordered=[by_track[t['id']] for t in actual['tracks'] if t['id'] in by_track]
    if len(ordered)!=len(records) or len(actual['clips'])!=len(records):
        raise ValueError(DENIED)
    receipt={'pid':actual['id'],'fps':actual['fps'],'width':w,'height':h,'layers':[]}
    with tempfile.TemporaryDirectory(dir=working) as tmp:
        for i,(clip,record) in enumerate(zip(ordered,records)):
            ident=clip.get('assetId') or ''
            if not ASSET_ID.fullmatch(ident) or ident not in local:
                raise ValueError(DENIED)
            expected=Path(tmp)/f'{i}.png'
            image(expected,w,h,{**record,'opacity':255},record['channels'],profile)
            png=read_bounded(expected,MAX_PNG)
            if png!=read_bounded(working/(ident+'.png'),MAX_PNG):
                raise ValueError(DENIED)
            receipt['layers'].append({'assetId':ident,'name':record['name'],'visible':record['visible'],
                      'opacity':record['opacity']/255,'pngDigest':digest(png),'blendMode':record.get('blendMode','normal')})
    def asset_lookup(ident):
        a,_=local[ident]
        return a,working/(ident+'.png')
    if not untouched(actual,receipt,lambda project:normalize(project,isolated_assets=local),asset_lookup,working):
        raise ValueError(DENIED)
    staged=working/'rgb16-package-archive.source'
    layers=[{**item,'asset':{'id':item['assetId']}} for item in receipt['layers']]
    destination=stage(original,staged,media.parent/DIR,actual['id'],actual['fps'],w,h,layers,media_stage=working)
    return staged,destination


def dispatch(handler,normalize,read_asset,media):
    try:
        if handler.headers.get('Range'):
            raise ValueError(DENIED)
        actual=normalize(json.loads(handler.data(3*1024**2)))
        original=original_for(actual,normalize,read_asset,media)
    except (KeyError,TypeError,ValueError,OSError,struct.error,StopIteration):
        return handler.payload(422,{'error':DENIED})
    return handler.file(Path('cut-studio-original-rgb16.psd'),downloadable=True,approved_body=original)
