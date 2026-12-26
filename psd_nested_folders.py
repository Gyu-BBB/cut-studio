"""Opt-in exact visible RGB8 PSD raster hierarchy with two Pass Through levels."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import tempfile
import threading
import uuid

import psd_icc
import psd_layers
from psd_export_layers import label_bytes
from psd_folder_spec import name_ok, normalize, validate_nested_tracks
from psd_group_export import cut
from psd_io import HEADER, PSD_MIME
from psd_normal_matte import decode
from psb_layers import composite_rows, MAX_DECODED_BYTES
from srgb_still import NEUTRAL, UNSUPPORTED

MAX_PIXELS=1_000_000
MAX_BYTES=24*1024**2
MAX_LEAVES=5
MAX_FOLDERS=4
ERROR='Requires an exact sRGB RGB8 PSD with 3–5 ordinary visible raster layers, a loose opaque base and up to two Pass Through folder levels.'
GATE=threading.BoundedSemaphore(1)


def require(ok):
    if not ok:raise ValueError(ERROR)


def section(data):return struct.pack('>I',len(data))+data


def extra_name(extra,*,strict_label=False):
    # Exact simple names, optional Unicode label and a single section divider.
    require(not extra.section().remaining() and not extra.section().remaining())
    n=extra.n('B');fallback=bytes(extra.take(n));name=fallback.decode('mac_roman','strict')
    require(not any(extra.take((-(n+1))%4)))
    seen=set();divider=None
    while extra.remaining():
        sig,key,size=extra.unpack('4s4sI')
        require(sig==b'8BIM' and key in (b'luni',b'lsct') and key not in seen)
        seen.add(key);payload=extra.take(size)
        require(not any(extra.take(size%2)))
        if key==b'luni':
            r=psd_layers.Reader(payload);length=r.n('I')
            require(1<=length<=80 and r.remaining()==length*2)
            name=bytes(r.take(length*2)).decode('utf-16-be','strict')
        else:divider=bytes(payload)
    require(name_ok(name))
    if strict_label:require(fallback==name.encode('mac_roman','replace'))
    return name,divider


def record(info,w,h,*,version=1,standard_order=False,include_hidden=False):
    require(type(standard_order) is bool and (version==1 or not standard_order))
    t,l,b,r,n=info.unpack('iiiiH')
    require(n==4)
    channels=[info.unpack('hI' if version==1 else 'hQ') for _ in range(n)]
    require({k for k,_ in channels}=={0,1,2,-1})
    sig,blend,op,clip,flags,pad=info.unpack('4s4sBBBB')
    require(sig==b'8BIM' and not clip and not pad)
    name,divider=extra_name(info.section(),strict_label=version==2)
    if divider is None:
        require(blend==b'norm' and flags in ((0,8,2,10) if include_hidden else (0,8)) and 1<=op<=255 and 0<=l<r<=w and 0<=t<b<=h
            and all((2<=s<=MAX_BYTES if standard_order or version==2 else s==(r-l)*(b-t)+2) for _,s in channels))
        return {'name':name,'bounds':(l,t,r-l,b-t),'opacity':op,'layout':channels,'folderPath':[],**({'visible':not bool(flags&2)} if include_hidden else {})}
    require((t,l,b,r)==(0,0,0,0) and flags==24 and op==255 and all(s==2 for _,s in channels))
    if divider==bytes((0,0,0,3)) and blend==b'norm':
        return {'marker':'boundary','layout':channels}
    require(divider[:4] in (bytes((0,0,0,1)),bytes((0,0,0,2))) and divider[4:]==b'8BIMpass' and blend in (b'norm',b'pass'))
    return {'marker':'folder','name':name,'closed':divider[3]==2,'layout':channels}


def hierarchy(records):
    # Native accepted section-marker dialect is bottom-to-top. Closing a
    # folder prepends its outer node to all child paths, including subfolders.
    leaves=[];stack=[];folders=0;max_depth=0
    for row in records:
        marker=row.get('marker')
        if marker=='boundary':
            require(len(stack)<2);stack.append(len(leaves));max_depth=max(max_depth,len(stack))
        elif marker=='folder':
            require(stack and stack[-1]<len(leaves) and folders<MAX_FOLDERS)
            start=stack.pop()
            folder={'id':f'f{folders}','name':row['name'],'closed':row['closed']};folders+=1
            for leaf in leaves[start:]:
                leaf['folderPath'].insert(0,folder.copy())
        else:
            leaves.append(row)
    require(not stack and max_depth==2 and 3<=len(leaves)<=MAX_LEAVES)
    return leaves


def validate_pixels(rows,w,h):
    require(3<=len(rows)<=MAX_LEAVES and rows[0]['bounds']==(0,0,w,h) and rows[0]['opacity']==255 and not rows[0]['folderPath'])
    for i,row in enumerate(rows):
        l,t,sw,sh=row['bounds'];area=sw*sh
        require(name_ok(row['name']) and all(type(v) is int for v in row['bounds'])
            and 0<=l<l+sw<=w and 0<=t<t+sh<=h)
        planes=row['channels'];op=row['opacity']
        require(set(planes)=={0,1,2,-1} and all(len(p)==area for p in planes.values()) and type(op) is int and 1<=op<=255)
        alpha=bytes(planes[-1])
        if i==0:require(alpha==b'\xff'*area)
        else:
            # No fully occluded lower pixels, no unreachable RGB beneath
            # zero alpha, no entirely invisible layer.
            require(any(alpha) and (op<255 or 255 not in alpha))
            for k in range(3):
                require(not any(c for c,a in zip(planes[k],alpha,strict=True) if a==0))


def visible_rows(rows,include_hidden):
    require(type(include_hidden) is bool and rows and all(type(r.get("visible",True)) is bool for r in rows))
    hidden=[r for r in rows if not r.get("visible",True)]
    require(rows[0].get("visible",True) and len(hidden)==int(include_hidden) and all(r["folderPath"] for r in hidden))
    return [r for r in rows if r.get("visible",True)]


def read(data,capacity,geometry,*,version=1,standard_order=False,include_hidden=False):
    require(type(data) is bytes and 0<len(data)<=MAX_BYTES and type(capacity) is int and capacity>=3)
    require(version in (1,2) and type(standard_order) is bool and (version==1 or not standard_order))
    require(type(include_hidden) is bool and (not include_hidden or version==1 and standard_order))
    if version==1:w,h=psd_layers.inspect_psd(data)
    else:
        _,_,_,_,h,w,_,_=HEADER.unpack(psd_layers.Reader(data).take(HEADER.size))
        require(0<min(w,h)<=max(w,h)<=8192)
    pixels=w*h
    require(1<=pixels<=MAX_PIXELS and geometry==(str(w),str(h)))
    profile=psd_icc.srgb();require(profile)
    root=psd_layers.Reader(data)
    require(HEADER.unpack(root.take(HEADER.size))==(b'8BPS',version,bytes(6),3,h,w,8,3))
    require(not root.section().remaining() and bytes(root.section().d)==psd_icc.resource_bytes(profile))
    if version==1:lm=root.section();info=lm.section()
    else:
        lm=psd_layers.Reader(root.take(root.n('Q')));size=lm.n('Q');require(size%4==0)
        info=psd_layers.Reader(lm.take(size))
    require(lm.n('I')==0 and not lm.remaining())
    n=info.n('h');require(7<=n<=MAX_LEAVES+2*MAX_FOLDERS)
    records=[record(info,w,h,version=version,standard_order=standard_order,include_hidden=include_hidden) for _ in range(n)]
    # Standard PSD v1 opt-in and PSB v2 use explicit top-down record
    # order. Existing PSD v1 canonical dialect remains unchanged. Plane
    # data always follows the parsed records in original wire order.
    rows=hierarchy(list(reversed(records)) if version==2 or standard_order else records);require(len(rows)<=capacity)
    if version==2:require(w*h*(4*len(rows)+3)<=MAX_DECODED_BYTES)
    exact_compression=standard_order or version==2
    if exact_compression:
        # The explicit standard v1 and dedicated top-down v2 profiles admit
        # exact compression. The legacy v1 wire format remains RAW-only.
        # Local import avoids the ordinary-profile module's dependency on us.
        from psd_ordinary_exact import rasters
        require(sum(size for r in records for _,size in r['layout'])<=info.remaining())
    for r in records:
        if r.get('marker'):
            require(all(info.n('H')==0 for _ in r['layout']))
        else:
            planes={}
            for k,size in r['layout']:
                if exact_compression:
                    # Each cropped leaf owns its own width and height and
                    # declared byte length. Marker planes remain empty RAW.
                    cw,ch=r['bounds'][2:]
                    planes[k]=b''.join(rasters(psd_layers.Reader(info.take(size)),cw,ch,version=version))
                else:
                    require(info.n('H')==0);planes[k]=bytes(info.take(size-2))
            r['channels']=planes
    require(info.remaining()<=(1 if version==1 else 3) and not any(info.take(info.remaining())))
    if not exact_compression:require(root.n('H')==0 and root.remaining()==pixels*3)
    validate_pixels(rows,w,h)
    visible=visible_rows(rows,include_hidden)
    if exact_compression:
        # Validate all exactly bounded merged planar rows, including the
        # per-row/plane reset for RGB8 prediction. No fallback or tolerance.
        for decoded,actual in zip(rasters(root,w,h,3,version=version),composite_rows(visible,w,h),strict=True):
            require(decoded==actual)
    else:
        for actual in composite_rows(rows,w,h):require(root.take(w)==actual)
    require(not root.remaining())
    return w,h,rows


def registration(w,h,rows,store_media,media,*,ordinary_exact=False):
    profile=psd_icc.srgb()
    with tempfile.TemporaryDirectory(prefix='cut-psd-nested-',dir=media.parent) as temp:
        tmp=Path(temp);stage=tmp/'stage';stage.mkdir(mode=0o700);files=[];result=[]
        for i,row in enumerate(rows):
            src=tmp/f'{i}.png'
            psd_layers.image(src,w,h,{**row,'opacity':255},row['channels'],profile)
            ident=uuid.uuid4().hex
            stem=(row['name'].strip(' .')[:76].rstrip(' .') or 'Layer') if ordinary_exact else row['name']
            asset=store_media(src,ident,stem+'.png',media_dir=stage,source_ext='.png',
                              private_png_import=True,preview_timeout=8)
            png,meta=stage/(ident+'.png'),stage/(ident+'.json')
            require(type(asset) is dict and asset.get('id')==ident and asset.get('type')=='image' and asset.get('hasAudio') is False
                and (asset.get('width'),asset.get('height'))==(w,h) and asset.get('url')=='/media/'+ident
                and (not ordinary_exact or type(asset.get('name')) is str and asset['name'].endswith('.png'))
                and not set(asset)&{'previewFilename','previewUrl'} and png.is_file() and not png.is_symlink()
                and meta.is_file() and not meta.is_symlink() and png.stat().st_size==src.stat().st_size
                and png.read_bytes()==src.read_bytes() and 0<meta.stat().st_size<=64*1024)
            saved=json.loads(meta.read_text())
            require(type(saved) is dict and saved.get('filename')==png.name
                and all(saved.get(k)==asset.get(k) for k in ('id','type','hasAudio','width','height','url'))
                and (not ordinary_exact or saved.get('name')==asset.get('name'))
                and not set(saved)&{'previewFilename','previewUrl'})
            files.extend((png.name,meta.name))
            result.append({'name':row['name'],'visible':row.get('visible',True),'opacity':row['opacity']/255,'asset':asset,
                'psdRaster':{'bounds':row['bounds'],**({'ordinaryExact':True} if ordinary_exact else {'folderPath':row['folderPath']})}})
        require({p.name for p in stage.iterdir()}==set(files))
        linked=[]
        try:
            for name in files:
                out=media/name;os.link(stage/name,out);linked.append(out)
        except OSError:
            for p in linked:p.unlink(missing_ok=True)
            raise ValueError(ERROR) from None
        return result


def dispatch_import(handler,store_media,media,*,version=1):
    if not GATE.acquire(blocking=False):return handler.payload(429,{'error':ERROR})
    try:
        try:
            body=handler.data(MAX_BYTES)
            order=handler.headers.get('X-PSD-Standard-Layer-Order')
            require(order in (None,'1') and (version==1 or order is None))
            standard_order=order=='1'
            hidden=handler.headers.get('X-PSD-Include-Hidden')
            require(hidden in (None,'1') and (hidden is None or standard_order))
            include_hidden=hidden=='1'
            w,h,rows=read(body,int(handler.headers.get('X-PSD-Max-Layers','0')),
                tuple(handler.headers.get('X-PSD-Project-'+k) for k in ('Width','Height')),version=version,standard_order=standard_order,include_hidden=include_hidden)
            digest=hashlib.sha256(body).hexdigest()
            consent=handler.headers.get('X-PSD-Confirm-Loss')
            if version==2 or standard_order:require(consent in (None,'1'))
            if consent!='1':
                return handler.payload(409,{'digest':digest,'report':{'width':w,'height':h,'mode':'RGB','depth':8,
                    'layerCount':len(rows),'iccProfile':{'state':'srgb'},**({'format':'PSB'} if version==2 else {}),
                    'issues':[{'code':'nested_hidden_exact_ready' if include_hidden else 'nested_standard_order_ready' if standard_order else 'nested_folder_ready','level':'notice'}]}})
            require(handler.headers.get('X-PSD-Nested-Folder-Digest' if version==1 else 'X-PSB-Nested-Folder-Digest')==digest)
            result=registration(w,h,rows,store_media,media)
            return handler.payload(201,{'layers':result,'mode':'nested-folders'})
        except (ValueError,OSError,TypeError,KeyError):
            return handler.payload(422,{'error':ERROR,'report':{'issues':[{'code':'nested_folder_block','level':'block'}]}})
    finally:GATE.release()


def plan(project,frame,*,include_hidden=False):
    require(type(include_hidden) is bool)
    w,h,fps=(project[k] for k in ('width','height','fps'))
    require(type(frame) is int and frame>=0 and 1<=w*h<=MAX_PIXELS and not project.get('stillWorkingColor')
        and not project.get('trackAdjustment') and not project.get('trackColorAdjustment'))
    tracks=project['tracks'];validate_nested_tracks(tracks)
    active=[]
    for track in tracks:
        clips=[c for c in project['clips'] if c['trackId']==track['id']]
        if not clips:
            require(not track.get('psdRaster'));continue
        require(len(clips)==1 and type(track['muted']) is bool and (include_hidden or not track['muted']) and track['type']=='visual' and not track.get('role')
            and name_ok(track['name']) and 'folderPath' in track.get('psdRaster',{}))
        c=clips[0];origin=normalize(track['psdRaster'],w,h)
        require(round(c['start']*fps)<=frame<round((c['start']+c['duration'])*fps) and c['kind']=='image'
            and (c.get('x'),c.get('y'))==(.5,.5) and not c.get('sourceIn',0) and not c.get('maskPath')
            and c.get('blendMode','normal') in (None,'normal') and c.get('freezeAt') is None
            and all(c.get(k,v)==v for k,v in NEUTRAL.items() if k!='opacity')
            and not any(c.get(k) for k in UNSUPPORTED if k!='blendMode'))
        op=round(c['opacity']*255);require(1<=op<=255 and abs(op/255-c['opacity'])<=1e-10)
        active.append((track['name'],c['assetId'],op,tuple(origin['bounds']),origin['folderPath'],not track['muted']))
    require(3<=len(active)<=MAX_LEAVES and len(active)==len(project['clips']) and len({a[1] for a in active})==len(active)
        and max(len(a[4]) for a in active)==2 and not active[0][4])
    visible_rows([{"visible":a[5],"folderPath":a[4]} for a in active],include_hidden)
    return w,h,active


def write(out,w,h,rows,*,version=1,standard_order=False,include_hidden=False):
    # Exact native raw layer planes. Prefix transitions open boundaries,
    # close deepest first, then emit enclosing open/closed divider names.
    require(type(w) is int and type(h) is int and 1<=w*h<=MAX_PIXELS and min(w,h)>0 and 3<=len(rows)<=MAX_LEAVES)
    require(version in (1,2) and type(standard_order) is bool and (version==1 or not standard_order))
    require(type(include_hidden) is bool and (not include_hidden or version==1 and standard_order))
    visible=visible_rows(rows,include_hidden)
    if version==2:require(max(w,h)<=8192 and w*h*(4*len(rows)+3)<=MAX_DECODED_BYTES)
    if standard_order:require(max(w,h)<=8192)
    validate_nested_tracks([{'psdRaster':normalize({'bounds':list(r['bounds']),'folderPath':r['folderPath']},w,h)} for r in rows])
    require(max(len(r['folderPath']) for r in rows)==2)
    validate_pixels(rows,w,h)
    profile=psd_icc.srgb();require(profile)
    def header(name,bounds,op,flag,tag=b'',blend=b'norm'):
        l,t,sw,sh=bounds
        extra=bytes(8)+label_bytes(name)+tag
        return (struct.pack('>iiiiH',t,l,t+sh,l+sw,4)+b''.join(struct.pack('>hI' if version==1 else '>hQ',k,sw*sh+2) for k in (0,1,2,-1))
            +b'8BIM'+blend+bytes((op,0,flag,0))+section(extra))
    def marker(name,kind):
        trail=b'' if kind==3 else b'8BIMpass'
        return (header(name,(0,0,0,0),255,24,b'8BIMlsct'+section(struct.pack('>I',kind)+trail),b'pass' if standard_order and kind!=3 else b'norm'),None)
    entries=[];old=[]
    for row in rows:
        path=row['folderPath'];common=0
        while common<min(len(old),len(path)) and old[common]==path[common]:common+=1
        entries.extend(marker(f['name'],2 if f['closed'] else 1) for f in reversed(old[common:]))
        entries.extend(marker('</Layer group>',3) for _ in path[common:])
        entries.append((header(row['name'],row['bounds'],row['opacity'],8 if row.get('visible',True) else 10),row['channels']))
        old=path
    entries.extend(marker(f['name'],2 if f['closed'] else 1) for f in reversed(old))
    if version==2 or standard_order:entries.reverse()
    info=struct.pack('>h',len(entries))+b''.join(h for h,_ in entries)
    n=len(info)+sum(8+sum(map(len,p.values())) if p is not None else 8 for _,p in entries)
    pad=(-n)%(2 if version==1 else 4)
    out.write(HEADER.pack(b'8BPS',version,bytes(6),3,h,w,8,3)+bytes(4)+section(psd_icc.resource_bytes(profile)))
    out.write((struct.pack('>II',n+pad+8,n+pad) if version==1 else struct.pack('>QQ',n+pad+12,n+pad))+info)
    for _,p in entries:
        for k in (0,1,2,-1):out.write(bytes(2)+(bytes(p[k]) if p is not None else b''))
    out.write(bytes(pad+4+2))
    for rgb in composite_rows(visible,w,h):out.write(rgb)
    if version==2 or standard_order:require(out.tell()<=MAX_BYTES)


def dispatch_export(handler,validate,read_asset,*,version=1):
    req=json.loads(handler.data(2*1024**2));require(type(req) is dict and req.keys() in ({'project','frame'},{'project','frame','standardLayerOrder'},{'project','frame','standardLayerOrder','includeHidden'}))
    standard_order='standardLayerOrder' in req
    require(not standard_order or version==1 and req['standardLayerOrder'] is True)
    include_hidden='includeHidden' in req
    require(not include_hidden or (version==1 and standard_order and req['includeHidden'] is True))
    w,h,stack=plan(validate(req['project']),req['frame'],include_hidden=include_hidden)
    if version==2:require(max(w,h)<=8192 and w*h*(4*len(stack)+3)<=MAX_DECODED_BYTES)
    require(GATE.acquire(blocking=False))
    try:
        rows=[]
        for name,aid,op,bounds,path,visible in stack:
            rgba=cut(decode(*read_asset(aid),w,h),w,h,bounds)
            rows.append({'name':name,'bounds':bounds,'opacity':op,'folderPath':path,'visible':visible,
                         'channels':{k:rgba[i::4] for i,k in enumerate((0,1,2,-1))}})
        with tempfile.TemporaryFile(prefix='cut-psd-nested-') as out:
            write(out,w,h,rows,version=version,standard_order=standard_order,include_hidden=include_hidden)
            size=out.tell();out.seek(0)
            handler.send_response(200);handler.safety()
            handler.send_header('Content-Type',PSD_MIME)
            name='cut-studio-nested-folders-includes-hidden.psd' if include_hidden else 'cut-studio-nested-folders-top-down.psd' if standard_order else 'cut-studio-nested-folders.'+('psd' if version==1 else 'psb')
            handler.send_header('Content-Disposition',f'attachment; filename="{name}"')
            handler.send_header('Content-Length',str(size));handler.end_headers()
            shutil.copyfileobj(out,handler.wfile,length=1024**2)
    finally:GATE.release()
