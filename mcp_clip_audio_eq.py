"""Exact native 3-band per-clip EQ through approved local project copies."""
import audio_fx
from mcp_read_store import ReadFault
from mcp_clip_audio_effect import ApprovedAudioEffectCopyPublisher, NativeClipAudioEffectStore, bounded_numbers

RANGES={'frequency':(30,16000),'q':(.2,10),'gain':(-18,18)}


def reviewed(setting):
    if (type(setting) is not dict or setting.keys()!={'enabled','bands'} or type(setting['enabled']) is not bool
            or type(setting['bands']) is not list or len(setting['bands'])!=3):
        raise ReadFault('INVALID_CLIP_AUDIO_EQ_ARGUMENTS')
    for band in setting['bands']:
        if type(band) is not dict or band.keys()!=RANGES.keys():
            raise ReadFault('INVALID_CLIP_AUDIO_EQ_ARGUMENTS')
        bounded_numbers(band,RANGES,'INVALID_CLIP_AUDIO_EQ_ARGUMENTS')
    return audio_fx.normalize({'eq':setting})['eq']


class ClipAudioEqStore(NativeClipAudioEffectStore):
    effect='eq'
    kind='clip_audio_eq'
    error='CLIP_AUDIO_EQ'
    result_label='Eq'
    reviewed=staticmethod(reviewed)
    preview_clip_audio_eq=NativeClipAudioEffectStore._preview_effect


class ApprovedClipAudioEqStore(ApprovedAudioEffectCopyPublisher,ClipAudioEqStore):
    apply_approved_clip_audio_eq_copy=ApprovedAudioEffectCopyPublisher._apply_effect_copy
