"""Read geometry for a single approved native built-in pressure stroke. No media reads."""
import json,subprocess
from pathlib import Path
from typing import Annotated,Literal
from typing_extensions import NotRequired, TypedDict
from pydantic import Field, TypeAdapter
from brush_strokes import normalize
from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip
from mcp_approved_render import _private
from mcp_command_catalog import NODE
from mcp_read_store import REVISION,ProjectStore,ReadFault,_id

Id=Annotated[str,Field(strict=True,pattern=r'^[A-Za-z0-9_-]{1,64}$')]
Rev=Annotated[str,Field(strict=True,pattern=r'^sha256:[a-f0-9]{64}$')]
Number=Annotated[int,Field(strict=True,ge=1,le=100)]
Float=Annotated[float,Field(strict=True,allow_inf_nan=False)]
class BrushArguments(TypedDict):
    project_id:Id
    clip_id:Id
    track_id:Id
    stroke_number:Number
    expected_revision:Rev
class BrushGeometry(TypedDict):
    pointCount:int
    dabCount:int
    spacingPx:Float
    minRadiusPx:Float
    maxRadiusPx:Float
    boundsPx:Annotated[list[Float],Field(min_length=4,max_length=4)]
    minPressure:Float
    maxPressure:Float
    widthPx:Float
    curve:Literal['soft','linear','firm','custom']
    curvePoints:NotRequired[Annotated[list[Annotated[int,Field(strict=True,ge=0,le=100)]],Field(min_length=3,max_length=3)]]
    hardness:Float
    texture:Literal['smooth','grain']
    spacing:Float
    truncated:bool
class BrushResult(TypedDict):
    kind:Literal['approved_native_brush_pressure_geometry']
    projectId:Id
    clipId:Id
    trackId:Id
    strokeNumber:Number
    revision:Rev
    geometry:BrushGeometry
    filesVerified:Literal[False]

def checked(pid,cid,tid,num,rev):
    _id(pid);_id(cid);_id(tid)
    if type(num) is not int or not 1<=num<=100 or type(rev) is not str or not REVISION.fullmatch(rev):raise ReadFault('INVALID_BRUSH_PRESSURE_APPROVAL')

def geometry(store,pid,cid,tid,num,rev):
    summary,_,_,project=store._read(pid,include_project=True)
    if summary['revision']!=rev:raise ReadFault('REVISION_MISMATCH')
    req=dict(projectId=pid,clipId=cid,trackId=tid,expectedRevision=rev)
    state,error=_checked_clip(project,req,set(req))
    if error:raise ReadFault(error['error']['code'])
    saved,revision,clip,track,clips,assets=state
    editable={k:v for k,v in clip.items() if k!='brushDocument'}
    if ordinary_visual_error(saved,editable,track,{cid:editable},assets,kinds=('image',)) or track.get('muted') or len(clips)!=1 or len(assets)!=1:
        raise ReadFault('BRUSH_PRESSURE_ONLY_ORDINARY_ARTWORK')
    try:doc=normalize(clip.get('brushDocument'),assets[clip['assetId']])
    except (ValueError,KeyError,TypeError):raise ReadFault('BRUSH_PRESSURE_DOCUMENT_INVALID') from None
    if num>len(doc['strokes']):raise ReadFault('BRUSH_PRESSURE_STROKE_UNAVAILABLE')
    s=doc['strokes'][num-1]
    if s['erase'] or not s.get('tip') or 'bitmap' in s['tip']:raise ReadFault('BRUSH_PRESSURE_STROKE_UNSUPPORTED')
    # geometry only: no brush color, paths, pixels or document labels leave Python.
    s={'width':s['width'],'points':s['points'],'tip':s['tip']}
    try:
        proc=subprocess.run([NODE,str(Path(__file__).resolve().parent/'native'/'brush-pressure.cjs')],input=json.dumps(s).encode(),
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=5,check=True,env={'LANG':'en_US.UTF-8','PATH':'/usr/bin:/bin'})
        if not 0<len(proc.stdout)<=8192:raise ValueError()
        result=TypeAdapter(BrushGeometry).validate_python(json.loads(proc.stdout))
        if result['curve']!=s['tip']['curve'] or result.get('curvePoints')!=s['tip'].get('curvePoints'):raise ValueError()
        return result
    except (ValueError,OSError,subprocess.SubprocessError):raise ReadFault('BRUSH_PRESSURE_GEOMETRY_UNAVAILABLE') from None

class ApprovedBrushPressureStore(ProjectStore):
    def __init__(self,root,approval):
        pid,cid,tid,num,rev=approval
        try:num=int(num)
        except (ValueError,TypeError):raise ReadFault('INVALID_BRUSH_PRESSURE_APPROVAL') from None
        checked(pid,cid,tid,num,rev)
        super().__init__(root)
        try:self._privacy()
        except ReadFault:
            self.close();raise
        self.approval=(pid,cid,tid,num,rev)
    def _privacy(self):
        if not _private(self._fd):raise ReadFault('BRUSH_PRESSURE_ROOT_NOT_PRIVATE')
    def inspect(self,pid,cid,tid,num,rev):
        checked(pid,cid,tid,num,rev)
        if (pid,cid,tid,num,rev)!=self.approval:raise ReadFault('BRUSH_PRESSURE_NOT_APPROVED')
        with self._lock:
            self._privacy()
            return dict(kind='approved_native_brush_pressure_geometry',projectId=pid,clipId=cid,trackId=tid,strokeNumber=num,
                revision=rev,geometry=geometry(self,pid,cid,tid,num,rev),filesVerified=False)
