"""Explicit v2 owner-approved MLT declaration only, no native media access."""
import hashlib
import json

import mlt_elementary_import as native
from mcp_read_store import ReadFault
from mcp_staged_data_read import ApprovedStagedReadStore


def assess(raw):
    # This distinct opt-in never invokes preview, export, registry or probes.
    d=native.parse(raw,native.PROFILE_V2)
    n,den=native.profile_aspect(native.PROFILE_V2,d['width'],d['height'],d['fps'])
    cut_frames=sum(c['endFrameExclusive']-c['startFrame'] for c in d['cuts'])
    plan=json.dumps(d,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')
    return {
        'kind':'mlt_native_profile_declared_clock_plan',
        'profile':native.PROFILE_V2,'planSha256':hashlib.sha256(plan).hexdigest(),
        'width':d['width'],'height':d['height'],'fps':d['fps'],
        'declaredDisplayAspectNumerator':int(n),'declaredDisplayAspectDenominator':int(den),
        'declaredSquarePixels':True,'declaredProgressive':True,
        'sourceCount':len(d['sources']),'declaredSources':d['sources'],
        'cutCount':len(d['cuts']),'cutFrames':cut_frames,
        'gapCount':d['gapCount'],'gapFrames':d['frames']-cut_frames,
        'totalFrames':d['frames'],'declarationsOnly':True,
        'originalPathsUsed':False,'sourceIdentityVerified':False,
        'selectedSourceClockVerified':False,'hostVerified':False,
        'renderParityVerified':False,'projectWritten':False,
    }


class ApprovedMltNativeProfilePlanStore(ApprovedStagedReadStore):
    prefix='MLT_NATIVE_PROFILE_PLAN'
    suffix='.mlt'
    max_bytes=native.MAX_XML

    def get_approved_mlt_native_profile_plan(self,approval_id):
        raw=self._approved_bytes(approval_id)
        try:return assess(raw)
        except (ValueError,TypeError,KeyError,ArithmeticError,RecursionError):
            raise ReadFault('MLT_NATIVE_PROFILE_PLAN_UNSUPPORTED') from None
