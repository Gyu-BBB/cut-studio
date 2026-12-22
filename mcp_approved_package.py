"""Private native v1 package of one explicitly approved registered MP4."""
import hashlib
import os
from pathlib import Path
import re
import stat
import tempfile
from uuid import uuid4
import zipfile

from mcp_read_store import REVISION, READ_FLAGS, ProjectStore, ReadFault, SUFFIX, _id
from mcp_range_plan_store import _ordinary, _signature, _source_metadata, _technical_fields
from mcp_approved_render import _copy_bytes, _private
import project_package

MAX_SOURCE = 24 * 1024**2
EXTS = {'.mp4'}
DIGEST = re.compile(r'[0-9a-f]{64}')


def _sha256(stream):
    digest=hashlib.sha256()
    for block in iter(lambda:stream.read(65536),b''):
        digest.update(block)
    return digest.hexdigest()


def _owned(info):
    return _ordinary(info) and info.st_uid == os.geteuid() and not info.st_mode & (stat.S_IWGRP | stat.S_IWOTH)


class ApprovedPackageStore(ProjectStore):
    def __init__(self, root, approval):
        project_id, revision, asset_id, digest = approval
        _id(project_id); _id(asset_id)
        if not REVISION.fullmatch(revision) or not DIGEST.fullmatch(digest):
            raise ReadFault('INVALID_PACKAGE_APPROVAL')
        super().__init__(root, pin_media=True, pin_package_output=True)
        try:
            self._privacy()
        except ReadFault:
            self.close()
            raise
        self._approval = approval
        self._used = False

    def _privacy(self):
        if not all(_private(fd) for fd in (self._fd, self._media_fd, self._package_output_fd)):
            raise ReadFault('PACKAGE_ROOT_NOT_PRIVATE')

    def apply_approved_project_package(self, project_id, expected_revision):
        approved_id, revision, asset_id, digest = self._approval
        if (project_id, expected_revision) != (approved_id, revision):
            raise ReadFault('PACKAGE_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._privacy()
            try:
                origin = project_id + SUFFIX
                before = os.stat(origin, dir_fd=self._fd, follow_symlinks=False)
                if not _owned(before):
                    raise ReadFault('PACKAGE_SOURCE_UNAVAILABLE')
                summary, _, _, doc = self._read(project_id, include_project=True)
                if summary['revision'] != revision:
                    raise ReadFault('REVISION_MISMATCH')
                with tempfile.TemporaryDirectory(prefix='cut-mcp-package-') as temp:
                    staged = Path(temp) / 'source.mp4'
                    snapshot = self._approved_media(doc, asset_id, digest, staged)
                    zfile = Path(temp) / 'archive.zip'
                    # Importing definitions does not run the HTTP server. Use isolated
                    # validation exclusively, with no application store/lookups.
                    from server import SUPPORTED_EFFECTS, validate
                    import title_typography
                    project_package.dependencies(doc,title_typography.DEFAULT_FONT,
                                                 title_typography.available_fonts(),SUPPORTED_EFFECTS)
                    if any(k in doc for k in ('stillWorkingColor','nestedTimeline','aafReferenceBinding','edlExchange')) or any(c.get('lutId') for c in doc['clips']):
                        raise ReadFault('PACKAGE_PROJECT_UNSUPPORTED')
                    normalized = validate(doc, isolated_assets={asset_id: (doc['assets'][0], staged)})
                    if {k:v for k,v in normalized.items() if k!='assets'} != {k:v for k,v in doc.items() if k!='assets'}:
                        raise ReadFault('PACKAGE_PROJECT_UNSUPPORTED')
                    project_package.export(zfile,normalized,lambda _:(snapshot,staged),EXTS)
                    project_package._check_directory(zfile)
                    with zipfile.ZipFile(zfile) as packed:
                        content = project_package._check(packed,EXTS)
                        if content['version']!=1 or packed.testzip() is not None:
                            raise ReadFault('PACKAGE_VERIFY_FAILED')
                        with packed.open('media/000.mp4') as src:
                            if _sha256(src)!=digest:
                                raise ReadFault('PACKAGE_VERIFY_FAILED')
                    self._publish(zfile, origin, before)
            except ReadFault:
                raise
            except (ValueError, TypeError, KeyError, OSError, zipfile.BadZipFile, RecursionError):
                raise ReadFault('PACKAGE_UNSUPPORTED_OR_UNAVAILABLE') from None
            return {'ok':True,'kind':'approved_native_project_package','projectId':project_id,
                    'revision':revision,'packageVersion':1,'originalCount':1,'published':True}

    def _approved_media(self, doc, asset_id, digest, staged):
        assets = doc.get('assets')
        if (not isinstance(assets,list) or len(assets)!=1 or not isinstance(assets[0],dict)
            or assets[0].get('id') != asset_id
            or not any(c.get('assetId')==asset_id for c in doc['clips'])):
            raise ReadFault('PACKAGE_PROJECT_UNSUPPORTED')
        fd = self._media_fd
        meta = os.stat(asset_id+'.json', dir_fd=fd, follow_symlinks=False)
        if not _owned(meta):
            raise ReadFault('PACKAGE_SOURCE_UNAVAILABLE')
        snapshot = _source_metadata(fd,asset_id)
        source = asset_id+'.mp4'
        if (snapshot.get('filename')!=source or snapshot.get('type')!='video'
            or any(snapshot.get(k) or assets[0].get(k) for k in ('nativeHdr10','colorConversion'))
            or _technical_fields(snapshot)!=_technical_fields(assets[0])):
            raise ReadFault('PACKAGE_SOURCE_UNAVAILABLE')
        before=os.stat(source,dir_fd=fd,follow_symlinks=False)
        if not _owned(before) or before.st_size>MAX_SOURCE:
            raise ReadFault('PACKAGE_SOURCE_UNAVAILABLE')
        with os.fdopen(os.open(source,READ_FLAGS,dir_fd=fd),'rb') as src:
            if _signature(os.fstat(src.fileno())) != _signature(before):
                raise ReadFault('PACKAGE_SOURCE_CHANGED')
            with staged.open('xb') as out:
                _copy_bytes(src,out,before.st_size,MAX_SOURCE)
            if _signature(os.fstat(src.fileno())) != _signature(before):
                raise ReadFault('PACKAGE_SOURCE_CHANGED')
        for name, old in ((source,before),(asset_id+'.json',meta)):
            if _signature(os.stat(name,dir_fd=fd,follow_symlinks=False)) != _signature(old):
                raise ReadFault('PACKAGE_SOURCE_CHANGED')
        with staged.open('rb') as src:
            if _sha256(src)!=digest:
                raise ReadFault('PACKAGE_SOURCE_DIGEST_MISMATCH')
        return snapshot

    def _publish(self, zfile, origin, before):
        fd=self._package_output_fd
        pending='.cutstudio-package-'+uuid4().hex+'.pending'
        used=False
        try:
            handle=os.open(pending,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
            used=True
            with os.fdopen(handle,'wb') as out, zfile.open('rb') as src:
                _copy_bytes(src,out,zfile.stat().st_size,MAX_SOURCE+project_package.MAX_PROJECT+65536)
                out.flush()
                os.fsync(out.fileno())
            self._privacy()
            if _signature(os.stat(origin,dir_fd=self._fd,follow_symlinks=False)) != _signature(before):
                raise ReadFault('REVISION_MISMATCH')
            os.link(pending, uuid4().hex+'.zip', src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
            self._used=True
        finally:
            if used:
                try:os.unlink(pending,dir_fd=fd)
                except OSError:pass
