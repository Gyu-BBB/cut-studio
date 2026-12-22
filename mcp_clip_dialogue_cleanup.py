"""Exact native de-esser and dehum settings through approved project copies."""
import audio_fx
from mcp_clip_audio_effect import ApprovedAudioEffectCopyPublisher, NativeClipAudioEffectStore, bounded_numbers
from mcp_read_store import ReadFault

RANGES={'frequency':(4500,9500),'threshold':(-36,-8),'depth':(1,15)}
ERROR='INVALID_CLIP_DIALOGUE_CLEANUP_ARGUMENTS'
GROUPS=('dehum','deesser')


def reviewed(setting):
    if type(setting) is not dict or setting.keys()!=set(GROUPS):
        raise ReadFault(ERROR)
    hum,ess=setting['dehum'],setting['deesser']
    if (type(hum) is not dict or hum.keys()!={'enabled','frequency'} or type(hum['enabled']) is not bool
        or type(hum['frequency']) is not int or hum['frequency'] not in (50,60)
        or type(ess) is not dict or ess.keys()!=RANGES.keys()|{'enabled'} or type(ess['enabled']) is not bool):
        raise ReadFault(ERROR)
    bounded_numbers(ess,RANGES,ERROR)
    native=audio_fx.normalize(setting)
    return {key:native[key] for key in GROUPS}


class ClipDialogueCleanupStore(NativeClipAudioEffectStore):
    kind='clip_dialogue_cleanup'
    error='CLIP_DIALOGUE_CLEANUP'
    result_label='DialogueCleanup'
    reviewed=staticmethod(reviewed)
    preview_clip_dialogue_cleanup=NativeClipAudioEffectStore._preview_effect

    def read_effect(self,fx):
        return {key:fx[key] for key in GROUPS}

    def write_effect(self,setting):
        return {key:setting[key] for key in GROUPS}


class ApprovedClipDialogueCleanupStore(ApprovedAudioEffectCopyPublisher,ClipDialogueCleanupStore):
    apply_approved_clip_dialogue_cleanup_copy=ApprovedAudioEffectCopyPublisher._apply_effect_copy
