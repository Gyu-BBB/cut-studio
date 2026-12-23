"""QA-04: inspect an exact operator-staged native v2 source-only archive."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import zipfile

from mcp_staged_data_read import ApprovedStagedReadStore
from mcp_read_store import ReadFault
import offline_source_package as package

ROOT=Path(__file__).resolve().parent
MAX_BYTES=8*1024**2


def _committed_tree_matches(root, manifest, files):
    """Compare against the app's own current committed, allowlisted source tree.

    No caller-provided revision/repository. The ZIP is never imported/executed.
    Git blob IDs are checked without reading arbitrary worktree files.
    """
    revision=package.run_git(root,'rev-parse','--verify','HEAD^{commit}').decode('ascii').strip()
    if manifest['revision']!=revision:
        return False
    wanted={package.MANIFEST,package.README}
    if files.get(package.README)!=package.TEXT:
        return False
    for row in package.run_git(root,'ls-tree','-rz',revision).split(b'\0'):
        if not row:continue
        meta,name_bytes=row.split(b'\t',1)
        name=name_bytes.decode('utf-8')
        if not package.safe_name(name) or name==package.README:continue
        mode,kind,ident=meta.decode('ascii').split()
        if kind!='blob' or mode not in ('100644','100755') or name not in files:
            return False
        if len(ident)==40:
            digest=hashlib.sha1(usedforsecurity=False)
        elif len(ident)==64:
            digest=hashlib.sha256()
        else:return False
        data=files[name]
        digest.update(f'blob {len(data)}\0'.encode('ascii'))
        digest.update(data)
        if digest.hexdigest()!=ident:
            return False
        wanted.add(name)
    # A source manifest is consistency metadata, not a publisher signature.
    return wanted==files.keys()


def _inspect(raw):
    try:
        with tempfile.TemporaryDirectory(prefix='cut-mcp-offline-source-') as td:
            snapshot=Path(td)/'source.zip'
            with snapshot.open('xb') as f:f.write(raw)
            manifest,files=package.checked(snapshot)
        if manifest['format']!=package.FORMAT:
            raise ReadFault('OFFLINE_SOURCE_V2_REQUIRED')
        if not _committed_tree_matches(ROOT,manifest,files):
            raise ReadFault('OFFLINE_SOURCE_COMMITTED_TREE_MISMATCH')
        if len(files)<=1:raise ValueError()
        adapters=sum(helper in files for helper in package.NATIVE_ADAPTERS.values())
        workers=len(package.NATIVE_SOURCES.intersection(files))
        return {'kind':'approved_offline_source_readiness','sourceFormat':2,
                'sourceFiles':len(files)-1,'fixedWorkerSources':workers,
                'nativeDataAdapters':adapters,'archiveIntegrityVerified':True,
                'currentCommittedTreeMatched':True,'publisherSignatureVerified':False,
                'bundledRuntime':False,'installed':False,'runtimeTested':False,
                'requiresPython310Plus':True,'requiresPreparedFFmpegFFprobe':True,
                'optionalNodeForDataAdapters':bool(adapters),
                'optionalCompilerForNativeImageWorker':True}
    except ReadFault:
        raise
    except subprocess.SubprocessError:
        raise ReadFault('OFFLINE_SOURCE_COMMITTED_TREE_UNAVAILABLE') from None
    except (ValueError,TypeError,KeyError,UnicodeError,OSError,RuntimeError,RecursionError,
            OverflowError,zipfile.BadZipFile):
        raise ReadFault('OFFLINE_SOURCE_INVALID_OR_UNAVAILABLE') from None


class ApprovedOfflineSourceStore(ApprovedStagedReadStore):
    prefix='OFFLINE_SOURCE'
    suffix='.zip'
    max_bytes=MAX_BYTES

    def get_approved_offline_source_readiness(self,approval_id):
        return _inspect(self._approved_bytes(approval_id))
