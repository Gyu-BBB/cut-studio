"""Bounded, private, exact single-frame ordinary PNG admission for vignette."""
import os,stat,struct,zlib
from pathlib import Path
import psd_icc

MAX_BYTES=8*1024*1024
MAX_PIXELS=4_194_304
MAX_STAGE=32*1024*1024
ERROR='비네팅은 검증된 단일 SDR RGB8/RGBA8 PNG 원본만 지원해요.'

def need(ok):
    if not ok:raise ValueError(ERROR)

def stamp(st):
    return (st.st_dev,st.st_ino,st.st_mode,st.st_uid,st.st_nlink,st.st_size,st.st_mtime_ns,st.st_ctime_ns)

def png(raw,width,height):
    need(type(raw)is bytes and 8<len(raw)<=MAX_BYTES and raw[:8]==b'\x89PNG\r\n\x1a\n')
    need(type(width)is int and type(height)is int and 0<width*height<=MAX_PIXELS and min(width,height)>0)
    i=8;seen=set();blocks=[];channels=None;ended=False
    for _ in range(4096):
        need(i+12<=len(raw));n,k=struct.unpack_from('>I4s',raw,i);need(n<=len(raw)-i-12)
        body=raw[i+8:i+8+n];need(zlib.crc32(k+body)==struct.unpack_from('>I',raw,i+8+n)[0]);i+=12+n
        if not seen:
            need(k==b'IHDR' and n==13)
            w,h,depth,ctype,compression,filtering,interlace=struct.unpack('>IIBBBBB',body)
            need((w,h,depth,compression,filtering,interlace)==(width,height,8,0,0,0) and ctype in (2,6))
            channels=3 if ctype==2 else 4
        elif k==b'IDAT':
            need(n>0);blocks.append(body)
        elif k==b'IEND':
            need(not n and blocks and i==len(raw));ended=True;break
        else:
            # Profile or common physical-resolution metadata only, never
            # animation, hidden frame chunks, arbitrary ICC or text payloads.
            need(not blocks and k not in seen)
            if k==b'sRGB':need(b'iCCP' not in seen and n==1 and body[0]<=3)
            elif k==b'iCCP':
                profile=psd_icc.srgb();need(b'sRGB' not in seen and profile and body==psd_icc.png_profile_payload(profile))
            elif k==b'pHYs':need(n==9 and body[-1] in (0,1))
            else:need(False)
        seen.add(k)
    need(ended and channels in (3,4))
    step=width*channels+1;size=step*height
    decoder=zlib.decompressobj()
    try:decoded=decoder.decompress(b''.join(blocks),size+1)
    except zlib.error:raise ValueError(ERROR) from None
    need(len(decoded)==size and decoder.eof and not decoder.unconsumed_tail and not decoder.unused_data)
    need(all(decoded[y*step]<=4 for y in range(height)))

def capture(path,asset,root,index,remaining):
    """Read the actual owner regular PNG once; encode from an exact private
    captured leaf rather than re-resolving mutable registered source path."""
    need(type(index)is int and 0<=index<180 and path.suffix.lower()=='.png'
         and type(remaining)is int and remaining>0)
    need(path.is_absolute() and path.resolve(strict=True)==path)
    before=path.lstat()
    need(stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid() and before.st_nlink==1
         and not before.st_mode&0o022 and 0<before.st_size<=min(MAX_BYTES,remaining))
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    try:
        need(stamp(os.fstat(fd))==stamp(before))
        with os.fdopen(fd,'rb',closefd=False) as f:raw=f.read(before.st_size+1)
        need(len(raw)==before.st_size and stamp(before)==stamp(os.fstat(fd))==stamp(path.lstat()))
        png(raw,asset['width'],asset['height'])
        # Exclusive private temp owned by this existing render; no original
        # write/deletion, no source path reopened by FFmpeg.
        need(stamp(before)==stamp(os.fstat(fd))==stamp(path.lstat()))
        target=root/f'vignette-source-{index}.png'
        out=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600)
        with os.fdopen(out,'wb') as f:f.write(raw)
        need(target.read_bytes()==raw)
        return target,len(raw)
    finally:os.close(fd)
