"""Inspect only the simple Photoshop UXP v4/v5 manifest declarations.
Reference: https://developer.adobe.com/photoshop/uxp/2022/guides/uxp-guide/uxp-misc/manifest-v4/photoshop-manifest/
No loader, host/API support, installation or permission checks.
"""
from premiere_uxp_manifest import MAX_BYTES,_assess_host

ERROR='지원하는 Photoshop UXP v4/v5 매니페스트 JSON만 검사할 수 있어요. 플러그인은 실행하지 않아요.'

def assess(raw):
    try:return _assess_host(raw,'PS')
    except ValueError:raise ValueError(ERROR) from None
