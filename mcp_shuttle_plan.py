"""Read one explicitly approved saved J/K/L clock; no live transport or media."""
import math

from edit_preflight import _FPS, _MAX_SECONDS, _frame, _index
from mcp_approved_render import _private
from mcp_read_store import REVISION, ProjectStore, ReadFault, _id

RATES=frozenset((-8,-4,-2,-1,0,1,2,4,8))


def shuttle_geometry(frame,end_frame,fps,current_rate,key,elapsed_millis,native_end_seconds=None):
    """Mirror the native pure helper including floating-point boundary order."""
    end=end_frame/fps if native_end_seconds is None else native_end_seconds
    at=frame/fps
    def display(position):
        scaled=max(0,position*fps)
        base=math.floor(scaled)
        return base+(scaled-base>=.5)
    if key=='k':
        return dict(startFrame=frame,keyRate=0,projectedFrame=frame,projectedRate=0,stoppedAtBoundary=False)
    direction=-1 if key=='j' else 1
    rate=direction*(min(8,abs(current_rate)*2) if current_rate*direction>0 else 1)
    position=min(end,max(0,at))
    if (rate>0 and position>=end-.00001) or (rate<0 and position<=.00001):
        return dict(startFrame=display(position),keyRate=0,projectedFrame=display(position),projectedRate=0,stoppedAtBoundary=True)
    if rate<0 and position>=end-.00001:
        position=max(0,end-1/fps)
    next_position=position+elapsed_millis/1000*rate
    boundary=next_position>=end or (next_position<=0 and rate<0)
    projected=min(end,max(0,next_position))
    return dict(startFrame=display(position),keyRate=rate,projectedFrame=display(projected),
                projectedRate=0 if boundary else rate,stoppedAtBoundary=boundary)


def plan_saved(project,frame,rate,key,elapsed):
    fps=project.get('fps')
    tracks=_index(project.get('tracks'),16,1)
    clips=_index(project.get('clips'),180)
    if (type(project.get('version')) is not int or project['version']!=1 or type(fps) is not int
        or fps not in _FPS or tracks is None or not clips):
        raise ReadFault('SHUTTLE_PLAN_UNSUPPORTED_TIMELINE')
    end=0
    native_end=0.0
    for clip in clips.values():
        # The native program end excludes matte source tracks; this narrow clock
        # explicitly rejects matte projects instead of predicting the wrong end.
        t=clip.get('trackId')
        if type(t) is not str or t not in tracks or clip.get('trackMatte'):
            raise ReadFault('SHUTTLE_PLAN_UNSUPPORTED_TIMELINE')
        left,count=(_frame(clip.get(k),fps) for k in ('start','duration'))
        if left is None or count is None or not count or left+count>fps*_MAX_SECONDS:
            raise ReadFault('SHUTTLE_PLAN_UNSUPPORTED_TIMELINE')
        end=max(end,left+count)
        # Match native normalized clips and the actual addition order in anim().
        native_end=max(native_end,left/fps+count/fps)
    if (type(frame) is not int or not 0<=frame<=end or type(rate) is not int or rate not in RATES
        or type(key) is not str or key not in ('j','k','l') or type(elapsed) is not int or not 0<=elapsed<=300000):
        raise ReadFault('SHUTTLE_PLAN_INVALID_CLOCK')
    return dict(projectId=project['id'],fps=fps,endFrameExclusive=end,inputFrame=frame,previousRate=rate,key=key,
                elapsedMillis=elapsed,basis='saved_timeline_explicit_clock',filesVerified=False,
                **shuttle_geometry(frame,end,fps,rate,key,elapsed,native_end))


class ApprovedShuttlePlanStore(ProjectStore):
    def __init__(self,root,approval):
        pid,rev=approval
        _id(pid)
        if type(rev) is not str or not REVISION.fullmatch(rev):
            raise ReadFault('INVALID_SHUTTLE_PLAN_APPROVAL')
        super().__init__(root)
        try:self._privacy()
        except ReadFault:
            self.close()
            raise
        self._approval=tuple(approval)

    def _privacy(self):
        if not _private(self._fd):raise ReadFault('SHUTTLE_PLAN_ROOT_NOT_PRIVATE')

    def inspect_approved_shuttle_plan(self,project_id,expected_revision,current_frame,previous_rate,key,elapsed_millis):
        if (project_id,expected_revision)!=self._approval:
            raise ReadFault('SHUTTLE_PLAN_NOT_APPROVED')
        with self._lock:
            self._privacy()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            return plan_saved(project,current_frame,previous_rate,key,elapsed_millis)|{'revision':summary['revision']}
