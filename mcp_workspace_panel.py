"""UI-04: one explicit built-in workspace preset resize projection."""
import json
from pathlib import Path
import subprocess
from typing import Annotated,Literal
from typing_extensions import TypedDict
from pydantic import Field, TypeAdapter, ValidationError
from mcp_read_store import ReadFault
from mcp_command_catalog import NODE

Preset=Literal['color','audio','graphics']
Panel=Literal['media','properties','timeline']
Dimension=Annotated[int,Field(strict=True,ge=1,le=4096)]
Delta=Annotated[int,Field(strict=True,ge=-4096,le=4096)]
class ResizeArguments(TypedDict):
    viewport_width:Dimension
    viewport_height:Dimension
    deck_width:Dimension
    workspace_height:Dimension
    preset:Preset
    panel:Panel
    delta:Delta
class Size(TypedDict):
    min:Dimension
    max:Dimension
    value:Dimension
class Layout(TypedDict):
    media:Size|None
    properties:Size|None
    timeline:Size|None
class ResizeResult(TypedDict):
    kind:Literal['native_workspace_resize_preview']
    preset:Preset
    panel:Panel
    flipped:bool
    visible:bool
    direction:Literal[-1,1]
    before:Layout
    after:Layout
    readsLiveSettings:Literal[False]
    writesSettings:Literal[False]

def inspect_workspace_resize(viewport_width,viewport_height,deck_width,workspace_height,preset,panel,delta):
    try:
        args=TypeAdapter(ResizeArguments).validate_python(dict(viewport_width=viewport_width,viewport_height=viewport_height,
            deck_width=deck_width,workspace_height=workspace_height,preset=preset,panel=panel,delta=delta))
        if deck_width>viewport_width or workspace_height>viewport_height:raise ValueError()
        proc=subprocess.run([NODE,str(Path(__file__).resolve().parent/'native'/'workspace-panel.cjs')],input=json.dumps(args).encode(),
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=5,check=True,env={'LANG':'en_US.UTF-8','PATH':'/usr/bin:/bin'})
        if not 0<len(proc.stdout)<=8192:raise ValueError()
        return TypeAdapter(ResizeResult).validate_python(json.loads(proc.stdout))
    except (ValueError,ValidationError,OSError,subprocess.SubprocessError):
        raise ReadFault('WORKSPACE_RESIZE_UNAVAILABLE_OR_INVALID') from None
