"""PRJ-02: event-latched native unsaved-change warning preview."""
import json
from pathlib import Path
import subprocess
from typing import Annotated,Literal
from typing_extensions import TypedDict
from pydantic import TypeAdapter,Field,ValidationError
from mcp_read_store import ReadFault
Bool=Annotated[bool,Field(strict=True)]
Event=Literal['edit','undo_applied','redo_applied','new_project_created','save_current_success',
 'open_success','save_failed','save_stale','change_cancelled','change_confirmed','reload_requested']
Events=Annotated[list[Event],Field(min_length=1,max_length=32)]

class DirtyGuardArguments(TypedDict):
    events:Events
class DirtyGuardStep(TypedDict):
    event:Event
    dirty:Bool
    warning:Bool
    mayProceed:Bool|None
class DirtyGuardResult(TypedDict):
    kind:Literal['native_dirty_guard_preview']
    initialDirty:Literal[False]
    steps:Annotated[list[DirtyGuardStep],Field(min_length=1,max_length=32)]
    readsLiveState:Literal[False]
    changesProjects:Literal[False]
ADAPTER=Path(__file__).resolve().parent/'native'/'dirty-guard.cjs'
def preview_dirty_guard(events):
    try:
        args=TypeAdapter(DirtyGuardArguments).validate_python({'events':events})
        proc=subprocess.run(['/opt/homebrew/bin/node',str(ADAPTER)],input=json.dumps(args['events']).encode(),
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=5,check=True,env={'LANG':'en_US.UTF-8','PATH':'/usr/bin:/bin'})
        if not 0<len(proc.stdout)<=16384:raise ValueError()
        result=TypeAdapter(DirtyGuardResult).validate_python({'kind':'native_dirty_guard_preview',
           'initialDirty':False,'steps':json.loads(proc.stdout),'readsLiveState':False,'changesProjects':False})
        if [r['event'] for r in result['steps']]!=events:raise ValueError()
        return result
    except (ValueError,ValidationError,OSError,subprocess.SubprocessError):
        raise ReadFault('NATIVE_DIRTY_GUARD_UNAVAILABLE_OR_INVALID') from None
