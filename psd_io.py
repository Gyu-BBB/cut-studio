from __future__ import annotations

"""Local Photoshop composite interchange. No plugins, network, or external file references."""

import re
import struct
import subprocess
import tempfile
import uuid
from pathlib import Path
from urllib.parse import unquote
import psd_icc

MAX_PSD = 96 * 1024**2
MAX_EDGE = 8192
MAX_PIXELS = 24_000_000
HEADER = struct.Struct('>4sH6sHIIHH')
PSD_MIME = 'image/vnd.adobe.photoshop'
DEPTH_LOSS = 'This PSD was not imported: the current path cannot preserve 16- or 32-bit channel values.'


def dimensions(w, h):
    if not 1 <= w <= MAX_EDGE or not 1 <= h <= MAX_EDGE or w * h > MAX_PIXELS:
        raise ValueError('PSD dimensions exceed the local import limit.')
    return w, h


def encode_rgb_psd(w, h, rgba, *, profile=None):
    """Write one flattened Photoshop RGB image from straight canvas RGBA bytes."""
    dimensions(w, h)
    if len(rgba) != w * h * 4:
        raise ValueError('Incomplete PSD export frame.')
    # RGB planar channels, optional trusted color profile, no layers, raw composite.
    header = HEADER.pack(b'8BPS', 1, bytes(6), 3, h, w, 8, 3)
    resource=psd_icc.resource_bytes(profile)
    return b''.join((header,bytes(4),struct.pack('>I',len(resource)),resource,bytes(6),rgba[0::4],rgba[1::4],rgba[2::4]))


def inspect_psd(data):
    if len(data) < HEADER.size + 14:
        raise ValueError('The PSD file is incomplete.')
    sig, version, reserved, channels, h, w, depth, mode = HEADER.unpack_from(data)
    if sig != b'8BPS' or version != 1 or reserved != bytes(6):
        raise ValueError('Choose a PSD file. Large Document Format (.psb) is unsupported.')
    dimensions(w, h)
    if not 1 <= channels <= 16 or depth not in (1, 8, 16, 32):
        raise ValueError('This PSD channel layout is unsupported.')
    return w, h


def decode_composite(data, target, dir_, ffmpeg):
    if not 0 < len(data) <= MAX_PSD:
        raise ValueError('PSD files are limited to 96 MiB.')
    expected = inspect_psd(data)
    if HEADER.unpack_from(data)[6] in (16,32):
        raise ValueError(DEPTH_LOSS)
    source = dir_ / 'source.psd'
    psd_icc.strip_psd_resources(data,source,HEADER.size)
    job = subprocess.run([
        ffmpeg, '-hide_banner', '-loglevel', 'error', '-nostdin',
        '-protocol_whitelist', 'file', '-f', 'image2', '-pattern_type', 'none', '-c:v', 'psd',
        '-threads', '1', '-i', str(source), '-map', '0:v:0', '-frames:v', '1', '-an', '-sn', '-dn',
        '-c:v', 'png', '-pix_fmt', 'rgba', '-threads', '1', '-update', '1', str(target),
    ], capture_output=True, timeout=40)
    if job.returncode or not target.is_file():
        raise ValueError('The embedded PSD composite could not be decoded. Save in Photoshop with Maximize Compatibility enabled.')
    with target.open('rb') as head:
        png_header = head.read(24)
    if len(png_header) != 24:
        raise ValueError('The PSD conversion did not produce a PNG image.')
    sig, _, block, w, h = struct.unpack('>8sI4sII', png_header)
    if sig != bytes.fromhex('89504e470d0a1a0a') or block != b'IHDR' or (w, h) != expected:
        raise ValueError('The PSD image dimensions do not match its header.')


def dispatch(handler, store_media, ffmpeg):
    if handler.path == '/api/psd/import':
        data = handler.data(MAX_PSD)
        from psd_report import inspect, needs_composite_consent
        report=inspect(data,16)
        if report.get('compositeDepthBlocked'):
            return handler.payload(422,{'error':DEPTH_LOSS,'report':report})
        if not report['canFlatten']:
            if report['layerCount'] is not None:
                report['issues'].append({'code':'no_composite','level':'block'})
            return handler.payload(422,{'error':'The PSD has no readable embedded composite.','report':report})
        if needs_composite_consent(report) and handler.headers.get('X-PSD-Confirm-Loss')!='1':
            return handler.payload(409,{'error':'Review what will be lost in the flattened PSD import.','report':report})
        label = unquote(handler.headers.get('X-Filename', '')[:4096])
        # We retain a safe display name only; all real paths are locally generated.
        basename = re.split(r'[/\\\\]', label)[-1]
        stem = Path(basename).stem[:52].strip() or 'Photoshop'
        with tempfile.TemporaryDirectory(prefix='cut-psd-') as tmp:
            directory = Path(tmp)
            target = directory / 'composite.png'
            label="PSB" if report.get("format")=="PSB" else "PSD"
            if label=="PSB":
                from psb_composite import decode, PSBError
                try:
                    decode(data,target)
                except PSBError as exc:
                    report["issues"].append({"code":exc.code,"level":"block"})
                    return handler.payload(422,{"error":str(exc),"report":report})
            else:
                decode_composite(data, target, directory, ffmpeg)
                if report.get("iccProfile"):
                    replacement=psd_icc.srgb() if report["iccProfile"]["state"]=="srgb" else None
                    psd_icc.rewrite_png(target,directory/"profile-adjusted.png",replacement)
            asset = store_media(target, uuid.uuid4().hex, stem + f" ({label}).png")
        return handler.payload(201, {'asset': asset, 'mode': 'composite'})
    if handler.path == '/api/psd/export':
        width = int(handler.headers.get('X-PSD-Width', '0'))
        height = int(handler.headers.get('X-PSD-Height', '0'))
        dimensions(width, height)
        n = width * height * 4
        data = handler.data(n)
        output = encode_rgb_psd(width, height, data, profile=psd_icc.srgb())
        handler.send_response(200)
        handler.send_header('Content-Type', PSD_MIME)
        handler.send_header('Content-Disposition', 'attachment; filename="cut-studio-frame.psd"')
        handler.send_header('X-Content-Type-Options', 'nosniff')
        handler.send_header('Cache-Control', 'no-store')
        handler.send_header('Content-Length', str(len(output)))
        handler.end_headers()
        handler.wfile.write(output)
        return
    raise ValueError('Unsupported PSD operation.')
