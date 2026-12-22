"""Explicit opt-in: count original local media without opening media data."""
from collections import Counter
import os

from mcp_read_store import ID, REVISION, ProjectStore, ReadFault, _id
from mcp_range_plan_store import ASSET_LIMIT, NATIVE_EXTENSIONS, _ordinary, _source_metadata, _technical_fields

MAX_REFERENCED = 32
SOURCE_EXTENSIONS = NATIVE_EXTENSIONS | {'.mxf'}


class SourceStatusStore(ProjectStore):
    def __init__(self, data_root):
        super().__init__(data_root, pin_media=True)

    def _present(self, ident, saved):
        if saved is None:return False
        try:
            record = _source_metadata(self._media_fd, ident)
            if _technical_fields(record) != _technical_fields(saved):return False
            name = record.get('filename')
            if not isinstance(name, str) or not name.startswith(ident) or name[len(ident):] not in SOURCE_EXTENSIONS:
                return False
            # Stat the app-owned basename at the pinned media directory; never open this file.
            return _ordinary(os.stat(name, dir_fd=self._media_fd, follow_symlinks=False))
        except (ReadFault, OSError):
            return False

    def get_timeline_source_status(self, project_id, expected_revision):
        _id(project_id)
        if not isinstance(expected_revision, str) or not REVISION.fullmatch(expected_revision):
            raise ReadFault('INVALID_REVISION')
        with self._lock:
            summary, _, _, project = self._read(project_id, include_project=True)
            if summary['revision'] != expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            assets = project.get('assets', [])
            if not isinstance(assets, list) or len(assets) > ASSET_LIMIT:
                raise ReadFault('INVALID_PROJECT')
            catalog = {}
            for asset in assets:
                if not isinstance(asset, dict):raise ReadFault('INVALID_PROJECT')
                ident = _id(asset.get('id'))
                if ident in catalog:raise ReadFault('INVALID_PROJECT')
                catalog[ident] = asset
            kinds = Counter()
            missing_reference = 0
            for clip in project['clips']:
                if clip['kind'] == 'text':continue
                ident = clip.get('assetId')
                if not isinstance(ident, str) or not ID.fullmatch(ident):
                    missing_reference += 1
                    continue
                kinds[(ident, clip['kind'])] += 1
            referenced = {ident for ident, _ in kinds}
            if len(referenced) > MAX_REFERENCED:raise ReadFault('SOURCE_STATUS_LIMIT')
            present = {ident for ident in referenced if self._present(ident, catalog.get(ident))}
            available = sum(count for (ident, kind), count in kinds.items()
                            if ident in present and catalog[ident]['type'] == kind)
            used = sum(kinds.values()) + missing_reference
            return {
                'schemaVersion': 1, 'projectId': project_id, 'revision': expected_revision,
                'referencedOriginalCount': len(referenced), 'availableOriginalCount': len(present),
                'unavailableOriginalCount': len(referenced) - len(present),
                'mediaClipCount': used, 'availableMediaClipCount': available,
                'unavailableMediaClipCount': used - available,
            }
