"""Loss guards for registered materialized audio copies, not plugin hosting."""
import json

APPLE_KEYS=('appleEq','appleHighpass','appleDynamics')
KEYS=('fixedVst3Gain',*APPLE_KEYS)
VST3_DEPEND='고정 VST3 사본의 원본 설정은 현재 맥의 프로젝트에서만 보존돼요.'
APPLE_DEPEND='Apple EQ·하이패스·컴프레서 사본의 원본 설정은 현재 맥의 프로젝트에서만 보존돼요. 일반 WAV 내보내기는 사용할 수 있어요.'

def dependency(assets):
    rows=[a for a in assets if isinstance(a,dict)]
    if any('fixedVst3Gain' in a for a in rows):return VST3_DEPEND
    if any(any(k in a for k in APPLE_KEYS) for a in rows):return APPLE_DEPEND
    return None

def reject_move(assets):
    error=dependency(assets)
    if error:raise ValueError(error)

def reject_relink(assets,mapping):
    # A replacement changes an asset ID, not the immutable recorded recipe.
    # Refuse either endpoint and malformed provenance (unknown endpoint).
    for asset in assets:
        if not isinstance(asset,dict):continue
        for key in KEYS:
            if key not in asset:continue
            value=asset[key]
            if (type(value) is not dict or type(value.get('sourceId')) is not str
                or asset.get('id') in mapping or value['sourceId'] in mapping):
                raise ValueError(VST3_DEPEND if key=='fixedVst3Gain' else APPLE_DEPEND)

def same_recipe(before,after):
    """Same-registry migration can keep exact recipes, never normalize them away."""
    try:
        recipe=lambda a:json.dumps({k:a[k] for k in KEYS if k in a},sort_keys=True,
                                  separators=(',',':'),allow_nan=False)
        return (recipe(before)==recipe(after) and
                (not any(k in before or k in after for k in KEYS) or before.get('id')==after.get('id')))
    except (TypeError,ValueError,RecursionError):return False
