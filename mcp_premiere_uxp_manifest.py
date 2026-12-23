"""Exact owner-staged Premiere UXP metadata; no archive or entrypoint execution."""
import premiere_uxp_manifest as native
from mcp_read_store import ReadFault
from mcp_staged_data_read import ApprovedStagedReadStore


class ApprovedPremiereUXPManifestStore(ApprovedStagedReadStore):
    prefix='PREMIERE_UXP_MANIFEST'
    suffix='.uxp-manifest.json'
    max_bytes=native.MAX_BYTES

    def get_approved_premiere_uxp_manifest(self,approval_id):
        data=self._approved_bytes(approval_id)
        try:return native.assess(data)
        except ValueError:raise ReadFault('PREMIERE_UXP_MANIFEST_UNSUPPORTED') from None
