"""Exact operator-approved staged timing projection, no media or project writes."""
from mcp_read_store import ReadFault
from mcp_staged_data_read import ApprovedStagedReadStore
from premiere_native_preflight import MAX_SOURCE
from premiere_native_timing import project_timing


class ApprovedPremiereTimingStore(ApprovedStagedReadStore):
    prefix='PREMIERE_NATIVE_TIMING'
    suffix='.prproj'
    max_bytes=MAX_SOURCE

    def get_approved_premiere_native_timing(self,approval_id):
        raw=self._approved_bytes(approval_id)
        try:return project_timing(raw)
        except (ValueError,TypeError,KeyError,UnicodeError,RecursionError):
            raise ReadFault('PREMIERE_NATIVE_TIMING_INVALID_OR_UNSUPPORTED') from None
