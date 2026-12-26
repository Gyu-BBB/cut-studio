"""Owner-approved elementary MLT declared-clock summary, no source access."""
import hashlib
import json
import mlt_elementary_import as native
from mcp_read_store import ReadFault
from mcp_staged_data_read import ApprovedStagedReadStore


def assess(raw):
    # The same strict native parser supplies all timing arithmetic. Only
    # explicit XML declarations are used: no source probe, lookup or project.
    d=native.parse(raw)
    cut_frames=sum(c['endFrameExclusive']-c['startFrame'] for c in d['cuts'])
    plan=json.dumps(d,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')
    return {
        'kind':'mlt_elementary_declared_clock_plan',
        'profile':native.PROFILE,'planSha256':hashlib.sha256(plan).hexdigest(),
        'width':d['width'],'height':d['height'],'fps':d['fps'],
        'sourceCount':len(d['sources']),'declaredSources':d['sources'],
        'cutCount':len(d['cuts']),'cutFrames':cut_frames,
        'gapCount':d['gapCount'],'gapFrames':d['frames']-cut_frames,
        'totalFrames':d['frames'],'declarationsOnly':True,
        'originalPathsUsed':False,'sourceIdentityVerified':False,
        'selectedSourceClockVerified':False,'hostVerified':False,
        'renderParityVerified':False,'projectWritten':False,
    }


class ApprovedMltElementaryPlanStore(ApprovedStagedReadStore):
    prefix='MLT_ELEMENTARY_PLAN'
    suffix='.mlt'
    max_bytes=native.MAX_XML

    def get_approved_mlt_elementary_plan(self,approval_id):
        raw=self._approved_bytes(approval_id)
        try:return assess(raw)
        except (ValueError,TypeError,KeyError,ArithmeticError,RecursionError):
            raise ReadFault('MLT_ELEMENTARY_PLAN_UNSUPPORTED') from None
