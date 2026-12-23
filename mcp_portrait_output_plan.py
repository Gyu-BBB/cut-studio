"""Exact approved saved project portrait geometry/cadence preflight."""
from mcp_read_store import ProjectStore,ReadFault,REVISION,_id
import portrait_output_plan as native
import track_matte


def checked(project_id,revision,fmt,fps):
    _id(project_id)
    if type(revision) is not str or not REVISION.fullmatch(revision):raise ReadFault('INVALID_REVISION')
    if type(fmt) is not str or fmt not in native.FORMATS or type(fps) is not int or fps not in native.RATES:
        raise ReadFault('INVALID_PORTRAIT_PROFILE')


class ApprovedPortraitOutputPlanStore(ProjectStore):
    def __init__(self,root,scope):
        project_id,revision,fmt,fps=scope
        if type(fps) is str and fps in ('30','60'):fps=int(fps)
        checked(project_id,revision,fmt,fps)
        super().__init__(root)
        self._scope=(project_id,revision,fmt,fps)

    def assess(self,project_id,expected_revision,fmt,output_fps):
        checked(project_id,expected_revision,fmt,output_fps)
        if (project_id,expected_revision,fmt,output_fps)!=self._scope:raise ReadFault('PORTRAIT_PROFILE_OUTSIDE_SCOPE')
        with self._lock:
            summary,_,_,doc=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            try:
                # Whole program, same end-time calculation as the native export route.
                ticks=round(track_matte.end_time(doc)*doc['fps'])
                return native.plan(doc['width'],doc['height'],doc['fps'],ticks,fmt,output_fps)
            except (ValueError,TypeError,KeyError,ArithmeticError):
                raise ReadFault('PORTRAIT_PROFILE_UNSUPPORTED') from None
