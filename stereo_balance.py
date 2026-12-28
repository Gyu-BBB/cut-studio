"""Internal, non-project stereo balance contract.

Balance attenuates the opposite channel only; it is not constant-power
mono panning, a downmix or crossfeed. A caller must first prove a 48 kHz
two-channel stereo graph. No persistence or render entry point is enabled.
"""
from dataclasses import dataclass

ERROR='INVALID_STEREO_BALANCE'
MIN_PERCENT=-100
MAX_PERCENT=100


@dataclass(frozen=True)
class Balance:
    percent:int
    left_percent:int
    right_percent:int

    @property
    def left(self):
        return self.left_percent/100

    @property
    def right(self):
        return self.right_percent/100


def plan(percent):
    """Strict integer control; never clamp or silently map invalid input."""
    if type(percent) is not int or not MIN_PERCENT<=percent<=MAX_PERCENT:
        raise ValueError(ERROR)
    return Balance(percent,100-max(percent,0),100+min(percent,0))


def _coefficient(value):
    # Format exact integer hundredths without binary float formatting.
    return '{}.{:02}'.format(*divmod(value,100))


def filter_suffix(percent,*,channels,layout,sample_rate):
    """Append after a verified normalized stereo path, before mixing/stems.

    The declaration is mandatory but does not itself inspect a media stream.
    A neutral value emits no filter, preserving the existing native path.
    """
    if (type(channels) is not int or channels!=2 or type(layout) is not str
            or layout!='stereo' or type(sample_rate) is not int or sample_rate!=48000):
        raise ValueError(ERROR)
    b=plan(percent)
    if not b.percent:
        return ''
    return (',pan=stereo|c0='+_coefficient(b.left_percent)+'*c0|c1='
            +_coefficient(b.right_percent)+'*c1')
