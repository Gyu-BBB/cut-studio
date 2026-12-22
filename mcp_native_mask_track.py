"""Add one fixed, centered native translation mask in a private project copy."""
import os
from pathlib import Path
import subprocess
import tempfile
from uuid import uuid4

import mask_tracking
import multicam_timecode
from clip_volume_edit import clip_fields_copy
from mcp_approved_render import _verify_staged_mp4
from mcp_approved_video_import import _probe
from mcp_native_stabilization import (
    ApprovedShortNativeVideoStore, _LIMITS, _review as _plain_video,
)
from mcp_range_plan_store import _signature, _source_metadata
from mcp_read_store import ReadFault
from mcp_split_copy_store import _validated_result
from motion import normalize_motion

_GEOMETRY = {'maskShape': 'rectangle', 'maskX': .5, 'maskY': .5,
             'maskWidth': .25, 'maskHeight': .25, 'maskFeather': 0,
             'maskInvert': False}


def _review(project, request):
    try:
        state = _plain_video(project, request)
    except ReadFault as exc:
        code = str(exc)
        if code.startswith('NATIVE_STABILIZATION_'):
            raise ReadFault(code.replace('NATIVE_STABILIZATION_', 'NATIVE_MASK_TRACK_')) from None
        raise
    clip = state[2]
    if any(clip.get(k) for k in ('maskInvert', 'maskFeather', 'maskCompound', 'maskSourceSpan')) or (
        any(clip.get(k) is not None for k in ('maskKeys', 'maskSimilarity', 'maskFrameEdits', 'maskPath'))
    ):
        raise ReadFault('NATIVE_MASK_TRACK_EXISTING_MASK')
    return state


class ApprovedNativeMaskTrackStore(ApprovedShortNativeVideoStore):
    """Reuse the exact private short-video scope and digest-pinned staging."""
    approval_prefix = 'NATIVE_MASK_TRACK'

    def apply_approved_native_mask_track(self, project_id, clip_id, track_id, expected_revision, source_sha256):
        if (project_id, clip_id, track_id, expected_revision, source_sha256) != self._approval:
            raise ReadFault('NATIVE_MASK_TRACK_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary, _, _, project = self._read(project_id, include_project=True)
            if summary['revision'] != expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            saved, revision, clip, track, asset, length = _review(project, {
                'projectId': project_id, 'clipId': clip_id, 'trackId': track_id,
                'expectedRevision': expected_revision,
            })
            fps = saved['fps']
            try:
                with tempfile.TemporaryDirectory(prefix='cut-mcp-mask-track-', dir='/tmp') as temporary:
                    media = Path(temporary) / 'source.mp4'
                    name, before, row = self._stage(asset, media, source_sha256)
                    _probe(media)
                    _verify_staged_mp4(media, row, _LIMITS)
                    from server import FFMPEG, FFPROBE, private_mp4_input

                    options = private_mp4_input('.mp4')
                    packets = multicam_timecode.inspect(media, FFPROBE, private_mp4_input, fps)
                    if packets != asset['reverseSource']['frames']:
                        raise ReadFault('NATIVE_MASK_TRACK_CLOCK_MISMATCH')
                    keys = normalize_motion(mask_tracking.track(
                        FFMPEG, media, [*options, '-max_alloc', '67108864', '-threads', '1', '-c:v', 'h264'],
                        clip['sourceIn'], clip['duration'], .5, .5, .25, .25,
                    ))
                    if not 3 <= len(keys) <= 12 or keys[0]['t'] != 0:
                        raise ReadFault('NATIVE_MASK_TRACK_ANALYSIS_REFUSED')
                    if (_signature(os.stat(name, dir_fd=self._media_fd, follow_symlinks=False)) != _signature(before)
                            or _source_metadata(self._media_fd, asset['id']) != row):
                        raise ReadFault('NATIVE_MASK_TRACK_SOURCE_CHANGED')
            except ReadFault:
                raise
            except mask_tracking.TrackingFailure:
                raise ReadFault('NATIVE_MASK_TRACK_TARGET_UNCERTAIN') from None
            except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
                raise ReadFault('NATIVE_MASK_TRACK_ANALYSIS_REFUSED') from None
            receipt = {
                'ok': True, 'kind': 'native_mask_track_copy', 'projectId': saved['id'], 'revision': revision,
                'clipId': clip['id'], 'trackId': track['id'], 'fps': fps, 'frames': length,
                'keys': keys, 'sampleRate': mask_tracking.FPS, 'sourceVerified': True,
            }
            result, payload = _validated_result(clip_fields_copy(
                saved, receipt, uuid4().hex, _GEOMETRY | {'maskKeys': keys}, 'native_mask_track_copy',
            ))
            self._publish(payload, result['projectId'], project_id, expected_revision)
            return {key: value for key, value in result.items() if key != 'project'}
