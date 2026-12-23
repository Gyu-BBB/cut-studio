"""OUT-02: explicit 4K MP4 metadata only; never a render request or media probe."""
from typing import Annotated,Literal
from typing_extensions import TypedDict
from pydantic import Field
import output_cadence,output_size
from edit_preflight import _frame
from mcp_approved_render import _private
from mcp_read_store import REVISION,ProjectStore,ReadFault,_id
from render_preflight import PROFILES,FPS

Id=Annotated[str,Field(strict=True,pattern=r'^[A-Za-z0-9_-]{1,64}$')]
Rev=Annotated[str,Field(strict=True,pattern=r'^sha256:[a-f0-9]{64}$')]
Rate=Annotated[int,Field(strict=True,ge=24,le=60)]|Literal['24000/1001','30000/1001','60000/1001']|None
Scope=Literal['whole','marked']
class OutputPlanArguments(TypedDict):
    project_id:Id
    expected_revision:Rev
    scope:Scope
    output_fps:Rate

class OutputPlan(TypedDict):
    kind:Literal['approved_4k_mp4_geometry_plan']
    projectId:Id
    revision:Rev
    scope:Scope
    format:Literal['mp4']
    outputSize:Literal['3840x2160']
    projectWidth:int
    projectHeight:int
    projectFps:int
    outputFpsNumerator:int
    outputFpsDenominator:int
    startFrame:int
    endFrameExclusive:int
    outputFrameCount:int
    contentWidth:int
    contentHeight:int
    padLeft:int
    padTop:int
    padRight:int
    padBottom:int
    filesVerified:Literal[False]
    renderSubmitted:Literal[False]
    resourceAvailabilityChecked:Literal[False]

def checked(pid,rev):
    _id(pid)
    if type(rev) is not str or not REVISION.fullmatch(rev):raise ReadFault('INVALID_4K_PLAN_APPROVAL')

def plan(project,summary,scope,rate):
    dims=(project.get('width'),project.get('height'));fps=project.get('fps')
    if dims not in PROFILES or type(fps) is not int or fps not in FPS or any(c.get('trackMatte') for c in project['clips']):
        raise ReadFault('4K_PLAN_UNSUPPORTED_TIMELINE')
    end=summary['durationFrames']
    if scope=='whole':start,stop=0,end
    elif scope=='marked':
        marks=project.get('exportRange',{})
        if type(marks) is not dict:raise ReadFault('4K_PLAN_INVALID_RANGE')
        start,stop=(_frame(marks.get(k),fps) for k in ('in','out'))
    else:raise ReadFault('4K_PLAN_INVALID_RANGE')
    if start is None or stop is None or not 0<=start<stop<=end:raise ReadFault('4K_PLAN_INVALID_RANGE')
    try:
        selected=output_cadence.choice(rate,'mp4',fps,stop-start)
        count=output_cadence.frame_count(selected or fps,fps,stop-start)
        num,den=output_cadence.NTSC_RATES[selected] if type(selected) is str else (selected or fps,1)
        size=output_size.choice('3840x2160','mp4',dims)
        sw,sh,left,top=output_size.fit_geometry(size,dims)
    except (ValueError,TypeError,KeyError):raise ReadFault('4K_PLAN_INVALID_CADENCE') from None
    return dict(kind='approved_4k_mp4_geometry_plan',projectId=project['id'],revision=summary['revision'],scope=scope,format='mp4',
        outputSize='3840x2160',projectWidth=dims[0],projectHeight=dims[1],projectFps=fps,outputFpsNumerator=num,outputFpsDenominator=den,
        startFrame=start,endFrameExclusive=stop,outputFrameCount=count,contentWidth=sw,contentHeight=sh,
        padLeft=left,padTop=top,padRight=3840-sw-left,padBottom=2160-sh-top,
        filesVerified=False,renderSubmitted=False,resourceAvailabilityChecked=False)

class Approved4kOutputPlanStore(ProjectStore):
    def __init__(self,root,approval):
        checked(*approval);super().__init__(root)
        try:self._privacy()
        except ReadFault:self.close();raise
        self.approval=tuple(approval)
    def _privacy(self):
        if not _private(self._fd):raise ReadFault('4K_PLAN_ROOT_NOT_PRIVATE')
    def inspect(self,pid,rev,scope,rate):
        checked(pid,rev)
        if (pid,rev)!=self.approval:raise ReadFault('4K_PLAN_NOT_APPROVED')
        with self._lock:
            self._privacy()
            summary,_,_,project=self._read(pid,include_project=True)
            if summary['revision']!=rev:raise ReadFault('REVISION_MISMATCH')
            return plan(project,summary,scope,rate)
