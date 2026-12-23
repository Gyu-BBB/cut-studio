"""UI-02/03: bounded user-interface locale metadata from the shared native dictionary."""
import json
from pathlib import Path
import subprocess
from typing import Annotated,Literal
from typing_extensions import TypedDict
from pydantic import Field,TypeAdapter,ValidationError
from mcp_read_store import ReadFault

Language=Literal['ko','en']
LabelId=Literal['language','newProject','openProject','saveProject','media','programMonitor',
    'properties','timeline','undo','redo','split','remove','text','importedMedia','projectName','projectActions']
class LocaleArguments(TypedDict):
    language: Language
class LocaleLabel(TypedDict):
    id: LabelId
    label: Annotated[str,Field(strict=True,min_length=1,max_length=100)]
class LocaleCatalog(TypedDict):
    defaultLanguage: Literal['ko']
    supportedLanguages: list[Language]
    persistence: Literal['browser_local_storage_if_available']
    language: Language
    locale: Literal['ko-KR','en-US']
    labels: Annotated[list[LocaleLabel],Field(min_length=16,max_length=16)]
    readsLivePreferences: Literal[False]
    changesPreferences: Literal[False]

ADAPTER=Path(__file__).resolve().parent/'native'/'locale-catalog.cjs'

def get_native_locale(language):
    try:
        args=TypeAdapter(LocaleArguments).validate_python({'language':language})
        proc=subprocess.run(['/opt/homebrew/bin/node',str(ADAPTER),args['language']],stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,timeout=5,check=True,env={'LANG':'en_US.UTF-8','PATH':'/usr/bin:/bin'})
        if not 0<len(proc.stdout)<=8192:raise ValueError()
        result=TypeAdapter(LocaleCatalog).validate_python(json.loads(proc.stdout)|{
            'readsLivePreferences':False,'changesPreferences':False})
        if result['language']!=language or result['locale']!=('ko-KR' if language=='ko' else 'en-US') or result['supportedLanguages']!=['ko','en'] or len({row['id'] for row in result['labels']})!=16:
            raise ValueError()
        return result
    except (ValueError,UnicodeError,ValidationError,OSError,subprocess.SubprocessError):
        raise ReadFault('NATIVE_LOCALE_UNAVAILABLE_OR_INVALID') from None
