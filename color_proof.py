"""Bounded, read-only ColorSync proof for known local RGB PNG and CMYK TIFF profiles."""
import struct
import subprocess
import tempfile
import threading
import zlib
from pathlib import Path

import psd_icc

MAC=Path('/System/Library/ColorSync/Profiles')
PROFILES={'sRGB':MAC/'sRGB Profile.icc','Display P3':MAC/'Display P3.icc'}
SIPS=Path('/usr/bin/sips')
CMYK_PROFILE=MAC/'Generic CMYK Profile.icc'
PNG=b'\x89PNG\r\n\x1a\n'
MAX_BYTES=8*1024**2
MAX_EDGE=2048
LOCK=threading.BoundedSemaphore(1)


class ProofError(ValueError):
    pass


def profile_bytes(path):
    try:
        with path.open('rb') as stream:data=stream.read(psd_icc.MAX_PROFILE+1)
    except OSError:return None
    if psd_icc.header(data):
        return data
    return None


def inspect(data, *, trusted_srgb=False, straight_alpha=False, bit_depth=8):
    if not data.startswith(PNG) or len(data)>MAX_BYTES:raise ProofError('size')
    pos=len(PNG)
    seen=set(); kept=[PNG]; profile=None
    width=height=0
    for _ in range(4096):
        last=pos
        if pos+12>len(data):raise ProofError('malformed')
        size,tag=struct.unpack_from('>I4s',data,pos)
        pos+=8
        if size>len(data)-pos-4:raise ProofError('malformed')
        payload=memoryview(data)[pos:pos+size]
        pos+=size
        if zlib.crc32(payload,zlib.crc32(tag))!=struct.unpack_from('>I',data,pos)[0]:raise ProofError('malformed')
        pos+=4
        if last==len(PNG) and tag!=b'IHDR':raise ProofError('malformed')
        if tag in (b'acTL',b'fcTL',b'fdAT',b'tRNS'):raise ProofError('mode')
        if tag==b'cICP' or (bit_depth==16 and tag in (b'eXIf',b'gAMA',b'cHRM',b'bKGD')):raise ProofError('signal')
        if tag==b'sRGB':
            if not trusted_srgb or tag in seen or b'iCCP' in seen or b'IDAT' in seen or size!=1 or payload[0]>3:
                raise ProofError('signal')
        if tag==b'IHDR':
            if seen or size!=13:raise ProofError('malformed')
            width,height,depth,mode,compress,filter_,interlace=struct.unpack('>IIBBBBB',payload)
            if not (1<=width<=MAX_EDGE and 1<=height<=MAX_EDGE):raise ProofError('size')
            if (depth,mode,compress,filter_,interlace)!=(bit_depth,6 if straight_alpha else 2,0,0,0):raise ProofError('mode')
        elif tag==b'iCCP':
            if tag in seen or b'IDAT' in seen or b'sRGB' in seen:raise ProofError('signal')
            encoded=bytes(payload)
            end=encoded.find(b'\0')
            if not 1<=end<=79 or encoded[end+1:end+2]!=b'\0':raise ProofError('malformed')
            try:
                dec=zlib.decompressobj()
                profile=dec.decompress(encoded[end+2:],psd_icc.MAX_PROFILE+1)
            except zlib.error as exc:raise ProofError('malformed') from exc
            if not dec.eof or dec.unused_data or dec.unconsumed_tail or not psd_icc.header(profile):raise ProofError('malformed')
        elif tag==b'IEND':
            if size or pos!=len(data) or b'IDAT' not in seen:raise ProofError('malformed')
            kept.append(data[last:pos])
            if trusted_srgb and b'sRGB' in seen:
                # ImageIO may serialize its sRGB destination as a standard
                # sRGB marker rather than duplicate the ICC. Attach the exact
                # profile supplied to this process, without changing pixels.
                profile=profile_bytes(PROFILES['sRGB'])
                if profile is None:raise ProofError('engine')
                encoded=psd_icc.png_profile_payload(profile)
                tagged=b'iCCP'+encoded
                kept.insert(2,struct.pack('>I',len(encoded))+tagged+struct.pack('>I',zlib.crc32(tagged)))
            return profile,width,height,kept
        elif tag!=b'IDAT' and tag[:1].isupper() and tag!=b'PLTE':
            raise ProofError('malformed')
        if tag in (b'IHDR',b'iCCP',b'IDAT'):
            kept.append(data[last:pos])
        seen.add(tag)
    raise ProofError('malformed')


def source(asset,path):
    if asset.get('type')!='image' or path.suffix.lower()!='.png':raise ProofError('format')
    with path.open('rb') as stream:data=stream.read(MAX_BYTES+1)
    profile,w,h,chunks=inspect(data)
    if profile is None:raise ProofError('untagged')
    name=next((n for n,p in PROFILES.items() if profile==profile_bytes(p)),None)
    if name is None:raise ProofError('unverified')
    if not SIPS.is_file() or not profile_bytes(PROFILES['sRGB']):raise ProofError('engine')
    return name,w,h,chunks


