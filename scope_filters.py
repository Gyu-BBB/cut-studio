"""One ordered effect stack rendered on a full-canvas RGBA picture.

The clip renderer applies the same effects to a single clip.  Track and master stacks apply them
to a finished picture on the programme clock.  ``app`` is the live server view, which owns the
filter builders of the built-in effects and the registry of the feature effects.

A canvas has one fixed size for the whole programme, so an effect that only depends on the pixel
position uses a plate that is calculated once.  The result is within one 8-bit level of the clip
version, and a long programme stays affordable.
"""
from __future__ import annotations
from types import SimpleNamespace
import color_curves
import highlight_glow
import lens_warp
import mosaic_effect
import noise_grain
import photo_filters
import sampled_blur
import sdr_grade
from native_project_effects import BINARY_THRESHOLD, MIRROR_EFFECTS, RGB_ROUTE, VIGNETTE

# Estimated seconds per million pixels with the two filter threads of the renderer.
SECONDS={'gaussianBlur':.03,'posterize':.005,'sharpen':.9,'chromaKey':.23,'directionalBlur':.8,'radialBlur':1.7,
         'spinBlur':4.7,sdr_grade.TYPE:.015,color_curves.TYPE:.015,mosaic_effect.TYPE:.01,highlight_glow.TYPE:.6,
         lens_warp.TYPE:.03,'photoGray':.01,'photoEmboss':2.3,VIGNETTE:.01,BINARY_THRESHOLD:.2,
         RGB_ROUTE:.005,'mirrorHorizontal':.005,'mirrorVertical':.005}
DENOISE_SECONDS,MOVING_GRAIN_SECONDS,GRAIN_SECONDS=7,.3,.01
OTHER_SECONDS=.3
LUMA=(.2126,.7152,.0722)


def active(effect,app):
    """False for an effect that is switched off or cannot change a pixel."""
    kind=effect['type']
    if not effect['enabled']:return False
    checks={'gaussianBlur':lambda f:bool(f['x'] or f['y']),'sharpen':lambda f:bool(f['amount']),
            'directionalBlur':sampled_blur.active,'radialBlur':sampled_blur.active,'spinBlur':sampled_blur.active,
            sdr_grade.TYPE:sdr_grade.active,color_curves.TYPE:color_curves.active,highlight_glow.TYPE:highlight_glow.active,
            lens_warp.TYPE:lens_warp.active,noise_grain.TYPE:noise_grain.active,
            VIGNETTE:app.vignette_active,RGB_ROUTE:app.rgb_route_active}
    return bool(checks[kind](effect)) if kind in checks else True


def temporal(effect,app):
    """True when a frame of the result depends on other frames, so none may be left out."""
    spec=app.FEATURES.effects.get(effect['type'])
    return spec is not None and spec.temporal


def seconds(effect,app):
    """Estimated processing time of one effect per million pixels."""
    if not active(effect,app):return 0
    if effect['type']==noise_grain.TYPE:
        return DENOISE_SECONDS if effect['noiseReduction'] else MOVING_GRAIN_SECONDS if noise_grain.animated(effect) else GRAIN_SECONDS
    return SECONDS.get(effect['type'],OTHER_SECONDS)


def _plate(stage,pixels,expression,label):
    """One calculated frame.  Every frame of the picture reuses it."""
    return f'color=c=black:s={stage.width}x{stage.height}:r={stage.fps},trim=end_frame=1,format={pixels},geq={expression}[{label}]'


def _colour_blend(label,plate,mode,tag):
    """Blend the colour planes with a plate and keep the alpha plane of the picture."""
    modes=':'.join(f'c{plane}_mode={mode}' for plane in range(3))
    return [f'[{label}]format=gbrap[{tag}_planes]',f'[{tag}_planes][{plate}]blend={modes}:c3_mode=normal[{tag}_done]'],f'{tag}_done'


def _vignette(effect,label,tag,stage):
    gain=f"1-{effect['vignetteStrength']}/200*(pow((2*X+1-W)/W,2)+pow((2*Y+1-H)/H,2))"
    channels=':'.join(f"{plane}='floor(255*({gain})+0.5)'" for plane in 'rgb')
    sections,done=_colour_blend(label,f'{tag}_gain','multiply',tag)
    return [_plate(stage,'gbrap',channels+":a='255'",f'{tag}_gain'),*sections],done


def _lens(effect,label,tag,stage):
    x,y,outside=lens_warp.coordinates(effect)
    # A coordinate that does not exist in the picture is painted with the clear fill colour.
    return [_plate(stage,'gray16le',f"lum='if({outside},65535,{x})'",f'{tag}_x'),
            _plate(stage,'gray16le',f"lum='if({outside},65535,{y})'",f'{tag}_y'),
            f'[{label}]format=gbrap[{tag}_planes]',
            f'[{tag}_planes][{tag}_x][{tag}_y]remap=fill=black@0[{tag}_done]'],f'{tag}_done'


