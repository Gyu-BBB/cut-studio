"""Per-track edit switches that are saved with the project.

``editOff`` takes a track out of insert, overwrite, lift, extract, spacer and
paste.  ``insertTarget`` marks the track of its type that new source material
goes to.  Both only steer editing; they never change a picture or a sound.
"""


def flag(value,track,context):
    if type(value) is not bool:
        raise ValueError(f"‘{track['name']}’ 트랙의 편집 대상 설정이 올바르지 않아요.")
    return value


def register(registry):
    registry.track_field('editOff',flag)
    registry.track_field('insertTarget',flag)
