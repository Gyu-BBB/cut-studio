"""Opt-in export diagnostics: saved layout and metadata only, no asset directory."""
from mcp_read_store import FPS,MAX_SECONDS,REVISION,ProjectStore,ReadFault,_id,_int
from render_preflight import inspect_range_render_layout

_REASONS={
    'EMPTY_RANGE':'EMPTY_RANGE','MISSING_SOURCE':'SAVED_SOURCE_REFERENCE_MISSING',
    'SOURCE_WINDOW_INVALID':'SOURCE_WINDOW_INVALID','UNSUPPORTED_CLIP_FEATURE':'UNSUPPORTED_CLIP_FEATURE',
    'UNSUPPORTED_TRANSITION_LAYOUT':'UNSUPPORTED_TRANSITION_LAYOUT',
}


class RangeCompatibilityStore(ProjectStore):
    def inspect_range_export_compatibility(self, project_id, start_frame, end_frame_exclusive, expected_revision):
        _id(project_id);_int(start_frame,0,MAX_SECONDS*max(FPS))
        _int(end_frame_exclusive,0,MAX_SECONDS*max(FPS))
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            raise ReadFault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if expected_revision!=summary['revision']:
            raise ReadFault('REVISION_MISMATCH')
        if not start_frame<end_frame_exclusive<=summary['durationFrames']:
            raise ReadFault('INVALID_RANGE')
        request={'projectId':project_id,'expectedRevision':expected_revision,
                 'startFrame':start_frame,'endFrameExclusive':end_frame_exclusive}
        formats=[]
        for preset in ('mp4','prores422'):
            problem=inspect_range_render_layout(project,{**request,'preset':preset})
            formats.append({'format':preset,'status':'metadata_match' if problem is None else 'blocked',
                            'reason':None if problem is None else _REASONS.get(problem,'INVALID_SAVED_LAYOUT')})
        for preset in ('hevc','prores4444Alpha'):
            formats.append({'format':preset,'status':'not_checked','reason':'OUTSIDE_VALIDATED_FORMATS'})
        return {'schemaVersion':1,'kind':'range_export_compatibility','projectId':project_id,
                'revision':expected_revision,'fps':summary['fps'],
                'range':{'startFrame':start_frame,'endFrameExclusive':end_frame_exclusive},
                'formats':formats,'sourceFilesChecked':False,'codecAvailabilityChecked':False,'createdJob':False}
