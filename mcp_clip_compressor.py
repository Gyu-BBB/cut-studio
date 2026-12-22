"""Exact native offline clip compressor through approved project copies."""
import audio_fx
from mcp_clip_audio_effect import ApprovedAudioEffectCopyPublisher, NativeClipAudioEffectStore, bounded_numbers
from mcp_read_store import ReadFault

RANGES={'threshold':(-48,0),'ratio':(1,20),'attack':(1,100),'release':(20,1000)}
ERROR='INVALID_CLIP_COMPRESSOR_ARGUMENTS'


def reviewed(setting):
    if (type(setting) is not dict or setting.keys()!=RANGES.keys()|{'enabled'} or
            type(setting['enabled']) is not bool):
        raise ReadFault(ERROR)
    bounded_numbers(setting,RANGES,ERROR)
    return audio_fx.normalize({'compressor':setting})['compressor']


class ClipCompressorStore(NativeClipAudioEffectStore):
    effect='compressor'
    kind='clip_compressor'
    error='CLIP_COMPRESSOR'
    result_label='Compressor'
    reviewed=staticmethod(reviewed)
    preview_clip_compressor=NativeClipAudioEffectStore._preview_effect


class ApprovedClipCompressorStore(ApprovedAudioEffectCopyPublisher,ClipCompressorStore):
    apply_approved_clip_compressor_copy=ApprovedAudioEffectCopyPublisher._apply_effect_copy
