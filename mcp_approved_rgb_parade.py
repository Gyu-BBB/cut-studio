"""Native 8-bit RGB parade density for one exact private composite."""
from math import floor

from mcp_approved_histogram import ApprovedOpaqueFrameAnalysisStore, COLS, ROWS
from mcp_approved_luma_scope import LEVELS, _smoothed_samples

PARADE_COLUMNS=58


def _rgb_parade(image):
    counts=[[[0]*LEVELS for _ in range(PARADE_COLUMNS)] for _ in range(3)]
    for x,channels in _smoothed_samples(image,'RGB_PARADE'):
        column=x*PARADE_COLUMNS//COLS
        for c,value in enumerate(channels):
            counts[c][column][floor(value*(LEVELS-1)/255+.5)]+=1
    return [[[(level,count) for level,count in enumerate(column) if count] for column in parade]
            for parade in counts]


class ApprovedRgbParadeStore(ApprovedOpaqueFrameAnalysisStore):
    fault_prefix='RGB_PARADE'

    def get_approved_rgb_parade(self,project_id,timeline_frame,expected_revision):
        return self._analyze(project_id,timeline_frame,expected_revision)

    def _measure(self,image,frame):
        red,green,blue=_rgb_parade(image)
        return {'kind':'approved_frame_rgb_parade','timelineFrame':frame,'fps':30,
                'sampleWidth':COLS,'sampleHeight':ROWS,'columnsPerChannel':PARADE_COLUMNS,'levelCount':LEVELS,
                'redColumns':red,'greenColumns':green,'blueColumns':blue,
                'basis':'native_opaque_sdr_composite_8bit'}
