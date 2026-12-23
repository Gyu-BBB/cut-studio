"""UI-09: opt-in static native command search; never accesses the live editor."""
import json
from pathlib import Path
import subprocess
from typing import Annotated, Literal
from typing_extensions import TypedDict
from pydantic import Field, TypeAdapter, ValidationError
from mcp_read_store import ReadFault

Language=Literal['ko','en']
Query=Annotated[str,Field(strict=True,max_length=96)]
Control=Literal['project-save','project-open','project-new','playback-toggle','undo','redo','split-clip','export-format-open']
Controls=Annotated[list[Control],Field(max_length=8)]
ExactBoolean=Annotated[bool,Field(strict=True)]


class CommandSearchArguments(TypedDict):
    language: Language
    query: Query
    available_controls: Controls
    include_effects: ExactBoolean


class CommandRow(TypedDict):
    id: Annotated[str,Field(strict=True,pattern=r'^(control:[a-z-]+|effect:[A-Za-z]+)$',max_length=96)]
    label: Annotated[str,Field(strict=True,min_length=1,max_length=120)]


class CommandSearchResult(TypedDict):
    kind: Literal['native_static_command_search']
    language: Language
    declaredAvailabilityOnly: Literal[True]
    includesProjectMedia: Literal[False]
    executesCommands: Literal[False]
    results: Annotated[list[CommandRow],Field(max_length=40)]


NODE='/opt/homebrew/bin/node'
ADAPTER=Path(__file__).resolve().parent/'native'/'command-catalog.cjs'


def search_native_commands(language,query,available_controls,include_effects):
    try:
        args=TypeAdapter(CommandSearchArguments).validate_python({
            'language':language,'query':query,'available_controls':available_controls,'include_effects':include_effects})
        if len(set(available_controls))!=len(available_controls) or len(query.encode('utf-16-le'))>192:
            raise ValueError()
        proc=subprocess.run([NODE,str(ADAPTER)],input=json.dumps(args,ensure_ascii=False).encode(),
                            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=5,check=True,
                            env={'LANG':'en_US.UTF-8','PATH':'/usr/bin:/bin'})
        if not 0<len(proc.stdout)<=16384:raise ValueError()
        rows=json.loads(proc.stdout)
        result=TypeAdapter(CommandSearchResult).validate_python({
            'kind':'native_static_command_search','language':language,'declaredAvailabilityOnly':True,
            'includesProjectMedia':False,'executesCommands':False,'results':rows})
        if len({row['id'] for row in rows})!=len(rows):raise ValueError()
        if any(row['id'].startswith('control:') and row['id'][8:] not in available_controls or
               row['id'].startswith('effect:') and not include_effects for row in rows):raise ValueError()
        return result
    except (ValueError,UnicodeError,ValidationError,OSError,subprocess.SubprocessError):
        raise ReadFault('NATIVE_COMMAND_SEARCH_UNAVAILABLE_OR_INVALID') from None
