"""UI-06: static shortcut search and proposed binding validation, no live settings."""
import json
from pathlib import Path
import subprocess
from typing import Annotated, Literal
from typing_extensions import TypedDict
from pydantic import ConfigDict, Field, TypeAdapter, ValidationError
from mcp_read_store import ReadFault
from mcp_command_catalog import Language, Query, ExactBoolean, NODE

Action=Literal['play','reverse','stop','forward','previous','next','split','remove','save','undo','redo','backspace']
Editable=Literal['play','reverse','stop','forward','previous','next','split','remove']
Key=Annotated[str,Field(strict=True,pattern=r'^(?:[a-z0-9]|space|arrowleft|arrowright|delete)$')]
ProposedKey=Annotated[str,Field(strict=True,pattern=r'^(?:[a-zA-Z0-9]|space|Space|ArrowLeft|ArrowRight|Delete|Backspace|Enter|Escape|Tab|F[1-9]|F1[0-2])$')]


class Profile(TypedDict):
    __pydantic_config__=ConfigDict(extra="forbid")
    play: Key
    reverse: Key
    stop: Key
    forward: Key
    previous: Key
    next: Key
    split: Key
    remove: Key


ProfileInput=Profile|Literal['defaults']


class ShortcutArguments(TypedDict):
    language: Language
    query: Query
    profile: ProfileInput
    action: Action
    proposed_key: ProposedKey
    has_modifiers: ExactBoolean


class ShortcutRow(TypedDict):
    action: Action
    display: Annotated[str,Field(strict=True,max_length=80)]
    editable: ExactBoolean
    label: Annotated[str,Field(strict=True,max_length=80)]


class ShortcutResult(TypedDict):
    kind: Literal['native_shortcut_profile_preview']
    language: Language
    rows: Annotated[list[ShortcutRow],Field(max_length=12)]
    reason: Literal['accepted','fixed','invalid','conflict','reserved']
    conflict: Editable|None
    projectedProfile: Profile|None
    readsLiveSettings: Literal[False]
    executesCommands: Literal[False]


def inspect_shortcut_profile(language,query,profile,action,proposed_key,has_modifiers):
    try:
        raw=dict(language=language,query=query,profile=profile,action=action,proposed_key=proposed_key,has_modifiers=has_modifiers)
        if isinstance(profile,dict) and set(profile)!=set(Profile.__required_keys__):raise ValueError()
        args=TypeAdapter(ShortcutArguments).validate_python(raw)
        if len(query.encode('utf-16-le'))>192:raise ValueError()
        adapter=Path(__file__).resolve().parent/'native'/'shortcut-profile.cjs'
        proc=subprocess.run([NODE,str(adapter)],input=json.dumps(args,ensure_ascii=False).encode(),stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL,timeout=5,check=True,env={'LANG':'en_US.UTF-8','PATH':'/usr/bin:/bin'})
        if not 0<len(proc.stdout)<=16384:raise ValueError()
        return TypeAdapter(ShortcutResult).validate_python(json.loads(proc.stdout))
    except (ValueError,UnicodeError,ValidationError,OSError,subprocess.SubprocessError):
        raise ReadFault('SHORTCUT_PROFILE_UNAVAILABLE_OR_INVALID') from None
