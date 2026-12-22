"""Native 8-bit spatial luminance envelope for one exact private composite."""
from math import floor

from mcp_approved_histogram import (ApprovedOpaqueFrameAnalysisStore, COLS, HEIGHT,
                                    ROWS, WIDTH, _read_opaque_rgba)

LEVELS=64


def _kernel(output,source):
    for i in range(output):
        coordinate=(i+.5)*source/output-.5
        lower=floor(coordinate)
        # Both source dimensions are larger than the sampling raster.
        yield lower,coordinate-lower


def _smoothed_samples(image,fault_prefix):
    raw=_read_opaque_rgba(image,fault_prefix)
    xs=list(_kernel(COLS,WIDTH))
    ys=list(_kernel(ROWS,HEIGHT))
    for y,dy in ys:
        row0=y*WIDTH*4
        row1=row0+WIDTH*4
        for column,(x,dx) in enumerate(xs):
            a=row0+x*4
            b=row1+x*4
            channels=[]
            for c in range(3):
                top=raw[a+c]*(1-dx)+raw[a+c+4]*dx
                bottom=raw[b+c]*(1-dx)+raw[b+c+4]*dx
                channels.append(floor(top*(1-dy)+bottom*dy+.5))
            yield column,channels


def _luma_waveform(image):
    columns=[[0]*LEVELS for _ in range(COLS)]
    histogram=[0]*256
    for column,(r,g,blue) in _smoothed_samples(image,'LUMA_SCOPE'):
        # Same display-referred nonlinear Rec.709 Y' convention and
        # half-up binning as the native Canvas scope (not encoded YUV).
        luma=floor(.2126*r+.7152*g+.0722*blue+.5)
        histogram[luma]+=1
        columns[column][floor(luma*(LEVELS-1)/255+.5)]+=1
    def percentage_at(target):
        subtotal=0
        for i,count in enumerate(histogram):
            subtotal+=count
            if subtotal>=target:return floor(i/255*100+.5)
    return [[(level,count) for level,count in enumerate(column) if count] for column in columns],[
        percentage_at(COLS*ROWS//100),percentage_at(COLS*ROWS*99//100)]


class ApprovedLumaScopeStore(ApprovedOpaqueFrameAnalysisStore):
    fault_prefix='LUMA_SCOPE'

    def get_approved_luma_waveform(self,project_id,timeline_frame,expected_revision):
        return self._analyze(project_id,timeline_frame,expected_revision)

    def _measure(self,image,frame):
        columns,percentiles=_luma_waveform(image)
        return {'kind':'approved_frame_luma_waveform','timelineFrame':frame,'fps':30,
                'sampleWidth':COLS,'sampleHeight':ROWS,'levelCount':LEVELS,
                'p1Percent':percentiles[0],'p99Percent':percentiles[1],
                'waveformColumns':columns,'basis':'native_opaque_sdr_composite_rec709_display'}
