"""Exact read-only native effect recovery counts, never media or UI labels."""
from mcp_read_store import REVISION, ProjectStore, ReadFault, _id
from native_project_effects import effect_findings

_CODES=('malformed_effect_entry','unsupported_effect_type',
        'malformed_effect_stack','unavailable_plugin_reference')
MAX_EFFECT_ROWS=2048
MAX_FINDINGS=500


def _validate(project_id,expected_revision):
    _id(project_id)
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')


def effect_summary(project):
    counts=dict.fromkeys(_CODES,0)
    rows=total=affected=0
    for clip in project['clips']:
        entries=clip.get('effects')
        rows+=len(entries) if isinstance(entries,list) else 0
        if rows>MAX_EFFECT_ROWS:raise ReadFault('PROJECT_EFFECT_REVIEW_LIMIT')
        hit=False
        for code,_ in effect_findings(clip):
            counts[code]+=1
            total+=1
            if total>MAX_FINDINGS:raise ReadFault('PROJECT_EFFECT_REVIEW_LIMIT')
            hit=True
        affected+=int(hit)
    return {'examinedClipCount':len(project['clips']),'affectedClipCount':affected,
            'effectFindingCount':total,'counts':counts}


class ProjectEffectReviewStore(ProjectStore):
    def __init__(self,data_root,scope):
        _validate(*scope)
        super().__init__(data_root)
        self._scope=scope

    def inspect_project_effect_recovery(self,project_id,expected_revision):
        _validate(project_id,expected_revision)
        if (project_id,expected_revision)!=self._scope:
            raise ReadFault('PROJECT_EFFECT_REVIEW_OUTSIDE_SCOPE')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            counts=effect_summary(project)
        return {'schemaVersion':1,'projectId':project_id,'revision':expected_revision,
                'scope':'native_open_effect_findings','resourceAvailabilityChecked':False,**counts}
