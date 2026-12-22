"""One add-only native rotation/scale mask with a fixed approved seed."""
import mask_similarity

from mcp_native_mask_track import ApprovedTranslationMaskStore
from mcp_read_store import ReadFault
from motion import normalize_motion

_GEOMETRY = {'maskShape': 'rectangle', 'maskX': .49, 'maskY': .49,
             'maskWidth': .42, 'maskHeight': .23, 'maskFeather': 0,
             'maskInvert': False}


class ApprovedNativeSimilarityTrackStore(ApprovedTranslationMaskStore):
    approval_prefix = 'NATIVE_SIMILARITY_TRACK'
    kind = 'native_similarity_track_copy'

    def _check_project(self, saved, clip, asset, length):
        width, height = saved.get('width'), saved.get('height')
        if (type(width) is not int or type(height) is not int or not 16 <= width <= 1280
                or not 16 <= height <= 1280 or width * height > 1280 * 720
                or width * height * length > mask_similarity.MAX_RENDER_PIXELS
                or not .67 <= clip['duration'] <= 2 or not .5 <= asset['width']/asset['height'] <= 2.4):
            raise ReadFault(self.approval_prefix+'_PROJECT_UNSUPPORTED')

    def _analyze_mask(self, ffmpeg, media, options, clip, asset):
        width, height = asset['width'], asset['height']
        keys, similarity = mask_similarity.track(
            ffmpeg, media, options, clip['sourceIn'], clip['duration'],
            .49, .49, .42, .23, width/height, source_size=(width, height),
        )
        keys = normalize_motion(keys)
        similarity = mask_similarity.normalize(similarity)
        if (similarity is None or len(keys) < 4
                or [row['t'] for row in similarity] != [row['t'] for row in keys]):
            raise ReadFault(self.approval_prefix+'_ANALYSIS_REFUSED')
        return _GEOMETRY | {'maskSimilarity': similarity}, keys, {'similarity': similarity}

    def apply_approved_native_similarity_track(self, project_id, clip_id, track_id, expected_revision, source_sha256):
        return self._apply_translation_mask(project_id, clip_id, track_id, expected_revision, source_sha256)
