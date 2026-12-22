"""Inspect one approved installed native declarative effect manifest."""
import json
import os
import re
import stat

import effect_packages as native
from mcp_range_plan_store import _ordinary,_signature
from mcp_read_store import DIR_FLAGS,READ_FLAGS,ProjectStore,ReadFault,_unknown_constant

REGISTRY='effect-packages-v1.json'
MAX_BYTES=native.REGISTRY_CAP*native.LIMIT


class ApprovedEffectPackageManifestStore(ProjectStore):
    def __init__(self,root,approval):
        package,revision=approval
        try:native._id(package)
        except ValueError:raise ReadFault('INVALID_EFFECT_PACKAGE_SCOPE') from None
        if type(revision) is not str or not re.fullmatch(r'[0-9a-f]{64}',revision):
            raise ReadFault('INVALID_EFFECT_PACKAGE_SCOPE')
        self._registry_fd=None
        super().__init__(root)
        try:
            self._registry_fd=os.open(root,DIR_FLAGS)
            projects=os.stat('projects',dir_fd=self._registry_fd,follow_symlinks=False)
            pinned=os.fstat(self._fd)
            if (projects.st_dev,projects.st_ino)!=(pinned.st_dev,pinned.st_ino):
                raise ReadFault('EFFECT_PACKAGE_STORE_UNAVAILABLE')
            self._private()
        except (OSError,ReadFault):
            self.close()
            raise ReadFault('EFFECT_PACKAGE_STORE_UNAVAILABLE') from None
        self._approval=approval

    def _private(self):
        info=os.fstat(self._registry_fd)
        if info.st_uid!=os.geteuid() or info.st_mode&(stat.S_IRWXG|stat.S_IRWXO):
            raise ReadFault('EFFECT_PACKAGE_STORE_NOT_PRIVATE')

    def close(self):
        super().close()
        with self._lock:
            if self._registry_fd is not None:
                os.close(self._registry_fd);self._registry_fd=None

    def get_approved_effect_package_manifest(self,package_id,expected_revision):
        if (package_id,expected_revision)!=self._approval:raise ReadFault('EFFECT_PACKAGE_NOT_APPROVED')
        with self._lock:
            try:
                fd=self._registry_fd;self._private()
                with os.fdopen(os.open(REGISTRY,READ_FLAGS,dir_fd=fd),'rb') as f:
                    before=os.fstat(f.fileno())
                    if (not _ordinary(before) or before.st_size>MAX_BYTES or before.st_uid!=os.geteuid()
                        or before.st_mode&(stat.S_IWGRP|stat.S_IWOTH)):
                        raise ReadFault('EFFECT_PACKAGE_REGISTRY_UNAVAILABLE')
                    data=f.read(MAX_BYTES+1);after=os.fstat(f.fileno())
                if (len(data)!=before.st_size or _signature(before)!=_signature(after)
                    or _signature(os.stat(REGISTRY,dir_fd=fd,follow_symlinks=False))!=_signature(before)):
                    raise ReadFault('EFFECT_PACKAGE_REGISTRY_CHANGED_DURING_READ')
            except OSError:raise ReadFault('EFFECT_PACKAGE_REGISTRY_UNAVAILABLE') from None
        try:
            entries=json.loads(data.decode('utf-8'),object_pairs_hook=native._unique,parse_constant=_unknown_constant)
            if type(entries) is not dict or len(entries)>native.REGISTRY_CAP:raise ValueError()
            if package_id not in entries:raise ReadFault('EFFECT_PACKAGE_NOT_INSTALLED')
            item=entries[package_id]
            native._keys(item,{'manifest','enabled'})
            if type(item['enabled']) is not bool:raise ValueError()
            doc=native._verify(item['manifest'])
            if doc['id']!=package_id:raise ValueError()
        except ReadFault:
            raise
        except (ValueError,TypeError,RecursionError,OverflowError):
            raise ReadFault('EFFECT_PACKAGE_MANIFEST_UNSUPPORTED') from None
        if native._revision(doc)!=expected_revision:raise ReadFault('EFFECT_PACKAGE_REVISION_MISMATCH')
        return {'kind':'approved_native_effect_package_manifest','schemaVersion':1,
                'contract':doc['contract'],'release':doc.get('release'),'enabled':item['enabled'],
                'filters':[node['type'] for node in doc['filters']],
                'integerControls':[{'slot':i,**{k:c[k] for k in ('min','max','default')}}
                                    for i,c in enumerate(doc['controls'],1)],
                'builtinOnly':True,'signatureVerified':False,'executed':False}
