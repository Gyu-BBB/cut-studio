"""Pure native effect registry and open-preflight finding classification."""
import color_curves
import highlight_glow
import lens_warp
import mosaic_effect
import noise_grain
import photo_filters
import sdr_grade

MIRROR_EFFECTS={'mirrorHorizontal':'hflip','mirrorVertical':'vflip'}
RGB_ROUTE='rgbChannelRoute'
BINARY_THRESHOLD='binaryThreshold'
VIGNETTE='centeredVignette'
SUPPORTED_EFFECTS=frozenset({BINARY_THRESHOLD,RGB_ROUTE,VIGNETTE,'gaussianBlur','posterize',
    'sharpen','chromaKey','directionalBlur','radialBlur','spinBlur',sdr_grade.TYPE,
    mosaic_effect.TYPE,highlight_glow.TYPE,lens_warp.TYPE,noise_grain.TYPE,color_curves.TYPE}
    | photo_filters.KINDS | MIRROR_EFFECTS.keys())
# Filled by studio_features.load() with the effect types of the feature modules.
EXTRA_EFFECTS=set()


def effect_findings(clip,*,include_labels=False):
    """Preserve native finding order; optionally supply a UI-only raw label."""
    effects=clip.get('effects',[])
    if isinstance(effects,list):
        for fx in effects:
            name=fx.get('type') if isinstance(fx,dict) else None
            if not isinstance(name,str):
                code='malformed_effect_entry'
            elif name not in SUPPORTED_EFFECTS and name not in EXTRA_EFFECTS:
                code='unsupported_effect_type'
            else:
                continue
            label=(fx.get('name') or name) if include_labels and isinstance(fx,dict) else None
            yield code,label
    elif effects:
        yield 'malformed_effect_stack',None
    if clip.get('pluginId'):
        yield 'unavailable_plugin_reference',clip['pluginId'] if include_labels else None
