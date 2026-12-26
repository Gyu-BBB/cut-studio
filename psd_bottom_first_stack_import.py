"""Explicit canonical bottom-first raster stack -> registered PNG sources.

Separate ingress: does not reinterpret legacy/top-first PSD or change a timeline.
"""
import hashlib,os,re,stat,tempfile
from pathlib import Path

import psd_bottom_first_stack as stack
import psd_bottom_first_stack_opacity as opacity
import psd_bottom_first_pair as pair
import psd_smart_exact as smart

PROFILE='bottom-first-raster-stack-import-v1'
HEADER='X-PSD-Stack-Import-Profile'
DIGEST='X-PSD-Stack-Import-Digest'
ERROR='Unsupported exact bottom-first raster stack.'
require=smart.require

def inspect(body,capacity):
    require(type(capacity)is int and 2<=capacity<=8)
    w,h,layers=opacity.read(body)
    require(len(layers)<=capacity and opacity.write(w,h,layers)==body)
    ops=[o for _,_,o in layers]
    report={'profile':PROFILE,'width':w,'height':h,'layerCount':len(layers),'wireOrder':'bottom-to-top',
            'sourceProfile':stack.PROFILE if all(o==255 for o in ops) else opacity.PROFILE,
            'names':[n for n,_,_ in layers],'opacityBytes':ops,'normalBlend':True,'binaryAlphaOnly':True}
    return report,layers

def identity(s):
    return (s.st_dev,s.st_ino,s.st_uid,s.st_mode)

def stable(s):
    return identity(s)+(s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns)

def file_digest(directory,name,expected):
    fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=directory)
    try:
        before=os.fstat(fd);require(stable(before)==stable(expected) and stat.S_ISREG(before.st_mode) and 0<before.st_size<=smart.PNG_CAP)
        raw=bytearray()
        while len(raw)<=before.st_size:
            chunk=os.read(fd,min(65536,before.st_size+1-len(raw)))
            if not chunk:break
            raw.extend(chunk)
        require(len(raw)==before.st_size and stable(before)==stable(os.fstat(fd))==stable(os.stat(name,dir_fd=directory,follow_symlinks=False)))
        return hashlib.sha256(raw).hexdigest()
    finally:os.close(fd)

def publish(batch,media,names,progress):
    # Hard-link exact staged regular files to exclusive fresh UUID names.
    # No unlink or replacement in the live directory: on any post-link
    # failure the caller reports publication uncertainty, never blind rollback.
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
    owner=media.lstat();require(stat.S_ISDIR(owner.st_mode) and owner.st_uid==os.geteuid() and not owner.st_mode&0o022 and media.resolve()==media)
    src=os.open(batch,flags)
    try:
        dst=os.open(media,flags)
        try:
            require(identity(owner)==identity(os.fstat(dst)) and identity(batch.lstat())==identity(os.fstat(src)))
            source={}
            for name in names:
                require(re.fullmatch('[0-9a-f]{32}\\.(?:png|json)',name) is not None)
                s=os.stat(name,dir_fd=src,follow_symlinks=False)
                require(stat.S_ISREG(s.st_mode) and s.st_uid==os.geteuid() and s.st_nlink==1 and not s.st_mode&0o022 and 0<s.st_size<=smart.PNG_CAP)
                source[name]=(s,file_digest(src,name,s))
                try:os.stat(name,dir_fd=dst,follow_symlinks=False)
                except FileNotFoundError:pass
                else:raise ValueError(ERROR)
            # Publish all PNGs before metadata. Check every source before
            # link and exact source/target identity afterward. A metadata
            # entry can only refer to its already-published PNG.
            for name in sorted(names,key=lambda n:(n.endswith('.json'),n)):
                require(identity(owner)==identity(os.fstat(dst))==identity(media.lstat()))
                require(stable(source[name][0])==stable(os.stat(name,dir_fd=src,follow_symlinks=False)))
                os.link(name,name,src_dir_fd=src,dst_dir_fd=dst,follow_symlinks=False)
                progress[0]=True
                a=os.stat(name,dir_fd=src,follow_symlinks=False);b=os.stat(name,dir_fd=dst,follow_symlinks=False)
                require(identity(a)==identity(b)==identity(source[name][0]) and a.st_nlink==b.st_nlink==2 and a.st_size==b.st_size==source[name][0].st_size and a.st_mtime_ns==b.st_mtime_ns==source[name][0].st_mtime_ns and file_digest(dst,name,b)==source[name][1])
            for name in names:
                a=os.stat(name,dir_fd=src,follow_symlinks=False);b=os.stat(name,dir_fd=dst,follow_symlinks=False)
                require(stable(a)==stable(b) and identity(a)==identity(source[name][0]) and a.st_nlink==2 and a.st_size==source[name][0].st_size and a.st_mtime_ns==source[name][0].st_mtime_ns and file_digest(dst,name,b)==source[name][1])
            require(identity(owner)==identity(os.fstat(dst))==identity(media.lstat()))
            return source
        finally:os.close(dst)
    finally:os.close(src)

