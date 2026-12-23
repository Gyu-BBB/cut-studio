"""QA-03 saved-project eligibility only; never opens or certifies media."""
import bounded_cut_mix
from mcp_approved_render import _private
from mcp_read_store import REVISION,ProjectStore,ReadFault,_id

PROFILES={'hevc_full_native','hevc_range','hevc_custom_output','other'}


def inspect_saved(project,output_profile):
    if type(output_profile) is not str or output_profile not in PROFILES:
        raise ReadFault('INVALID_BOUNDED_CUT_PROFILE')
    if output_profile!='hevc_full_native':
        selected=None;reason='output_profile'
    else:
        try:selected=bounded_cut_mix.candidate(project)
        except (KeyError,TypeError,ValueError,IndexError,OverflowError):selected=None
        reason='none' if selected else 'saved_structure'
    clips=selected[0] if selected else []
    count=len(clips)
    return {'kind':'approved_bounded_cut_preflight','outputProfile':output_profile,
            'structuralCandidate':bool(selected),'reason':reason,
            'candidateSourceCount':count,
            'candidateDurationFrames':round(sum(c['duration'] for c in clips)*30),
            'candidateScaledVideoBranches':1 if selected else 0,
            'candidateContiguousAudioBranches':1 if selected else 0,
            'unoptimizedClipBranches':count,
            'requiresMediaCertification':bool(selected),'mediaFilesOpened':False,
            'mediaCertified':False,'resourceGuardEvaluated':False,'renderSubmitted':False}


class ApprovedBoundedCutPreflightStore(ProjectStore):
    def __init__(self,root,approval):
        pid,rev=approval;_id(pid)
        if type(rev) is not str or not REVISION.fullmatch(rev):
            raise ReadFault('INVALID_BOUNDED_CUT_APPROVAL')
        super().__init__(root)
        try:self._privacy()
        except ReadFault:
            self.close();raise
        self._approval=tuple(approval)

    def _privacy(self):
        if not _private(self._fd):raise ReadFault('BOUNDED_CUT_ROOT_NOT_PRIVATE')

    def inspect_approved_bounded_cut_preflight(self,project_id,expected_revision,output_profile):
        if (project_id,expected_revision)!=self._approval:
            raise ReadFault('BOUNDED_CUT_NOT_APPROVED')
        with self._lock:
            self._privacy()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            return inspect_saved(project,output_profile)
