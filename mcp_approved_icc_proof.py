"""Read-only native ColorSync proof report; no image, profile or path return."""
import hashlib
import os
from pathlib import Path
import tempfile
import zlib

import color_proof
from mcp_approved_render import _copy_bytes, _private
from mcp_approved_video_import import DIGEST, _fingerprint
from mcp_range_plan_store import _ordinary, _signature, _source_metadata, _technical_fields
from mcp_read_store import ProjectStore, READ_FLAGS, REVISION, ReadFault, _id

MAX_BYTES=2*1024**2


def _validate_pixels(chunks,width,height):
    """Bound IDAT's inflated scanlines even for the native sRGB identity route."""
    compressed=b''.join(c[8:-4] for c in chunks[1:] if c[4:8]==b'IDAT')
    stride=3*width+1
    size=stride*height
    try:
        decoder=zlib.decompressobj()
        samples=decoder.decompress(compressed,size+1)
    except zlib.error:
        raise ReadFault('ICC_PROOF_INVALID_PIXELS') from None
    if (len(samples)!=size or decoder.unused_data or decoder.unconsumed_tail or not decoder.eof
        or any(f>4 for f in samples[::stride])):
        raise ReadFault('ICC_PROOF_INVALID_PIXELS')


class ApprovedIccProofStore(ProjectStore):
    def __init__(self,root,approval):
        pid,aid,revision,digest=approval
        _id(pid);_id(aid)
        if (not isinstance(revision,str) or not REVISION.fullmatch(revision)
            or not isinstance(digest,str) or not DIGEST.fullmatch(digest)):
            raise ReadFault('INVALID_ICC_PROOF_APPROVAL')
        super().__init__(root,pin_media=True)
        try:self._privacy()
        except ReadFault:
            self.close()
            raise
        self.approval=approval
        self.used=False

    def _privacy(self):
        if not _private(self._fd) or not _private(self._media_fd):
            raise ReadFault('ICC_PROOF_ROOT_NOT_PRIVATE')

    def _stage(self,asset,digest,staged):
        aid=asset['id']
        row=_source_metadata(self._media_fd,aid)
        kind,_,has_audio,width,height=_technical_fields(row)
        if (_technical_fields(asset)!=_technical_fields(row) or kind!='image' or has_audio
            or not (1<=width<=640 and 1<=height<=360) or row.get('filename')!=aid+'.png'):
            raise ReadFault('ICC_PROOF_SOURCE_UNSUPPORTED')
        fd=self._media_fd
        name=aid+'.png'
        before=os.stat(name,dir_fd=fd,follow_symlinks=False)
        if not _ordinary(before) or before.st_uid!=os.geteuid() or before.st_size>MAX_BYTES:
            raise ReadFault('ICC_PROOF_SOURCE_UNAVAILABLE')
        with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as source,staged.open('xb') as copy:
            if _signature(os.fstat(source.fileno()))!=_signature(before):
                raise ReadFault('ICC_PROOF_SOURCE_CHANGED')
            _copy_bytes(source,copy,before.st_size,MAX_BYTES)
            if _signature(os.fstat(source.fileno()))!=_signature(before):
                raise ReadFault('ICC_PROOF_SOURCE_CHANGED')
        if (_signature(os.stat(name,dir_fd=fd,follow_symlinks=False))!=_signature(before)
            or _source_metadata(fd,aid)!=row):
            raise ReadFault('ICC_PROOF_SOURCE_CHANGED')
        if _fingerprint(staged)!=digest:
            raise ReadFault('ICC_PROOF_DIGEST_MISMATCH')
        return row

    def get_approved_still_icc_proof(self,project_id,expected_revision):
        pid,aid,revision,digest=self.approval
        if (project_id,expected_revision)!=(pid,revision):raise ReadFault('ICC_PROOF_NOT_APPROVED')
        with self._lock:
            if self.used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._privacy()
            summary,_,_,project=self._read(pid,include_project=True)
            if summary['revision']!=revision:raise ReadFault('REVISION_MISMATCH')
            assets=project.get('assets')
            if not isinstance(assets,list) or len(assets)>500:raise ReadFault('ICC_PROOF_SOURCE_SCOPE')
            rows=[asset for asset in assets if isinstance(asset,dict) and asset.get('id')==aid]
            if len(rows)!=1:raise ReadFault('ICC_PROOF_SOURCE_SCOPE')
            self.used=True
            try:
                with tempfile.TemporaryDirectory(prefix='cut-mcp-icc-proof-',dir='/tmp') as temporary:
                    path=Path(temporary)/'approved.png'
                    row=self._stage(rows[0],digest,path)
                    known,width,height,chunks=color_proof.source(row,path)
                    if (width,height)!=(row['width'],row['height']):
                        raise ReadFault('ICC_PROOF_SOURCE_UNSUPPORTED')
                    _validate_pixels(chunks,width,height)
                    proof=color_proof.render(row,path)
                    embed,out_width,out_height,proof_chunks=color_proof.inspect(proof,trusted_srgb=True)
                    srgb=color_proof.profile_bytes(color_proof.PROFILES['sRGB'])
                    if not srgb or embed!=srgb or (width,height)!=(out_width,out_height):
                        raise ReadFault('ICC_PROOF_DESTINATION_UNVERIFIED')
                    _validate_pixels(proof_chunks,width,height)
                    self._privacy()
                    if self._read(pid)[0]['revision']!=revision:
                        raise ReadFault('REVISION_MISMATCH')
            except color_proof.ProofError as exc:
                faults={'untagged':'ICC_PROOF_PROFILE_MISSING','unverified':'ICC_PROOF_PROFILE_UNVERIFIED',
                        'busy':'ICC_PROOF_BUSY','signal':'ICC_PROOF_CONFLICTING_SIGNAL','mode':'ICC_PROOF_SOURCE_UNSUPPORTED'}
                raise ReadFault(faults.get(str(exc),'ICC_PROOF_UNAVAILABLE')) from None
            except ReadFault:raise
            except (OSError,ValueError,TypeError,KeyError):
                raise ReadFault('ICC_PROOF_UNAVAILABLE') from None
            return {'kind':'approved_still_icc_proof','sourceProfile':known,'destinationProfile':'sRGB',
                    'width':width,'height':height,'bitDepth':8,'nativeIntent':'identity' if known=='sRGB' else 'relative_colorimetric',
                    'proofSha256':hashlib.sha256(proof).hexdigest()}
