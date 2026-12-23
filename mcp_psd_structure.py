"""Exact owner-staged tiny PSD layer-header assessment (no pixel decoding)."""
import struct
import psd_report
from psd_io import HEADER
from mcp_read_store import ReadFault
from mcp_staged_data_read import ApprovedStagedReadStore

MAX_BYTES=64*1024
MAX_LAYERS=16


def assess(data):
    try:
        if not HEADER.size+8<len(data)<=MAX_BYTES:raise ValueError()
        sig,version,reserved,channels,h,w,depth,mode=HEADER.unpack_from(data)
        if ((sig,version,reserved,depth,mode)!=(b'8BPS',1,bytes(6),8,3)
                or channels not in (3,4) or not 1<=w<=256 or not 1<=h<=256
                or data[HEADER.size:HEADER.size+8]!=bytes(8)):
            raise ValueError()
        # Restrict to primary tiny RGB8 without color-mode or resource sections.
        # The native parser checks header records and skips payloads; no render.
        r=psd_report.inspect(data,MAX_LAYERS)
        i=r['structureInventory']
        if (i['scope'] not in ('primary_checked','partial') or i['counts'] is None
                or not 0<=i['layersChecked']==r['layerCount']<=MAX_LAYERS
                or any(issue['code'] in ('invalid_header','structure','alternate_layers') for issue in r['issues'])
                or r['omitted']):
            raise ValueError()
        return {'kind':'psd_structure_assessment','scope':i['scope'],'layersChecked':i['layersChecked'],
                'counts':i['counts'],'editableImportBlocked':bool(psd_report.blocked(r)),
                'compositePotentiallyAvailable':r['canFlatten'],
                'projectWritten':False,'externalDereferenceAttempted':False,'adobeHostVerified':False}
    except (ValueError,struct.error,TypeError,OverflowError):
        raise ReadFault('PSD_STRUCTURE_UNSUPPORTED') from None


class ApprovedPsdStructureStore(ApprovedStagedReadStore):
    prefix='PSD_STRUCTURE'
    suffix='.psd'
    max_bytes=MAX_BYTES

    def get_approved_psd_structure(self,approval_id):
        return assess(self._approved_bytes(approval_id))