def cmyk_source(data,*,allow16=False):
    # A single bounded classic TIFF image, with no arbitrary metadata, multiple
    # IFDs, tile readers, or ambiguous channel/color semantics.
    if len(data)>MAX_BYTES:raise ProofError('size')
    if data[:4] not in (b'II*\0',b'MM\0*'):raise ProofError('tiff')
    endian='<' if data[:2]==b'II' else '>'
    def read(fmt,off):
        try:return struct.unpack_from(endian+fmt,data,off)
        except struct.error as exc:raise ProofError('malformed') from exc
    (directory,)=read('I',4)
    if directory<8:raise ProofError('malformed')
    (count,)=read('H',directory)
    end=directory+2+count*12+4
    if not 11<=count<=16 or end>len(data):raise ProofError('tiff')
    if read('I',end-4)!=(0,):raise ProofError('tiff')
    tags={}
    occupied=[(0,8),(directory,end)]
    def region(offset,length):
        tail=offset+length
        if offset<8 or tail>len(data) or any(offset<b and a<tail for a,b in occupied):
            raise ProofError('malformed')
        occupied.append((offset,tail))
        return memoryview(data)[offset:tail]
    numeric={256,257,259,262,273,274,277,278,279,284,296,332}
    for i in range(count):
        at=directory+2+i*12
        key,kind,n=read('HHI',at)
        if key in tags:raise ProofError('malformed')
        if key in numeric and n==1 and kind in (3,4):
            tags[key]=read('H' if kind==3 else 'I',at+8)[0]
        elif key==258 and kind==3 and n==4:
            offset=read('I',at+8)[0]
            tags[key]=struct.unpack(endian+'4H',region(offset,8))
        elif key in (282,283) and kind==5 and n==1:
            offset=read('I',at+8)[0]
            tags[key]=struct.unpack(endian+'2I',region(offset,8))
        elif key==34675 and kind==7 and 132<=n<=psd_icc.MAX_PROFILE:
            offset=read('I',at+8)[0]
            tags[key]=bytes(region(offset,n))
        else:raise ProofError('tiff')
    w,h=tags.get(256,0),tags.get(257,0)
    if not 1<=w<=MAX_EDGE or not 1<=h<=MAX_EDGE:raise ProofError('size')
    bits=16 if allow16 and tags.get(258)==(16,)*4 else 8
    stride=w*h*4*(bits//8)
    required={258:(bits,)*4,259:1,262:5,277:4,278:h,279:stride}
    if any(tags.get(k)!=v for k,v in required.items()) or any(tags.get(k,1)!=1 for k in (274,284,332)):
        raise ProofError('tiff')
    if 273 not in tags:raise ProofError('malformed')
    raw=region(tags[273],stride)
    embedded=tags.get(34675)
    if embedded is None:raise ProofError('untagged')
    local=profile_bytes(CMYK_PROFILE)
    if embedded!=local or psd_icc.header(embedded).get('space')!='CMYK':raise ProofError('unverified')
    return w,h,bytes(raw),local,bits,endian


def canonical_cmyk(w,h,pixels,icc):
    def pack(fmt,*a):return struct.pack('<'+fmt,*a)
    fields={256:(4,1,w),257:(4,1,h),258:(3,4,pack('4H',8,8,8,8)),259:(3,1,1),
        262:(3,1,5),273:(4,1,0),274:(3,1,1),277:(3,1,4),278:(4,1,h),
        279:(4,1,len(pixels)),284:(3,1,1),332:(3,1,1),34675:(7,len(icc),icc)}
    offset=8+2+12*len(fields)+4
    payload=[]
    for key,(kind,count,value) in fields.items():
        if isinstance(value,bytes):
            fields[key]=(kind,count,offset)
            payload.append(value);offset+=len(value)
    fields[273]=(4,1,offset)
    return [b'II*\0',pack('I',8),pack('H',len(fields)),
            *(pack('HHII',k,*v) for k,v in fields.items()),bytes(4),*payload,pixels]


def convert(w,h,chunks,suffix):
    with tempfile.TemporaryDirectory(prefix='cut-colorsync-proof-') as d:
        original=Path(d)/('source'+suffix); proof=Path(d)/'proof.png'
        with original.open('xb') as stream:stream.writelines(chunks)
        job=subprocess.run([str(SIPS),'-M',str(PROFILES['sRGB']),'relative','-s','format','png',
                            str(original),'--out',str(proof)],capture_output=True,timeout=12)
        if job.returncode or not proof.is_file():raise ProofError('engine')
        with proof.open('rb') as stream:data=stream.read(MAX_BYTES+1)
        dest,dw,dh,proof_chunks=inspect(data,trusted_srgb=True)
        if dest!=profile_bytes(PROFILES['sRGB']) or (w,h)!=(dw,dh):raise ProofError('engine')
        return b''.join(proof_chunks)


def render(asset,path):
    if not LOCK.acquire(blocking=False):raise ProofError('busy')
    try:
        name,w,h,chunks=source(asset,path)
        if name=='sRGB':
            return b''.join(chunks)  # already in the destination; preserve samples exactly
        return convert(w,h,chunks,'.png')
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise ProofError('engine') from exc
    finally:
        LOCK.release()


def render_cmyk(data,*,allow16=False):
    if not LOCK.acquire(blocking=False):raise ProofError('busy')
    try:
        w,h,pixels,icc,bits,endian=cmyk_source(data,allow16=allow16)
        if bits==16:
            import colorsync_rgb16
            import srgb16_source
            if w*h>colorsync_rgb16.MAX_PIXELS:raise ProofError('size')
            words=bytearray(pixels)
            if endian=='<':
                words[::2],words[1::2]=words[1::2],words[::2]
            dest=psd_icc.srgb()
            if not dest:raise ProofError('engine')
            try:rgb=colorsync_rgb16.convert_to_srgb(words,w,h,icc,4)
            except ValueError as exc:raise ProofError('engine') from exc
            return srgb16_source.encode(rgb,w,h,3,dest)
        if not SIPS.is_file() or not profile_bytes(PROFILES['sRGB']):raise ProofError('engine')
        return convert(w,h,canonical_cmyk(w,h,pixels,icc),'.tif')
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise ProofError('engine') from exc
    finally:
        LOCK.release()
