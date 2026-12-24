"""XCH-04 exact staged .prproj data inventory; no native import."""
from mcp_read_store import ReadFault
from mcp_staged_data_read import ApprovedStagedReadStore
from premiere_native_preflight import MAX_SOURCE, inspect


class ApprovedPremiereNativeStore(ApprovedStagedReadStore):
    prefix = 'PREMIERE_NATIVE_INVENTORY'
    suffix = '.prproj'
    max_bytes = MAX_SOURCE

    def get_approved_premiere_native_inventory(self, approval_id):
        raw = self._approved_bytes(approval_id)
        try:
            return inspect(raw)
        except (ValueError, TypeError, KeyError, UnicodeError, RecursionError):
            raise ReadFault('PREMIERE_NATIVE_INVENTORY_INVALID_OR_UNSUPPORTED') from None
