"""Static native transition discovery; never resolve a project or media path."""
from typing import Literal, TypedDict

from edit_preflight import _FPS
from transitions import KINDS, MATCH, SPATIAL, _MAX_DURATION

# Browser parity is verified by qa/test_mcp_transition_catalog_browser.cjs.
_WIPES=(('wipeLeft','왼쪽에서 와이프','Wipe from left'),('wipeRight','오른쪽에서 와이프','Wipe from right'),
        ('wipeUp','아래에서 위로 와이프','Wipe upward'),('wipeDown','위에서 아래로 와이프','Wipe downward'))
_DIRECTIONS=(('Left','왼쪽에서','from left'),('Right','오른쪽에서','from right'),
             ('Up','아래에서 위로','upward'),('Down','위에서 아래로','downward'))
_GROUPS=(
    ('wipe','와이프','Wipe',_WIPES),
    ('push','밀기','Push',tuple(('push'+d,k+' 푸시','Push '+e) for d,k,e in _DIRECTIONS)),
    ('slide','슬라이드','Slide',tuple(('slide'+d,k+' 슬라이드','Slide '+e) for d,k,e in _DIRECTIONS)),
    ('dip','색으로 전환','Dip to color',(('dipBlack','검정으로 전환','Dip to black'),('dipWhite','흰색으로 전환','Dip to white'))),
    ('match','모션','Motion',(('matchMove','모션 연결','Motion match'),)),
    ('dissolve','디졸브','Dissolve',(('dissolve','교차 디졸브','Cross dissolve'),)),
)


class Labels(TypedDict):
    ko: str
    en: str


class TransitionEntry(TypedDict):
    kind: str
    label: Labels
    supportsTransparentMov: bool
    supportsTransparentPngSequence: bool
    requiresIsolatedOverlap: bool
    requiresLandmarkOffset: bool
    minSeconds: float
    maxSeconds: float


class TransitionGroup(TypedDict):
    family: str
    label: Labels
    transitions: list[TransitionEntry]


class TimelineRate(TypedDict):
    fps: int
    minFrames: int
    maxOverlapFrames: int
    minMotionMatchFrames: int
    maxMotionMatchFrames: int


class PictureFades(TypedDict):
    doesNotChangeAudioFades: Literal[True]
    fromField: Literal['fadeIn']
    toField: Literal['fadeOut']
    storedUnit: Literal['seconds']
    zeroDisables: Literal[True]
    maxEachClipFraction: float
    applyingOverlapClearsIncomingFadeIn: Literal[True]


class TransitionCatalog(TypedDict):
    schemaVersion: Literal[1]
    catalogOnly: Literal[True]
    nativeTimeline: Literal['integer_cfr']
    requiresExistingSameTrackOverlap: Literal[True]
    changesAudio: Literal[False]
    timelineRates: list[TimelineRate]
    groups: list[TransitionGroup]
    pictureFades: PictureFades


def transition_catalog()->TransitionCatalog:
    return {'schemaVersion':1,'catalogOnly':True,'nativeTimeline':'integer_cfr',
            'requiresExistingSameTrackOverlap':True,'changesAudio':False,
            'timelineRates':[{'fps':fps,'minFrames':1,'maxOverlapFrames':fps*_MAX_DURATION,
                              'minMotionMatchFrames':(fps+3)//4,'maxMotionMatchFrames':2*fps}
                             for fps in sorted(_FPS)],
            'groups':[{'family':family,'label':{'ko':ko,'en':en},
                       'transitions':[{'kind':kind,'label':{'ko':label_ko,'en':label_en},
                                       'supportsTransparentMov':kind.startswith('wipe'),
                                       'supportsTransparentPngSequence':kind.startswith('wipe'),
                                       'requiresIsolatedOverlap':kind in SPATIAL or kind==MATCH,
                                       'requiresLandmarkOffset':kind==MATCH,
                                       'minSeconds':.25 if kind==MATCH else .016,
                                       'maxSeconds':2 if kind==MATCH else _MAX_DURATION}
                                      for kind,label_ko,label_en in rows if kind in KINDS]}
                      for family,ko,en,rows in _GROUPS],
            'pictureFades':{'doesNotChangeAudioFades':True,'fromField':'fadeIn','toField':'fadeOut','storedUnit':'seconds',
                            'zeroDisables':True,'maxEachClipFraction':.5,'applyingOverlapClearsIncomingFadeIn':True}}
