"""Exact owner-staged Photoshop UXP declarations, no execution."""
import photoshop_uxp_manifest as native
from mcp_read_store import ReadFault
from mcp_staged_data_read import ApprovedStagedReadStore

class ApprovedPhotoshopUXPManifestStore(ApprovedStagedReadStore):
    prefix='PHOTOSHOP_UXP_MANIFEST'
    suffix='.ps-uxp-manifest.json'
    max_bytes=native.MAX_BYTES

    def get_approved_photoshop_uxp_manifest(self,approval_id):
        data=self._approved_bytes(approval_id)
        try:return native.assess(data)
        except ValueError:raise ReadFault('PHOTOSHOP_UXP_MANIFEST_UNSUPPORTED') from None
