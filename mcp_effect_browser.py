"""UI-08: native built-in effect panel query and declared-favorites filter."""
import json
from pathlib import Path
import subprocess
from typing import Annotated, Literal
from typing_extensions import TypedDict
from pydantic import Field, TypeAdapter, ValidationError
from mcp_read_store import ReadFault
Language=Literal['ko','en']
Query=Annotated[str,Field(strict=True,max_length=96)]
ExactBoolean=Annotated[bool,Field(strict=True)]

Effect=Literal['photoGray','photoEmboss','privacyMosaic','highlightGlow','gaussianBlur','noiseGrain',
    'lensWarp','rgbCurves','sdrGrade','directionalBlur','binaryThreshold','rgbChannelRoute',
    'mirrorHorizontal','mirrorVertical','spinBlur','radialBlur','posterize','sharpen','chromaKey']
Favorites=Annotated[list[Effect],Field(max_length=19)]


class EffectBrowserArguments(TypedDict):
    language: Language
    query: Query
    declared_favorites: Favorites
    favorites_only: ExactBoolean


class EffectBrowserRow(TypedDict):
    type: Effect
    label: Annotated[str,Field(strict=True,min_length=1,max_length=100)]
    favorite: ExactBoolean


class EffectBrowserResult(TypedDict):
    kind: Literal['native_effect_browser_search']
    language: Language
    declaredFavoritesOnly: Literal[True]
    readsLivePreferences: Literal[False]
    appliesEffects: Literal[False]
    results: Annotated[list[EffectBrowserRow],Field(max_length=19)]


ADAPTER=Path(__file__).resolve().parent/'native'/'effect-browser-search.cjs'
NODE='/opt/homebrew/bin/node'


def search_native_effects(language,query,declared_favorites,favorites_only):
    try:
        args=TypeAdapter(EffectBrowserArguments).validate_python({
            'language':language,'query':query,'declared_favorites':declared_favorites,'favorites_only':favorites_only})
        if len(set(declared_favorites))!=len(declared_favorites) or len(query.encode('utf-16-le'))>192:
            raise ValueError()
        proc=subprocess.run([NODE,str(ADAPTER)],input=json.dumps(args,ensure_ascii=False).encode(),
                            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=5,check=True,
                            env={'LANG':'en_US.UTF-8','PATH':'/usr/bin:/bin'})
        if not 0<len(proc.stdout)<=16384:raise ValueError()
        rows=json.loads(proc.stdout)
        result=TypeAdapter(EffectBrowserResult).validate_python({
            'kind':'native_effect_browser_search','language':language,'declaredFavoritesOnly':True,
            'readsLivePreferences':False,'appliesEffects':False,'results':rows})
        if len({row['type'] for row in rows})!=len(rows) or any(
           row['favorite']!=(row['type'] in declared_favorites) or favorites_only and not row['favorite'] for row in rows):
            raise ValueError()
        return result
    except (ValueError,UnicodeError,ValidationError,OSError,subprocess.SubprocessError):
        raise ReadFault('NATIVE_EFFECT_SEARCH_UNAVAILABLE_OR_INVALID') from None
