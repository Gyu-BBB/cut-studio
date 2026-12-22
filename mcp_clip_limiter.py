"""Exact native offline clip limiter through approved project copies."""
import audio_fx
from mcp_clip_audio_effect import ApprovedAudioEffectCopyPublisher, NativeClipAudioEffectStore, bounded_numbers
from mcp_read_store import ReadFault

RANGES={'ceiling':(-18,0)}
ERROR='INVALID_CLIP_LIMITER_ARGUMENTS'


def reviewed(setting):
    if (type(setting) is not dict or setting.keys()!=RANGES.keys()|{'enabled'} or
            type(setting['enabled']) is not bool):
        raise ReadFault(ERROR)
    bounded_numbers(setting,RANGES,ERROR)
    return audio_fx.normalize({'limiter':setting})['limiter']


class ClipLimiterStore(NativeClipAudioEffectStore):
    effect='limiter'
    kind='clip_limiter'
    error='CLIP_LIMITER'
    result_label='Limiter'
    reviewed=staticmethod(reviewed)
    preview_clip_limiter=NativeClipAudioEffectStore._preview_effect


class ApprovedClipLimiterStore(ApprovedAudioEffectCopyPublisher,ClipLimiterStore):
    apply_approved_clip_limiter_copy=ApprovedAudioEffectCopyPublisher._apply_effect_copy
