"""Exact native offline clip low-level noise reduction through approved project copies."""
import audio_fx
from mcp_clip_audio_effect import ApprovedAudioEffectCopyPublisher, NativeClipAudioEffectStore, bounded_numbers
from mcp_read_store import ReadFault

RANGES={'threshold':(-55,-20),'depth':(3,24)}
ERROR='INVALID_CLIP_NOISE_REDUCTION_ARGUMENTS'


def reviewed(setting):
    if (type(setting) is not dict or setting.keys()!=RANGES.keys()|{'enabled'} or
            type(setting['enabled']) is not bool):
        raise ReadFault(ERROR)
    bounded_numbers(setting,RANGES,ERROR)
    return audio_fx.normalize({'noiseReduction':setting})['noiseReduction']


class ClipNoiseReductionStore(NativeClipAudioEffectStore):
    effect='noiseReduction'
    kind='clip_noise_reduction'
    error='CLIP_NOISE_REDUCTION'
    result_label='NoiseReduction'
    reviewed=staticmethod(reviewed)
    preview_clip_noise_reduction=NativeClipAudioEffectStore._preview_effect


class ApprovedClipNoiseReductionStore(ApprovedAudioEffectCopyPublisher,ClipNoiseReductionStore):
    apply_approved_clip_noise_reduction_copy=ApprovedAudioEffectCopyPublisher._apply_effect_copy
