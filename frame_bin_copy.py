"""Explicit saved-project copy with one bounded native transparent sRGB capture.

The existing proof compositor admits only tagged stills at 720p; no video,
title, high-depth or arbitrary graph rendering is introduced here.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import tempfile
import threading
import uuid
import zlib

import color_proof
import psd_icc
import srgb_still

ERROR = '저장된 일반 720p sRGB 프루프 프레임만 새 사본의 미디어에 추가할 수 있어요.'
MAX_PROJECT = 2 * 1024**2
MAX_PNG = color_proof.MAX_BYTES
MAX_ASSETS = 500
GATE = threading.Lock()
KEYS = {'project', 'frame'}
IDENT = re.compile(r'[a-zA-Z0-9_-]{1,64}')


def need(condition):
    if not condition:
        raise ValueError(ERROR)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(',', ':')).encode('utf-8')


def read_exact(path, limit):
    """Bounded ordinary file, stable descriptor and named inode, no links."""
    def fingerprint(st):
        return (st.st_dev, st.st_ino, st.st_mode, st.st_nlink, st.st_size,
                st.st_mtime_ns, st.st_ctime_ns)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        need(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and
             0 < before.st_size <= limit)
        with os.fdopen(fd, 'rb', closefd=False) as f:
            data = f.read(before.st_size + 1)
        need(len(data) == before.st_size and
             fingerprint(before) == fingerprint(os.fstat(fd)) == fingerprint(path.lstat()))
        return data
    finally:
        os.close(fd)


def png_profile(data, width, height, profile):
    """Exact output of the native proof encoder; no extra ancillary chunks."""
    need(type(data) is bytes and 0 < len(data) <= MAX_PNG and profile is not None)
    got, w, h, _ = color_proof.inspect(data, straight_alpha=True)
    need((w, h, got) == (width, height, profile))
    pos = 8
    chunks = []
    while pos < len(data):
        size, tag = struct.unpack_from('>I4s', data, pos)
        payload = data[pos+8:pos+8+size]
        chunks.append((tag, payload))
        pos += 12 + size
        need(len(chunks) <= 4)
    need([tag for tag, _ in chunks] == [b'IHDR', b'iCCP', b'IDAT', b'IEND'])
    need(chunks[1][1] == psd_icc.png_profile_payload(profile))
    stride = width*4 + 1
    try:
        dec = zlib.decompressobj()
        raw = dec.decompress(chunks[2][1], stride*height+1)
        need(dec.eof and not dec.unused_data and not dec.unconsumed_tail and
             len(raw) == stride*height and all(raw[i] == 0 for i in range(0, len(raw), stride)))
    except zlib.error:
        raise ValueError(ERROR) from None
    return hashlib.sha256(data).hexdigest()


def publish(files):
    """Exclusive links; project published last. Roll back only owned links."""
    created = []
    try:
        for src, dst in files:
            os.link(src, dst, follow_symlinks=False)
            created.append((src,dst))
    except Exception:
        for src,dst in reversed(created):
            try:
                a,b=src.lstat(),dst.lstat()
                if (a.st_dev,a.st_ino)==(b.st_dev,b.st_ino):dst.unlink()
            except FileNotFoundError:
                pass
        raise


def capture(request, projects, media, validate, read_asset, store_media, write_json,
            save_lock, ffmpeg):
    """Capture from the currently saved exact graph into a NEW saved project."""
    need(type(request) is dict and set(request) == KEYS and
         type(request['project']) is dict and type(request['frame']) is int)
    graph = request['project']
    pid = graph.get('id')
    need(type(pid) is str and bool(IDENT.fullmatch(pid)) and
         type(graph.get('version')) is int and graph['version'] == 1 and
         graph.get('stillWorkingColor') is None and 'clipGroups' not in graph)
    need(GATE.acquire(blocking=False))
    try:
        for folder in (projects, media):
            need(folder.is_dir() and not folder.is_symlink())
        saved_path = projects/(pid+'.cutstudio.json')
        with save_lock:
            saved_bytes = read_exact(saved_path, MAX_PROJECT)
            saved = json.loads(saved_bytes)
            need(canonical(saved) == canonical(graph))
            normalized = validate(saved)
            need(canonical(normalized) == canonical(saved) and len(normalized['assets']) < MAX_ASSETS)
        width, height, layers = srgb_still.plan(normalized, request['frame'], transparent=True)
        profile = color_proof.profile_bytes(color_proof.PROFILES['sRGB'])
        need(profile is not None)
        with tempfile.TemporaryDirectory(prefix='.cut-frame-copy-', dir=media.parent) as tmp:
            stage = Path(tmp)
            captured = {}
            for aid, *_ in layers:
                if aid in captured:
                    continue
                asset, path = read_asset(aid)
                need(type(aid) is str and bool(IDENT.fullmatch(aid)) and
                     asset.get('id') == aid and path.suffix.lower() == '.png')
                source_bytes = read_exact(path, MAX_PNG)
                icc,w,h,_=color_proof.inspect(source_bytes,straight_alpha=True)
                need((icc,w,h)==(profile,width,height))
                source_copy = stage/(aid+'.source.png')
                with source_copy.open('xb') as f:
                    f.write(source_bytes)
                captured[aid] = (asset, path, hashlib.sha256(source_bytes).digest(), source_copy)
            def source(aid):
                asset, _, _, src = captured[aid]
                return asset, src
            data = srgb_still.compose(normalized, request['frame'], source, ffmpeg, transparent=True)
            digest = png_profile(data, width, height, profile)
            frame_file = stage/'capture.png'
            frame_file.write_bytes(data)
            aid, copy_id = uuid.uuid4().hex, uuid.uuid4().hex
            label = f'Frame-{request["frame"]:06d}.png'
            registry = stage/'registry'
            registry.mkdir()
            asset = store_media(frame_file, aid, label, media_dir=registry, source_ext='.png',
                                preview_timeout=8, private_png_import=True)
            image, metadata = registry/(aid+'.png'), registry/(aid+'.json')
            need(read_exact(image, MAX_PNG) == data and
                 {p.name for p in registry.iterdir()} == {image.name, metadata.name})
            record = json.loads(read_exact(metadata, 65536))
            need(asset.get('id') == aid and asset.get('name') == label and
                 asset.get('type') == 'image' and asset.get('hasAudio') is False and
                 (asset.get('width'), asset.get('height')) == (width,height) and
                 asset.get('url') == '/media/'+aid and record.get('filename') == image.name and
                 not {'previewFilename','previewUrl'} & record.keys() and
                 record == {**asset, 'filename': image.name})
            # Validation uses only the known pre-existing records and the
            # staged artwork; no partial global registration needed.
            # Preserve the exact previously validated public record values.
            existing = {a['id']:(a,read_asset(a['id'])[1]) for a in normalized['assets']}
            existing[aid] = (asset, image)
            copy = json.loads(canonical(normalized))
            copy['id'] = copy_id
            copy['name'] = 'Frame capture '+copy_id[:8]
            copy['assets'].append(asset)
            checked = validate(copy, isolated_assets=existing)
            need(canonical(checked) == canonical(copy))
            new_project = stage/(copy_id+'.cutstudio.json')
            write_json(new_project, checked)
            need(canonical(json.loads(read_exact(new_project, MAX_PROJECT))) == canonical(checked))
            with save_lock:
                need(read_exact(saved_path, MAX_PROJECT) == saved_bytes and
                     canonical(validate(saved)) == canonical(normalized) and
                     all(folder.is_dir() and not folder.is_symlink() for folder in (projects,media)))
                for ident,(before, original, expected, _) in captured.items():
                    after, path = read_asset(ident)
                    need(path == original and canonical(after) == canonical(before) and
                         hashlib.sha256(read_exact(path, MAX_PNG)).digest() == expected)
                publish(((image, media/image.name), (metadata,media/metadata.name),
                         (new_project,projects/new_project.name)))
            return {'project':checked, 'asset':asset, 'frame':request['frame'],
                    'pngSha256':digest, 'sourceProject':pid, 'copyOnly':True}
    finally:
        GATE.release()
