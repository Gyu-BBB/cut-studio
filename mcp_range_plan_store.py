"""Read the exact saved revision and attest only bounded local file metadata."""
import json
import math
import os
import stat

from mcp_read_store import (FPS, MAX_SECONDS, READ_FLAGS, REVISION, ProjectStore,
                            ReadFault, _id, _int, _pairs, _unknown_constant)
from render_preflight import PRESETS, plan_range_render

# Conservative subset contract: app-import filenames are exactly ID + lowercase
# supported extension. Custom basenames, proxies and preview files are not proof.
NATIVE_EXTENSIONS = frozenset(('.mp4','.mov','.m4v','.mkv','.webm','.avi','.mpg','.mpeg',
    '.mp3','.wav','.m4a','.aac','.flac','.ogg','.opus','.aiff','.aif',
    '.png','.jpg','.jpeg','.webp','.tiff','.tif','.bmp'))
MAX_SIDECAR_BYTES = 16 * 1024
ASSET_LIMIT = 500


def _signature(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


def _ordinary(info):
    return stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size > 0


def _source_metadata(fd, ident):
    sidecar = ident + '.json'
    before = os.stat(sidecar, dir_fd=fd, follow_symlinks=False)
    if not _ordinary(before) or before.st_size > MAX_SIDECAR_BYTES:
        raise ReadFault('SOURCE_METADATA_INVALID')
    handle = os.open(sidecar, READ_FLAGS, dir_fd=fd)
    with os.fdopen(handle, 'rb') as f:
        if _signature(os.fstat(f.fileno())) != _signature(before):
            raise ReadFault('SOURCE_METADATA_INVALID')
        raw = f.read(MAX_SIDECAR_BYTES + 1)
        after = os.fstat(f.fileno())
    if (len(raw) != before.st_size or _signature(after) != _signature(before)
        or _signature(os.stat(sidecar,dir_fd=fd,follow_symlinks=False)) != _signature(before)):
        raise ReadFault('SOURCE_METADATA_INVALID')
    try:
        row = json.loads(raw.decode('utf-8'),object_pairs_hook=_pairs,parse_constant=_unknown_constant)
    except (ValueError, RecursionError, UnicodeError):
        raise ReadFault('SOURCE_METADATA_INVALID') from None
    if not isinstance(row, dict) or row.get('id') != ident:
        raise ReadFault('SOURCE_METADATA_INVALID')
    return row


def _technical_fields(row):
    kind = row.get('type')
    duration = row.get('duration')
    audio = row.get('hasAudio')
    w, h = row.get('width'), row.get('height')
    if (kind not in ('audio','video','image') or type(audio) is not bool
        or type(duration) not in (int,float) or not 0 < duration <= 10**7 or not math.isfinite(duration)
        or any(type(x) is not int or not 0 <= x <= 32768 for x in (w,h))
        or (kind != 'audio' and (not w or not h or w*h > 45_000_000))):
        raise ReadFault('SOURCE_METADATA_INVALID')
    return kind,duration,audio,w,h


class RangePlanStore(ProjectStore):
    def __init__(self, data_root):
        super().__init__(data_root, pin_media=True)

    def _verified_inventory(self, assets):
        if not isinstance(assets,list) or len(assets)>ASSET_LIMIT:
            raise ReadFault('BAD_SNAPSHOT')
        seen = set()
        fd = self._media_fd
        for asset in assets:
            if not isinstance(asset,dict):
                raise ReadFault('BAD_SNAPSHOT')
            ident=asset.get('id')
            try:
                _id(ident)
            except ReadFault:
                raise ReadFault('BAD_SNAPSHOT') from None
            if ident in seen:
                raise ReadFault('BAD_SNAPSHOT')
            try:
                row=_source_metadata(fd,ident)
                if _technical_fields(row)!=_technical_fields(asset):
                    raise ReadFault('SOURCE_METADATA_MISMATCH')
                # Use only the extension from a bounded, app-generated basename.
                name=row.get('filename')
                if (not isinstance(name,str) or not name.startswith(ident)
                    or name[len(ident):] not in NATIVE_EXTENSIONS):
                    raise ReadFault('SOURCE_METADATA_INVALID')
                info=os.stat(ident+name[len(ident):],dir_fd=fd,follow_symlinks=False)
                if not _ordinary(info):
                    raise ReadFault('MISSING_SOURCE')
            except OSError:
                raise ReadFault('MISSING_SOURCE') from None
            seen.add(ident)
        return seen

    def preview_range_render(self, project_id, start_frame, end_frame_exclusive, preset, expected_revision):
        _id(project_id)
        _int(start_frame,0,MAX_SECONDS*max(FPS))
        _int(end_frame_exclusive,0,MAX_SECONDS*max(FPS))
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            raise ReadFault('INVALID_REVISION')
        if not isinstance(preset,str) or preset not in PRESETS:
            raise ReadFault('UNSUPPORTED_PRESET')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
            if expected_revision!=summary['revision']:
                raise ReadFault('REVISION_MISMATCH')
            ids=self._verified_inventory(project.get('assets'))
            result=plan_range_render(project,
                {'projectId':project_id,'expectedRevision':expected_revision,
                 'startFrame':start_frame,'endFrameExclusive':end_frame_exclusive,'preset':preset},
                verified_asset_ids=ids)
            latest,_,_=self._read(project_id)
            if expected_revision!=latest['revision']:
                raise ReadFault('REVISION_MISMATCH')
        if not result['ok']:
            raise ReadFault(result['error']['code'])
        return result
