"""Inspect exact staged native effect recipes, not plugin execution or isolation."""
import effect_packages as native
from mcp_staged_data_read import ApprovedStagedReadStore


class ApprovedEffectPackagePolicyStore(ApprovedStagedReadStore):
    prefix = 'EFFECT_PACKAGE_POLICY'
    suffix = '.cutfx.json'
    max_bytes = native.LIMIT

    def get_approved_effect_package_policy(self, approval_id):
        try:
            text = self._approved_bytes(approval_id).decode('utf-8')
        except UnicodeError:
            text = ''
        return native.permission_preflight(text)
