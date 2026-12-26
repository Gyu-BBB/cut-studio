"""Shared read boundary for data-only exact staged swatch/pattern inspection."""
import hashlib
import os
import stat

from mcp_approved_render import _private
from mcp_approved_video_import import DIGEST,TOKEN
from mcp_range_plan_store import _ordinary,_signature
from mcp_read_store import READ_FLAGS,ProjectStore,ReadFault


class ApprovedStagedReadStore(ProjectStore):
    """One private operator-staged file; consumers return typed redacted data."""

    prefix=None
    suffix=None
    max_bytes=0

    def __init__(self,root,approval,*,pin_package_output=False):
        token,digest=approval
        if type(token) is not str or not TOKEN.fullmatch(token) or type(digest) is not str or not DIGEST.fullmatch(digest):
            raise ReadFault(f'INVALID_{self.prefix}_APPROVAL')
        super().__init__(root,pin_media_import=True,pin_package_output=pin_package_output)
        try:self._privacy()
        except ReadFault:
            self.close()
            raise
        self._approval=approval

    def _privacy(self):
        if not _private(self._media_import_fd):
            raise ReadFault(f'{self.prefix}_ROOT_NOT_PRIVATE')

    def _approved_bytes(self,approval_id):
        token,digest=self._approval
        if approval_id!=token:raise ReadFault(f'{self.prefix}_NOT_APPROVED')
        with self._lock:
            self._privacy()
            try:
                fd=self._media_import_fd;name=token+self.suffix
                with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as f:
                    before=os.fstat(f.fileno())
                    if (not _ordinary(before) or before.st_size>self.max_bytes or before.st_uid!=os.geteuid()
                        or stat.S_IMODE(before.st_mode)&0o077):
                        raise ReadFault(f'{self.prefix}_SOURCE_UNAVAILABLE')
                    raw=f.read(self.max_bytes+1)
                    after=os.fstat(f.fileno())
                if (len(raw)!=before.st_size or _signature(before)!=_signature(after)
                    or _signature(os.stat(name,dir_fd=fd,follow_symlinks=False))!=_signature(before)):
                    raise ReadFault(f'{self.prefix}_SOURCE_CHANGED')
                if hashlib.sha256(raw).hexdigest()!=digest:raise ReadFault(f'{self.prefix}_DIGEST_MISMATCH')
                return raw
            except OSError:raise ReadFault(f'{self.prefix}_SOURCE_UNAVAILABLE') from None
