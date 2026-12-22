"""Bounded, read-only ColorSync proof for known local PNG profiles."""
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


def inspect(data, *, trusted_srgb=False):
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
        if tag==b'cICP':raise ProofError('signal')
        if tag==b'sRGB':
            if not trusted_srgb or tag in seen or b'iCCP' in seen or b'IDAT' in seen or size!=1 or payload[0]>3:
                raise ProofError('signal')
        if tag==b'IHDR':
            if seen or size!=13:raise ProofError('malformed')
            width,height,depth,mode,compress,filter_,interlace=struct.unpack('>IIBBBBB',payload)
            if not (1<=width<=MAX_EDGE and 1<=height<=MAX_EDGE):raise ProofError('size')
            if (depth,mode,compress,filter_,interlace)!=(8,2,0,0,0):raise ProofError('mode')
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


def render(asset,path):
    if not LOCK.acquire(blocking=False):raise ProofError('busy')
    try:
        name,w,h,chunks=source(asset,path)
        if name=='sRGB':
            return b''.join(chunks)  # already in the destination; preserve samples exactly
        with tempfile.TemporaryDirectory(prefix='cut-colorsync-proof-') as d:
            original=Path(d)/'source.png'; proof=Path(d)/'proof.png'
            with original.open('xb') as stream:stream.writelines(chunks)
            job=subprocess.run([str(SIPS),'-M',str(PROFILES['sRGB']),'relative',str(original),'--out',str(proof)],
                capture_output=True,timeout=12)
            if job.returncode or not proof.is_file():raise ProofError('engine')
            with proof.open('rb') as stream:data=stream.read(MAX_BYTES+1)
            dest,dw,dh,proof_chunks=inspect(data,trusted_srgb=True)
            if dest!=profile_bytes(PROFILES['sRGB']) or (w,h)!=(dw,dh):raise ProofError('engine')
            return b''.join(proof_chunks)
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise ProofError('engine') from exc
    finally:
        LOCK.release()
