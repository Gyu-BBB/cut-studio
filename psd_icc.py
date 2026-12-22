"""Metadata-only ICC inspection and one trusted local sRGB profile.

Unrecognized profiles are not opened in a color engine or copied into assets.
"""
import struct
import zlib
from functools import lru_cache
from pathlib import Path
import shutil

MAX_PROFILE = 512 * 1024
MAX_TAGS = 256
LOCAL_SRGB = Path('/System/Library/ColorSync/Profiles/sRGB Profile.icc')
SPACES = {b'RGB ': 'RGB', b'CMYK': 'CMYK', b'GRAY': 'Gray', b'Lab ': 'Lab'}
CLASSES = {b'mntr': 'display', b'scnr': 'input', b'prtr': 'output', b'link': 'device link',
           b'spac': 'color space', b'abst': 'abstract', b'nmcl': 'named color'}


def header(data):
    if not (132 <= len(data) <= MAX_PROFILE and data[36:40] == b'acsp' and data[8] in (2,4)):
        return None
    size, = struct.unpack_from('>I',data)
    count, = struct.unpack_from('>I',data,128)
    minimum = 132+12*count
    if size!=len(data) or count<1 or count>MAX_TAGS or minimum>len(data):
        return None
    seen=set()
    for signature,offset,length in struct.iter_unpack('>4sII',data[132:minimum]):
        if signature in seen or offset%4 or offset<minimum or length<8 or offset+length>len(data):
            return None
        seen.add(signature)
    return {'version':str(data[8])+'.'+str(data[9]>>4),
            'space':SPACES.get(bytes(data[16:20]),'other'),
            'class':CLASSES.get(bytes(data[12:16]),'other')}


@lru_cache(maxsize=1)
def srgb():
    try:
        with LOCAL_SRGB.open('rb') as stream: profile=stream.read(MAX_PROFILE+1)
    except OSError:return None
    info=header(profile)
    if info and info['space']=='RGB' and info['class']=='display' and profile[48:56]==b'IEC sRGB':
        return profile
    return None


def policy(resources, untagged, rgb8):
    if untagged:
        return {'state':'untagged'}
    if len(resources)!=1:
        return {'state':'ambiguous'} if resources else None
    raw=resources[0]
    if raw is None:
        return {'state':'invalid'}
    info=header(raw)
    if not info:
        return {'state':'invalid'}
    local=srgb()
    return {**info,'state':'srgb' if rgb8 and local and raw==local else 'unverified'}


def resource_bytes(profile):
    if not profile:return b''
    return b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)


def strip_psd_resources(data, path, header_size):
    """Copy the PSD image to the decoder without metadata/resource payloads."""
    view=memoryview(data)
    if len(view)<header_size+8:raise ValueError('Incomplete PSD resources.')
    color_length,=struct.unpack_from('>I',view,header_size)
    resource_offset=header_size+4+color_length
    if resource_offset+4>len(view):raise ValueError('Incomplete PSD resources.')
    section_size,=struct.unpack_from('>I',view,resource_offset)
    next_section=resource_offset+4+section_size
    if next_section+6>len(view):raise ValueError('Incomplete PSD data after resources.')
    with path.open('xb') as stream:
        stream.write(view[:resource_offset])
        stream.write(bytes(4))
        stream.write(view[next_section:])


def png_profile_payload(profile):
    return b'sRGB IEC61966-2.1\0\0'+zlib.compress(profile,3)


def rewrite_png(original,temp,replacement):
    """Strip unverified color-tag chunks; retain generated pixel bytes unmodified."""
    from psd_layers import chunk
    drops={b'iCCP',b'sRGB',b'gAMA',b'cHRM',b'cICP'}
    with original.open('rb') as src,temp.open('xb') as dst:
        signature=src.read(8)
        if signature!=b'\x89PNG\r\n\x1a\n':raise ValueError('Incorrect PNG signature.')
        dst.write(signature)
        while True:
            marker=src.read(8)
            if len(marker)!=8:raise ValueError('Incomplete PNG output.')
            length,tag=struct.unpack('>I4s',marker)
            if length>128*1024**2:raise ValueError('PNG chunk exceeds the local limit.')
            if tag in drops:
                src.seek(length+4,1)
                continue
            dst.write(marker)
            # A generated PNG can contain multiple IDAT chunks; bounded per-read memory.
            remainder=length+4
            while remainder:
                block=src.read(min(remainder,1024**2))
                if not block:raise ValueError('Incomplete PNG output chunk.')
                dst.write(block)
                remainder-=len(block)
            if tag==b'IHDR' and replacement:chunk(dst,b'iCCP',png_profile_payload(replacement))
            if tag==b'IEND':
                if src.read(1):raise ValueError('Unexpected PNG trailing data.')
                break
    shutil.move(temp,original)
