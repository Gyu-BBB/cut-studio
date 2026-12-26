"""Exact staged declared-clock reconciliation only, using the editor's parser."""
from mcp_read_store import ReadFault
from mcp_staged_data_read import ApprovedStagedReadStore
import premiere_declared_clock_plan as native


class ApprovedPremiereDeclaredPlanStore(ApprovedStagedReadStore):
    prefix='PREMIERE_DECLARED_PLAN'
    suffix='.json'
    max_bytes=native.MAX_REQUEST

    def get_approved_premiere_declared_plan(self,approval_id):
        raw=self._approved_bytes(approval_id)
        try:return native.preview_request(raw)
        except (ValueError,TypeError,KeyError,UnicodeError,RecursionError,ArithmeticError):
            raise ReadFault('PREMIERE_DECLARED_PLAN_UNSUPPORTED') from None
