"""XCH-18: redacted exact-saved-title font dependency status for the native Mac renderer."""
from edit_preflight import _index
from mcp_read_store import ProjectStore,REVISION,ReadFault,_id
from title_typography import DEFAULT_FONT,FONTS,family_name,resolve_font


def checked(project_id,clip_id,track_id,expected_revision):
    for identifier in (project_id,clip_id,track_id):_id(identifier)
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')


class ApprovedTitleFontAvailabilityStore(ProjectStore):
    """One read-only title dependency query; no family name, title content or font paths returned."""
    def __init__(self,root,approval):
        checked(*approval)
        super().__init__(root)
        self._approval=tuple(approval)

    def inspect(self,project_id,clip_id,track_id,expected_revision):
        checked(project_id,clip_id,track_id,expected_revision)
        if (project_id,clip_id,track_id,expected_revision)!=self._approval:
            raise ReadFault('TITLE_FONT_AVAILABILITY_NOT_APPROVED')
        with self._lock:
            summary,_,_,doc=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            clips=_index(doc.get('clips'),180)
            tracks=_index(doc.get('tracks'),16,1)
            if clips is None or tracks is None:raise ReadFault('BAD_SNAPSHOT')
            c,t=clips.get(clip_id),tracks.get(track_id)
            if (not c or not t or c.get('kind')!='text' or c.get('trackId')!=track_id or
                c.get('assetId') is not None or t.get('type')!='visual' or t.get('role')=='caption'):
                raise ReadFault('TITLE_FONT_AVAILABILITY_UNSUPPORTED_TITLE')
            requested=c.get('fontFamily',DEFAULT_FONT)
            if type(requested) is not str or requested!=family_name(requested):
                raise ReadFault('TITLE_FONT_AVAILABILITY_UNSUPPORTED_FAMILY')
            # Resolve using the same fixed native catalog as /api/title-fonts
            # and FFmpeg output. Unknown families never become filesystem paths.
            state=('outside_native_catalog' if requested not in FONTS else
                   'available' if resolve_font(requested) else 'native_font_file_missing')
        ready=state=='available'
        return {'ok':True,'kind':'approved_title_font_availability','projectId':project_id,'revision':expected_revision,
                'clipId':clip_id,'trackId':track_id,'status':state,
                'previewWhenVisible':'requested_family' if ready else 'temporary_native_fallback',
                'outputWhenVisible':'available_for_this_title' if ready else 'requires_explicit_replacement',
                'fontFileImported':False,'rendered':False}
