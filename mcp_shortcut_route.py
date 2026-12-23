"""UI-05: predict actual global key routing for supplied default profile context."""
import json
from pathlib import Path
import subprocess
from typing import Annotated,Literal
from typing_extensions import TypedDict
from pydantic import Field,TypeAdapter,ValidationError,ConfigDict
from mcp_read_store import ReadFault
Bool=Annotated[bool,Field(strict=True)]
Key=Annotated[str,Field(strict=True,pattern=r'^(?:[a-zA-Z0-9]|Space|ArrowLeft|ArrowRight|Delete|Backspace|Enter|Escape|Tab|Process|F[1-9]|F1[0-2])$')]
class KeyEvent(TypedDict):
    __pydantic_config__=ConfigDict(extra='forbid')
    key:Key
    metaKey:Bool
    ctrlKey:Bool
    altKey:Bool
    shiftKey:Bool
    isComposing:Bool
    repeat:Bool
    defaultPrevented:Bool
    keyCode:Literal[0,229]
class KeyContext(TypedDict):
    __pydantic_config__=ConfigDict(extra='forbid')
    textEntry:Bool
    dialogOpen:Bool
    nativeSpace:Bool
    nativeArrows:Bool
    selected:Bool
class ShortcutRouteArguments(TypedDict):
    event:KeyEvent
    context:KeyContext
class ShortcutRouteResult(TypedDict):
    action:Literal['save','undo','redo','play','reverse','stop','forward','previous','next','split','remove']|None
    preventDefault:Bool
    invoke:Bool
    profile:Literal['defaults']
    readsLiveSettings:Literal[False]
    executesCommands:Literal[False]
ADAPTER=Path(__file__).resolve().parent/'native'/'shortcut-route.cjs'
def preview_native_shortcut_route(event,context):
    try:
        args=TypeAdapter(ShortcutRouteArguments).validate_python({'event':event,'context':context})
        if type(event['keyCode']) is not int:raise ValueError()
        proc=subprocess.run(['/opt/homebrew/bin/node',str(ADAPTER)],input=json.dumps(args).encode(),
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=5,check=True,env={'PATH':'/usr/bin:/bin','LANG':'en_US.UTF-8'})
        if not 0<len(proc.stdout)<=4096:raise ValueError()
        result=TypeAdapter(ShortcutRouteResult).validate_python(json.loads(proc.stdout)|{
            'profile':'defaults','readsLiveSettings':False,'executesCommands':False})
        if result['preventDefault']!=(result['action'] is not None) or result['invoke'] and not result['preventDefault']:raise ValueError()
        return result
    except (ValueError,ValidationError,OSError,subprocess.SubprocessError):
        raise ReadFault('NATIVE_SHORTCUT_ROUTE_UNAVAILABLE_OR_INVALID') from None
