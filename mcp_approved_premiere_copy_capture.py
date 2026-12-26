"""XCH-15 fixed synthetic Save-As copy before-edit metadata checkpoint only."""
import base64
import binascii
import json
from mcp_read_store import ReadFault
from mcp_staged_data_read import ApprovedStagedReadStore
from premiere_host_capture import INITIAL,strict_evidence

SCHEMA='cut-studio-premiere-copy-before-edit-pair-v1'
MAX_CAPTURE=64*1024
MAX_PAIR=192*1024
ERROR='PREMIERE_COPY_CAPTURE_INVALID_OR_UNSUPPORTED'
FIELDS=('originalBeforeBase64','copyBeforeEditBase64')
def _unique(pairs):
    out={}
    for key,value in pairs:
        if key in out:raise ValueError()
        out[key]=value
    return out

def check_pair(raw):
    """Only the existing independently defined synthetic oracle decides match.

    A valid but different picture-cut declaration yields blocked metadata,
    not acceptance. A malformed/unsupported declaration is a fixed refusal.
    No actual host file identity, media, or assignment is inspected.
    """
    try:
        if type(raw) is not bytes or not 0<len(raw)<=MAX_PAIR:raise ValueError()
        row=json.loads(raw.decode('utf8'),object_pairs_hook=_unique)
        if type(row) is not dict or set(row)!={'schema',*FIELDS} or row['schema']!=SCHEMA:raise ValueError()
        checks=[]
        for key in FIELDS:
            val=row[key]
            if type(val) is not str or not 0<len(val)<=4*((MAX_CAPTURE+2)//3):raise ValueError()
            body=base64.b64decode(val,validate=True)
            if not 0<len(body)<=MAX_CAPTURE or base64.b64encode(body).decode('ascii')!=val:raise ValueError()
            text=body.decode('utf8')
            checks.append(strict_evidence(text,INITIAL))
        return {'kind':'approved_premiere_copy_capture_preflight',
                'originalBeforeMetadataMatches':checks[0],'copyBeforeEditMetadataMatches':checks[1],
                'fixedCaptureMetadataMatches':all(checks),
                'manualIdentityCheckStillRequired':True,'hostRunIndependentlyVerified':False,
                'copyFileIdentityVerified':False,'nativeProjectFormatImplemented':False,
                'editAuthorized':False,'editApplied':False,'mediaRead':False,'pathsReturned':False}
    except (ValueError,TypeError,UnicodeError,RecursionError,binascii.Error):
        raise ReadFault(ERROR) from None

class ApprovedPremiereCopyCaptureStore(ApprovedStagedReadStore):
    prefix='PREMIERE_COPY_CAPTURE'
    suffix='.json'
    max_bytes=MAX_PAIR

    def get_approved_premiere_copy_capture_preflight(self,approval_id):
        return check_pair(self._approved_bytes(approval_id))
