"""Read-only workspace plan using the actual native panel-sizing arithmetic."""
import json
from pathlib import Path
import subprocess
from typing import Annotated, Literal
from typing_extensions import TypedDict
from pydantic import ConfigDict, Field, TypeAdapter, ValidationError
from mcp_read_store import ReadFault

Preset=Literal['edit','color','audio','graphics','custom']
Size=Annotated[int,Field(strict=True,ge=0,le=3072)]
Geometry=Annotated[int,Field(strict=True,ge=1,le=8192)]
Bool=Annotated[bool,Field(strict=True)]


class WorkspacePreferences(TypedDict):
    __pydantic_config__=ConfigDict(extra="forbid")
    flipped:Bool
    media:Size|None
    properties:Size|None
    timeline:Size|None


class WorkspacePlanArguments(TypedDict):
    preset:Preset
    custom:WorkspacePreferences|None
    viewport_width:Geometry
    viewport_height:Geometry
    deck_width:Geometry
    workspace_height:Geometry


class Columns(TypedDict):
    media:int
    properties:int
    center:int


class Rows(TypedDict):
    timeline:int
    upperMinimum:int


class WorkspacePlan(TypedDict):
    preset:Preset
    preferences:WorkspacePreferences
    columns:Bool
    rows:Bool
    flipped:Bool
    columnOverrides:Columns|None
    rowOverrides:Rows|None
    declaredGeometryOnly:Literal[True]
    changesEditorState:Literal[False]


ADAPTER=Path(__file__).resolve().parent/'native'/'workspace-plan.cjs'


def workspace_plan(**kwargs):
    try:
        a=TypeAdapter(WorkspacePlanArguments).validate_python(kwargs)
        if (a['custom'] is None)!=(a['preset']!='custom'):raise ValueError()
        if a['custom'] is not None and set(kwargs['custom'])!=set(WorkspacePreferences.__required_keys__):
            raise ValueError()
        proc=subprocess.run(['/opt/homebrew/bin/node',str(ADAPTER)],input=json.dumps(a).encode(),
                            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=5,check=True,
                            env={'LANG':'en_US.UTF-8','PATH':'/usr/bin:/bin'})
        if not 0<len(proc.stdout)<=4096:raise ValueError()
        return TypeAdapter(WorkspacePlan).validate_python(json.loads(proc.stdout)|{
            'declaredGeometryOnly':True,'changesEditorState':False})
    except (ValueError,TypeError,ValidationError,OSError,subprocess.SubprocessError):
        raise ReadFault('INVALID_OR_UNAVAILABLE_WORKSPACE_PLAN') from None
