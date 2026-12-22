"""Native first-frame polygon translation in a new private project only."""
import mask_tracking
from mcp_native_mask_track import ApprovedTranslationMaskStore
from mcp_polygon_mask_add import valid
from mcp_read_store import ReadFault


class ApprovedNativePolygonTrackStore(ApprovedTranslationMaskStore):
    approval_prefix = 'NATIVE_POLYGON_TRACK'
    kind = 'native_polygon_track_copy'

    def __init__(self, root, approval, points):
        if not valid(points):
            raise ReadFault('INVALID_NATIVE_POLYGON_TRACK_APPROVAL')
        self._points = tuple(tuple(point) for point in points)
        try:
            self._seed = mask_tracking.polygon_seed(self._path())
        except ValueError:
            raise ReadFault('INVALID_NATIVE_POLYGON_TRACK_APPROVAL') from None
        super().__init__(root, approval)

    def _path(self):
        return [[x/100, y/100] for x, y in self._points]

    def _geometry(self):
        return ({
            'maskShape': 'polygon', 'maskPath': self._path(),
        }, self._seed, True,
            {'pointsPercent': [list(point) for point in self._points]})

    def apply_approved_native_polygon_track(self, project_id, clip_id, track_id, expected_revision, source_sha256, points):
        if not valid(points) or tuple(tuple(point) for point in points) != self._points:
            raise ReadFault('NATIVE_POLYGON_TRACK_NOT_APPROVED')
        return self._apply_translation_mask(project_id, clip_id, track_id, expected_revision, source_sha256)