def dispatch_import(handler,store_media,media):
    if not smart.GATE.acquire(blocking=False):return handler.payload(429,{'error':ERROR})
    progress=[False]
    try:
        try:
            require(handler.headers.get(HEADER)==PROFILE and not handler.headers.get('Range'))
            cap=handler.headers.get('X-PSD-Max-Layers');require(type(cap)is str and re.fullmatch('[2-8]',cap) is not None)
            consent=handler.headers.get('X-PSD-Confirm-Loss');supplied=handler.headers.get(DIGEST)
            require((consent,supplied)==(None,None) or consent=='1' and type(supplied)is str and re.fullmatch('[0-9a-f]{64}',supplied) is not None)
            body=handler.data(smart.LIMIT);report,layers=inspect(body,int(cap))
            digest=hashlib.sha256(body).hexdigest()
            if not consent:return handler.payload(409,{'digest':digest,'report':report})
            require(supplied==digest)
            owner=media.lstat();require(stat.S_ISDIR(owner.st_mode) and owner.st_uid==os.geteuid() and not owner.st_mode&0o022 and media.resolve()==media)
            w,h=report['width'],report['height'];rows=[]
            with tempfile.TemporaryDirectory(prefix='cut-psd-stack-import-',dir=media.parent) as tmp:
                root=Path(tmp);batch=root/'batch';batch.mkdir(mode=0o700);encoded=0
                for index,(name,raw,op) in enumerate(layers):
                    path=root/f'layer-{index}.png';pair.verified_source(path,w,h,raw)
                    encoded+=path.stat().st_size;require(encoded<=stack.MAX_ENCODED_BYTES)
                    # Safe independent display label; exact document Unicode
                    # name lives in ordered layer row, not filesystem metadata.
                    with tempfile.TemporaryDirectory(prefix='asset-',dir=root) as sub:
                        asset=smart.register(path,w,h,f'PSD layer {index+1:02d}',store_media,batch,Path(sub))
                    rows.append({'originalLayerIndex':index,'name':name,'opacityByte':op,'asset':asset,
                                 'visible':True,'sourceSha256':hashlib.sha256(path.read_bytes()).hexdigest()})
                names={r['asset']['id']+ext for r in rows for ext in ('.png','.json')}
                require(len(names)==2*len(rows) and {p.name for p in batch.iterdir()}==names and identity(owner)==identity(media.lstat()))
                # Verify the staged source bytes against the generated exact
                # independent PNGs before any live publication.
                for r in rows:
                    require(hashlib.sha256((batch/(r['asset']['id']+'.png')).read_bytes()).hexdigest()==r['sourceSha256'])
                expected=publish(batch,media,names,progress)
            dst=os.open(media,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
            try:
                require(identity(owner)==identity(os.fstat(dst))==identity(media.lstat()))
                for name,(previous,sha) in expected.items():
                    present=os.stat(name,dir_fd=dst,follow_symlinks=False)
                    require(identity(previous)==identity(present) and present.st_nlink==1 and present.st_size==previous.st_size and file_digest(dst,name,present)==sha)
            finally:os.close(dst)
            return handler.payload(201,{'mode':PROFILE,'report':report,'digest':digest,'layers':rows})
        except (ValueError,OSError,TypeError,KeyError,RecursionError,ArithmeticError):
            if progress[0]:
                return handler.payload(500,{'error':'Stack asset publication uncertain; inspect media before retrying.','publicationUncertain':True})
            return handler.payload(422,{'error':ERROR,'publicationUncertain':False})
    finally:smart.GATE.release()
