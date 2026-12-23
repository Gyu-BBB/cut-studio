"""One explicit owner-approved canonical synthetic fixed VST3 gain WAV copy."""
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from uuid import uuid4

import fixed_vst3_local as native
from mcp_approved_audio_import import pcm_layout
from mcp_approved_render import _private
from mcp_approved_video_import import _ApprovedStagedImportStore
from mcp_range_plan_store import _ordinary,_signature
from mcp_read_store import ProjectStore,READ_FLAGS,ReadFault,_pairs,_unknown_constant

ID=re.compile(r'[0-9a-f]{32}')
SHA=re.compile(r'[0-9a-f]{64}')
CAP=200000
META=16384


class ApprovedFixedVst3CopyStore(ProjectStore):
    def __init__(self,root,approval):
        aid,digest,prior,prior_digest=approval
        if not (ID.fullmatch(aid) and SHA.fullmatch(digest) and
                ((prior,prior_digest)==('-','-') or
                 ID.fullmatch(prior) and SHA.fullmatch(prior_digest) and aid!=prior)):
            raise ReadFault('INVALID_FIXED_VST3_APPROVAL')
        super().__init__(root,pin_media=True)
        try:self._privacy()
        except ReadFault:self.close();raise
        self._approval=approval;self._used=False

    def _privacy(self):
        if not all(_private(fd) for fd in (self._fd,self._media_fd)):
            raise ReadFault('FIXED_VST3_ROOT_NOT_PRIVATE')

    def _read_pinned(self,name,cap,witnesses):
        fd=self._media_fd
        before=os.stat(name,dir_fd=fd,follow_symlinks=False)
        if (not _ordinary(before) or before.st_uid!=os.geteuid()
            or stat.S_IMODE(before.st_mode)&0o022 or before.st_size>cap):
            raise ReadFault('FIXED_VST3_INPUT_INVALID')
        with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as src:
            if _signature(os.fstat(src.fileno()))!=_signature(before):
                raise ReadFault('FIXED_VST3_INPUT_CHANGED')
            raw=src.read(cap+1)
            if len(raw)!=before.st_size or _signature(os.fstat(src.fileno()))!=_signature(before):
                raise ReadFault('FIXED_VST3_INPUT_CHANGED')
        witnesses.append((name,before))
        return raw

    def _snapshot(self,aid,digest,stage,bits,witnesses):
        raw=self._read_pinned(aid+'.wav',CAP,witnesses)
        if native.sha(raw)!=digest:raise ReadFault('FIXED_VST3_DIGEST_MISMATCH')
        meta=json.loads(self._read_pinned(aid+'.json',META,witnesses).decode('utf-8'),
                        object_pairs_hook=_pairs,parse_constant=_unknown_constant)
        if (type(meta) is not dict or meta.get('id')!=aid or meta.get('filename')!=aid+'.wav'
            or meta.get('url')!='/media/'+aid or meta.get('type')!='audio'
            or meta.get('hasAudio') is not True or meta.get('duration')!=.5
            or meta.get('appleEqPcmSource')!={'bits':bits,'frames':native.FRAMES}
            or any(k in meta for k in ('previewFilename','previewUrl','proxyUrl','proxyFilename',
                                      'appleEq','appleHighpass','appleDynamics'))):
            raise ReadFault('FIXED_VST3_INPUT_INVALID')
        loc=stage/(aid+'.wav');loc.write_bytes(raw)
        if pcm_layout(loc)!=(native.FRAMES,2,bits):raise ReadFault('FIXED_VST3_INPUT_INVALID')
        return meta,loc

    def apply(self,source_id,previous_id):
        aid,digest,prior,prior_digest=self._approval
        if (source_id,previous_id)!=(aid,None if prior=='-' else prior):
            raise ReadFault('FIXED_VST3_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            try:
                self._privacy();native._require_enabled();native._checked_artifacts()
                witnesses=[]
                with tempfile.TemporaryDirectory(prefix='cut-mcp-fixed-vst3-') as folder:
                    stage=Path(folder)
                    source,src=self._snapshot(aid,digest,stage,16,witnesses)
                    previous=None if prior=='-' else self._snapshot(prior,prior_digest,stage,24,witnesses)
                    out=stage/'derived.wav'
                    recipe=native.derive(source,src,out,stage,previous=previous)
                    from server import store_media,write_json
                    new_id=uuid4().hex
                    asset=store_media(out,new_id,'Fixed VST3 gain.wav',media_dir=stage,
                                      source_ext='.wav',preview_timeout=8,private_wav_import=True)
                    if (asset.get('appleEqPcmSource')!={'frames':native.FRAMES,'bits':24}
                        or asset.get('nativeWavSamples')!=native.FRAMES or asset.get('duration')!=.5
                        or asset.get('type')!='audio' or asset.get('hasAudio') is not True):
                        raise ReadFault('FIXED_VST3_OUTPUT_INVALID')
                    item=stage/(new_id+'.json');doc=json.loads(item.read_text())
                    if doc.get('id')!=new_id or doc.get('filename')!=new_id+'.wav':
                        raise ReadFault('FIXED_VST3_OUTPUT_INVALID')
                    doc['fixedVst3Gain']=recipe
                    write_json(item,doc)
                    def verify():
                        native._require_enabled();native._checked_artifacts()
                        for name,before in witnesses:
                            if _signature(os.stat(name,dir_fd=self._media_fd,follow_symlinks=False))!=_signature(before):
                                raise ReadFault('FIXED_VST3_INPUT_CHANGED')
                    _ApprovedStagedImportStore._publish(self,new_id,((stage/(new_id+'.wav'),'.wav',CAP),
                                                                    (item,'.json',META)),check_inputs=verify)
                return {'id':new_id,'sourceId':aid,'frames':native.FRAMES,'channels':2,
                        'sampleRate':48000,'bitsPerSample':24,'strictSeatbeltRequired':True,
                        'stateVerified':True,'replay':previous is not None}
            except ReadFault:raise
            except (OSError,ValueError,TypeError,KeyError,OverflowError,RecursionError,UnicodeError):
                raise ReadFault('FIXED_VST3_PROOF_UNAVAILABLE') from None
