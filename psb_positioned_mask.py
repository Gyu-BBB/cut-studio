"""Explicit PSB v2 single visible RGB8 position-bounded bitmap mask profile.

Same native positioned-mask graph as PSD v1, separate PSB wire/consent.
No flattened fallback or arbitrary mask flags; no external host claim.
"""
import contextlib,hashlib,json,os,re,stat,struct,threading,time
from pathlib import Path
import psd_icc
import psd_positioned_mask as positioned
import psd_bottom_first_stack_import as safe
from psd_layers import Reader
from psd_io import HEADER,PSD_MIME
from psd_ordinary_exact import rasters,label_ok
from psd_nested_folders import extra_name
from psd_export_layers import label_bytes
from psd_normal_matte import decode_bytes,MAX_PNG
from timeline_used_package import subset
from premiere_declared_clock_draft import captured,stamp

LIMIT=positioned.LIMIT
MAX_PIXELS=positioned.MAX_PIXELS
ERROR='Requires one exact RGB8 PSB positioned bitmap mask with supported compression, separate source alpha and original mask bounds.'
DIGEST='X-PSB-Positioned-Mask-Digest'
GATE=threading.BoundedSemaphore(1)

def require(ok):
    if not ok:raise ValueError(ERROR)
def section(body):return struct.pack('>I',len(body))+body
def unique(rows):
    out=dict(rows);require(len(out)==len(rows));return out
def parsed(raw):return json.loads(raw,object_pairs_hook=unique,parse_constant=lambda _:require(False))
def dimensions(w,h):
    require(type(w)is int and type(h)is int and 1<=w*h<=MAX_PIXELS and 0<min(w,h)<=max(w,h)<=8192)

def read(body,capacity,geometry):
    require(type(body)is bytes and 0<len(body)<=LIMIT and type(capacity)is int and 2<=capacity<=16)
    w,h=map(int,geometry);require(geometry==(str(w),str(h)));dimensions(w,h)
    root=Reader(body);profile=psd_icc.srgb();require(profile)
    require(HEADER.unpack(root.take(HEADER.size))==(b'8BPS',2,bytes(6),3,h,w,8,3))
    require(not root.section().remaining() and bytes(root.section().d)==psd_icc.resource_bytes(profile))
    lm=Reader(root.take(root.n('Q')));size=lm.n('Q');require(size%4==0)
    info=Reader(lm.take(size));require(lm.n('I')==0 and not lm.remaining() and info.n('h')==1)
    require(info.unpack('iiiiH')==(0,0,h,w,5))
    layout=[info.unpack('hQ') for _ in range(5)];require({k for k,_ in layout}=={0,1,2,-1,-2})
    sig,blend,op,clip,flags,pad=info.unpack('4s4sBBBB')
    require((sig,blend,clip,pad)==(b'8BIM',b'norm',0,0) and flags in (0,8) and 1<=op<=255)
    extra=info.section();mask=extra.section();require(mask.remaining()==20)
    t,l,b,r,default,mask_flags,mask_pad=mask.unpack('iiiiBBH');require(not mask_flags and not mask_pad)
    rect,d=positioned.geometry(w,h,(l,t,r-l,b-t),default)
    tail=bytes(extra.take(extra.remaining()))
    name,divider=extra_name(Reader(bytes(4)+tail));label=Reader(tail);require(label.n('I')==0)
    fallback=bytes(label.take(label.n('B')));require(divider is None and label_ok(name) and fallback==name.encode('mac_roman','replace'))
    for key,n in layout:
        cw,ch=rect[2:] if key==-2 else (w,h)
        require(2<n<=min(LIMIT,2+4*ch+ch*(2*cw+16)))
    require(sum(n for _,n in layout)<=info.remaining())
    planes={}
    for key,n in layout:
        cw,ch=rect[2:] if key==-2 else (w,h)
        planes[key]=b''.join(rasters(Reader(info.take(n)),cw,ch,version=2))
    require(info.remaining()<=3 and not any(info.take(info.remaining())))
    mask=planes.pop(-2);coverage=positioned.expand(w,h,rect,d,mask)
    actual=b''.join(rasters(root,w,h,3,version=2))
    require(not root.remaining() and actual==b''.join(positioned.merged_planes(planes,coverage,op)))
    return w,h,{'name':name,'opacity':op,'planes':planes,'bounds':rect,'default':d,'mask':mask}