def _grain(effect,label,tag,stage):
    """Texture without noise reduction: one brightness offset for the three colours."""
    amount=noise_grain.texture(effect,fps=stage.fps)
    offset=f"lum='floor(128.5+{amount})'"
    if noise_grain.animated(effect):
        plate=f'color=c=black:s={stage.width}x{stage.height}:r={stage.fps}:d={stage.duration:.6f},format=gray,geq={offset}[{tag}_grey]'
    else:plate=_plate(stage,'gray',offset,f'{tag}_grey')
    sections,done=_colour_blend(label,f'{tag}_grain','grainmerge',tag)
    return [plate,f'[{tag}_grey]format=gbrap[{tag}_grain]',*sections],done


def _threshold(effect,label,tag,app):
    return [f'[{label}]format=rgba,split[{tag}_work][{tag}_keep]',f'[{tag}_keep]alphaextract[{tag}_alpha]',
            f'[{tag}_work]{app.binary_threshold_filter(effect)},format=rgba[{tag}_rgb]',
            f'[{tag}_rgb][{tag}_alpha]alphamerge[{tag}_done]'],f'{tag}_done'


def _sections(effect,label,tag,stage,app):
    """``(graph sections, label)`` of an effect that needs more than one chain, else None."""
    kind=effect['type']
    if kind==mosaic_effect.TYPE:return mosaic_effect.filters(label,tag,effect,stage.width,stage.height)
    if kind==highlight_glow.TYPE:return highlight_glow.filters(label,tag,effect,stage.width,stage.height)
    if kind==VIGNETTE:return _vignette(effect,label,tag,stage)
    if kind==BINARY_THRESHOLD:return _threshold(effect,label,tag,app)
    if kind==lens_warp.TYPE:return _lens(effect,label,tag,stage)
    if kind==noise_grain.TYPE and not effect['noiseReduction']:return _grain(effect,label,tag,stage)
    return None


def _chain(effect,stage,app,cubes):
    """Filters of an effect that fits into one chain."""
    kind=effect['type']
    if kind in MIRROR_EFFECTS:return [MIRROR_EFFECTS[kind]]
    if kind==RGB_ROUTE:return [app.rgb_route_filter(effect)]
    if kind=='gaussianBlur':return [f"gblur=sigma={effect['x']:.6f}:sigmaV={effect['y']:.6f}:steps=3"]
    if kind=='posterize':
        levels=effect['levels']-1
        return ['lutrgb='+':'.join(f"{plane}='floor(val/255*{levels}+0.5)*255/{levels}'" for plane in 'rgb')]
    if kind=='sharpen':return [app.sharpen_filter(effect)]
    if kind=='chromaKey':return [app.chroma_key_filter(effect)]
    if kind=='photoGray':
        return ['colorchannelmixer='+':'.join(f'{out}{plane}={part}' for out in 'rgb' for plane,part in zip('rgb',LUMA))]
    if kind in photo_filters.KINDS:return photo_filters.filters(kind)
    if kind==noise_grain.TYPE:return noise_grain.filters(effect,fps=stage.fps,start=0)
    if kind in (sdr_grade.TYPE,color_curves.TYPE):
        source=sdr_grade if kind==sdr_grade.TYPE else color_curves
        folder=stage.temp/f'{stage.tag}-{kind}';folder.mkdir(exist_ok=True)
        cube=source.get_cube(effect,folder,cubes.setdefault(kind,{}))
        return [f'lut3d=file={stage.localpath(cube)}:interp=trilinear','format=rgba']
    return sampled_blur.plan(effect,stage.width,stage.height).filters


def apply(effects,label,stage,app):
    """Append the active effects in order to ``stage.graph`` and return the label of the result.

    ``stage`` has the members of a feature effect stage; its ``tag`` must be unique in the graph.
    """
    chain=[f'[{label}]format=rgba'];cubes={}
    for number,effect in enumerate(effects):
        if not active(effect,app):continue
        tag=f'{stage.tag}_{number}'
        if effect['type'] in app.FEATURES.effects:
            chain=app.FEATURES.apply_effect(chain,effect,SimpleNamespace(**{**vars(stage),'tag':tag}))
            continue
        parts=_sections(effect,f'{tag}_before',tag,stage,app)
        if parts is None:
            chain+=_chain(effect,stage,app,cubes)
            continue
        stage.graph.append(','.join(chain)+f'[{tag}_before]')
        stage.graph.extend(parts[0])
        chain=[f'[{parts[1]}]format=rgba']
    result=f'{stage.tag}_stack'
    stage.graph.append(','.join(chain)+f'[{result}]')
    return result
