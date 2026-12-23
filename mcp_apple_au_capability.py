"""Read-only exact project revision and selected fixed Apple Audio Unit preflight."""
from mcp_read_store import ProjectStore,REVISION,ReadFault,_id
import apple_au_capability as native


def checked(project_id,revision,effect):
    _id(project_id)
    if type(revision) is not str or not REVISION.fullmatch(revision):raise ReadFault('INVALID_REVISION')
    if type(effect) is not str or effect not in native.MODES:raise ReadFault('INVALID_APPLE_AU_EFFECT')


class ApprovedAppleAUCapabilityStore(ProjectStore):
    def __init__(self,root,scope):
        checked(*scope)
        super().__init__(root)
        self._scope=tuple(scope)

    def assess(self,project_id,expected_revision,effect):
        checked(project_id,expected_revision,effect)
        if (project_id,expected_revision,effect)!=self._scope:raise ReadFault('APPLE_AU_CAPABILITY_OUTSIDE_SCOPE')
        with self._lock:
            summary,_,_,doc=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            assets=doc.get('assets',[])
            if type(assets) is not list or len(assets)>500:raise ReadFault('APPLE_AU_CAPABILITY_ASSET_LIMIT')
            count=sum(native.eligible_source(a) for a in assets)
            return {'kind':'approved_apple_au_capability','eligibleSourceCount':count,
                    'mediaInspected':False,'projectWritten':False,**native.report(effect)}