def write(w,h,name,base,rect,default,mask,op):
    dimensions(w,h);require(label_ok(name) and type(base)is bytes and len(base)==4*w*h and type(mask)is bytes)
    rect,d=positioned.geometry(w,h,rect,default);l,t,sw,sh=rect;p=w*h
    coverage=positioned.expand(w,h,rect,d,mask)
    planes={k:base[i::4] for i,k in enumerate((0,1,2,-1))}
    merged=list(positioned.merged_planes(planes,coverage,op))
    profile=psd_icc.srgb();require(profile)
    extra=section(struct.pack('>iiiiBBH',t,l,t+sh,l+sw,d,0,0))+bytes(4)+label_bytes(name)
    record=(struct.pack('>hiiiiH',1,0,0,h,w,5)+b''.join(struct.pack('>hQ',k,(sw*sh if k==-2 else p)+2) for k in (0,1,2,-1,-2))
            +b'8BIMnorm'+bytes((op,0,0,0))+section(extra))
    size=len(record)+4*(p+2)+len(mask)+2;pad=(-size)%4
    result=(HEADER.pack(b'8BPS',2,bytes(6),3,h,w,8,3)+bytes(4)+section(psd_icc.resource_bytes(profile))+
            struct.pack('>QQ',size+pad+12,size+pad)+record+
            b''.join(bytes(2)+planes[k] for k in (0,1,2,-1))+bytes(2)+mask+bytes(pad+4+2)+b''.join(merged))
    require(len(result)<=LIMIT);return result

def prepared(w,h,row):
    rgba=bytes(v for pixel in zip(*(row['planes'][k] for k in (0,1,2,-1)),strict=True) for v in pixel)
    coverage=positioned.expand(w,h,row['bounds'],row['default'],row['mask'])
    matte=bytes(v for a in coverage for v in (0,0,0,a))
    rows,files=safe.prepared(w,h,[(row['name'],rgba,row['opacity']),('Mask',matte,255)])
    return {'name':row['name'],'visible':True,'opacity':row['opacity']/255,'asset':rows[0]['asset'],'matteAsset':rows[1]['asset'],
            'psdMatteOrigin':{'bounds':list(row['bounds']),'positionedMaskDefault':row['default']}},files

def dispatch_import(handler,media):
    if not GATE.acquire(blocking=False):return handler.payload(429,{'error':ERROR})
    progress=[False]
    try:
        try:
            require(not handler.headers.get('Range') and handler.headers.get('X-PSD-Positioned-Mask-Digest') is None
                    and handler.headers.get('X-PSD-Include-Hidden') is None and handler.headers.get('X-PSD-Standard-Layer-Order') is None)
            consent=handler.headers.get('X-PSD-Confirm-Loss');supplied=handler.headers.get(DIGEST)
            require((consent,supplied)==(None,None) or consent=='1' and type(supplied)is str and re.fullmatch('[0-9a-f]{64}',supplied) is not None)
            cap=handler.headers.get('X-PSD-Max-Layers');require(type(cap)is str and re.fullmatch('(?:[2-9]|1[0-6])',cap))
            body=handler.data(LIMIT);digest=hashlib.sha256(body).hexdigest()
            w,h,row=read(body,int(cap),tuple(handler.headers.get('X-PSD-Project-'+k) for k in ('Width','Height')))
            report={'format':'PSB','width':w,'height':h,'mode':'RGB','depth':8,'layerCount':1,'iccProfile':{'state':'srgb'},
                    'issues':[{'code':'psb_positioned_mask_ready','level':'notice'}]}
            if consent is None:return handler.payload(409,{'digest':digest,'report':report})
            require(supplied==digest)
            result,files=prepared(w,h,row);safe.publish(media,files,progress)
            return handler.payload(201,{'layers':[result],'mode':'psb-positioned-mask'})
        except (ValueError,OSError,TypeError,KeyError,RecursionError,ArithmeticError,struct.error):
            if progress[0]:return handler.payload(500,{'error':'Mask asset publication uncertain; inspect media before retrying.','publicationUncertain':True})
            return handler.payload(422,{'error':ERROR,'report':{'issues':[{'code':'psb_positioned_mask_block','level':'block'}]},'publicationUncertain':False})
    finally:GATE.release()

