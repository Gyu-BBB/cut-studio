"""One known RGB16/RGBA16 PNG source to a real tagged sRGB16 proof."""

import struct
import subprocess
import threading
import zlib

import color_proof
import colorsync_rgb16
import psd_icc
from srgb_still import _chunk

LOCK=threading.BoundedSemaphore(1)
MAX_PIXELS=2_000_000


def encode(raster,w,h,channels,profile):
    line=w*channels*2
    raw=b''.join(b'\0'+raster[y*line:(y+1)*line] for y in range(h))
    return (color_proof.PNG+_chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,16,6 if channels==4 else 2,0,0,0))
            +_chunk(b'iCCP',psd_icc.png_profile_payload(profile))
            +_chunk(b'IDAT',zlib.compress(raw,3))+_chunk(b'IEND',b''))


def render(asset,path,ffmpeg):
    if not LOCK.acquire(blocking=False):
        raise color_proof.ProofError('busy')
    try:
        return _render(asset,path,ffmpeg)
    except color_proof.ProofError:
        raise
    except (OSError,subprocess.SubprocessError,ValueError,OverflowError) as exc:
        raise color_proof.ProofError('engine') from exc
    finally:
        LOCK.release()


def source_samples(asset,path,ffmpeg):
    if asset.get('type')!='image' or path.suffix.lower()!='.png':
        raise color_proof.ProofError('format')
    with path.open('rb') as f:
        data=f.read(color_proof.MAX_BYTES+1)
    if len(data)<33 or not data.startswith(color_proof.PNG):
        raise color_proof.ProofError('malformed')
    alpha=data[25]==6
    profile,w,h,pieces=color_proof.inspect(data,bit_depth=16,straight_alpha=alpha)
    if w*h>MAX_PIXELS:
        raise color_proof.ProofError('size')
    if not profile:
        raise color_proof.ProofError('untagged')
    dest=psd_icc.srgb()
    if not dest or profile not in (dest,colorsync_rgb16.p3()):
        raise color_proof.ProofError('unverified')
    tag='rgba64be' if alpha else 'rgb48be'
    channels=4 if alpha else 3
    # Frames are decoded from the sanitized, bounded PNG only. Colors are
    # not sent through a scaling filter or an 8-bit machine canvas.
    clean=b''.join(pieces)
    job=subprocess.run([ffmpeg,'-v','error','-xerror','-nostdin','-threads','1','-protocol_whitelist','pipe',
                        '-f','png_pipe','-i','pipe:0','-frames:v','1','-pix_fmt',tag,
                        '-threads','1','-f','rawvideo','pipe:1'],input=clean,capture_output=True,timeout=12)
    if job.returncode or job.stderr.strip() or len(job.stdout)!=w*h*channels*2:
        raise color_proof.ProofError('malformed')
    return profile,w,h,channels,clean,job.stdout


def _render(asset,path,ffmpeg):
    profile,w,h,channels,clean,samples=source_samples(asset,path,ffmpeg)
    dest=psd_icc.srgb()
    if profile==dest:
        return clean, 'sRGB'
    if channels==3:
        converted=colorsync_rgb16.to_srgb(bytearray(samples),w,h)
    else:
        rgb=bytearray(w*h*6)
        for i in range(6):
            rgb[i::6]=samples[i::8]
        m=colorsync_rgb16.to_srgb(rgb,w,h)
        converted=bytearray(samples)
        for i in range(6):
            converted[i::8]=m[i::6]
    return encode(converted,w,h,channels,dest),'Display P3'