def captured_export(raw,frame,validate,media):
    require(type(raw)is dict and type(raw.get('assets'))is list and len(raw['assets'])==2
            and type(raw.get('version'))is int and raw['version']==1 and type(raw.get('tracks'))is list and 2<=len(raw['tracks'])<=16
            and type(raw.get('clips'))is list and len(raw['clips'])==2 and all(type(a)is dict for a in raw['assets']+raw['clips']))
    # Refuse resource-bearing or unsupported special clip state before the
    # ordinary validator (whose ordinary LUT route can look up local files).
    require(not any(raw.get(k) for k in ('stillWorkingColor','trackAdjustment','trackColorAdjustment'))
            and all(c.get('kind')=='image' and not c.get('lutId') and not c.get('lutName')
                    and not any(c.get(k) for k in positioned.UNSUPPORTED if k not in ('trackMatte','blendMode'))
                    and c.get('blendMode','normal') in (None,'normal') for c in raw['clips']))
    ids=[a.get('id') for a in raw['assets']]
    require(all(type(a)is str and re.fullmatch('[0-9a-f]{32}',a) for a in ids) and len(set(ids))==2 and {c.get('assetId') for c in raw['clips']}==set(ids))
    root=Path(media);owner=root.lstat();require(root.is_absolute() and root.resolve()==root and stat.S_ISDIR(owner.st_mode) and owner.st_uid==os.geteuid() and not owner.st_mode&0o022)
    deadline=time.monotonic()+15
    with contextlib.ExitStack() as held:
        directory=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC);held.callback(os.close,directory)
        def current():require(time.monotonic()<deadline and stamp(owner)==stamp(os.fstat(directory))==stamp(root.lstat()))
        current();records={};checks=[];pixels={}
        for aid in ids:
            fd,digest,size,body,check=held.enter_context(captured(directory,aid+'.json',65536,deadline,contents=True));checks.append((fd,digest,size,check))
            meta=parsed(body);require(type(meta)is dict and set(meta)=={'id','name','type','duration','width','height','hasAudio','url','filename'}
                                     and meta['id']==aid and meta['filename']==aid+'.png' and meta['url']=='/media/'+aid
                                     and meta['type']=='image' and meta['hasAudio'] is False and meta['duration']==5)
            dimensions(meta['width'],meta['height']);path=root/(aid+'.png')
            fd,digest,size,png,check=held.enter_context(captured(directory,path.name,MAX_PNG,deadline,contents=True));checks.append((fd,digest,size,check))
            pixels[aid]=decode_bytes(png,meta['width'],meta['height'])
            records[aid]=({k:v for k,v in meta.items() if k!='filename'},path)
        normalized=validate(raw,isolated_assets=records)
        # Every supplied field must survive native validation, not disappear.
        for k in raw:
            if k in ('assets','tracks','clips'):
                require(len(raw[k])==len(normalized[k]))
                for a,b in zip(raw[k],normalized[k],strict=True):subset(a,b)
            else:subset({k:raw[k]},normalized)
        used_tracks={c['trackId'] for c in normalized['clips']}
        require(len(used_tracks)==2 and all(t['id'] in used_tracks or not t.get('psdRaster') and not t.get('role') for t in normalized['tracks']))
        w,h,name,base,matte,rect,default,op=positioned.plan(normalized,frame)
        require({base,matte}==set(ids) and all((a['width'],a['height'])==(w,h) for a,_ in records.values()))
        mask=positioned.crop(w,h,rect,default,pixels[matte]);result=write(w,h,name,pixels[base],rect,default,mask,op)
        # Bound the result to the same held file identities/contents immediately
        # before releasing descriptors; no path reopen for source bytes.
        current()
        for fd,digest,size,check in checks:
            check();os.lseek(fd,0,os.SEEK_SET);remaining=size;second=hashlib.sha256()
            while remaining:
                require(time.monotonic()<deadline)
                chunk=os.read(fd,min(remaining,1024*1024));require(chunk);second.update(chunk);remaining-=len(chunk)
            require(not os.read(fd,1) and second.hexdigest()==digest);check()
        current()
        return result

def dispatch_export(handler,validate,media):
    require(GATE.acquire(blocking=False))
    try:
        req=parsed(handler.data(2*1024**2));require(type(req)is dict and set(req)=={'project','frame'})
        result=captured_export(req['project'],req['frame'],validate,media)
        handler.send_response(200);handler.safety();handler.send_header('Content-Type',PSD_MIME)
        handler.send_header('Content-Disposition','attachment; filename="cut-studio-positioned-mask.psb"')
        handler.send_header('Content-Length',str(len(result)));handler.end_headers();handler.wfile.write(result)
    except (ValueError,OSError,TypeError,KeyError,RecursionError,ArithmeticError,struct.error):raise ValueError(ERROR) from None
    finally:GATE.release()
