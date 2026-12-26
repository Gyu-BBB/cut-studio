"""One explicit owner-approved canonical synthetic selectable-step VST3 gain WAV copy."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import time
from uuid import uuid4

import fixed_vst3_parameter_local as native
from mcp_approved_audio_import import pcm_layout
from mcp_approved_render import _private
from mcp_approved_video_import import _ApprovedStagedImportStore
from mcp_range_plan_store import _ordinary,_signature
from mcp_read_store import ProjectStore,READ_FLAGS,ReadFault,_pairs,_unknown_constant

ID=re.compile(r'[0-9a-f]{32}')
SHA=re.compile(r'[0-9a-f]{64}')
CAP=native.MAX_WAV
META=16384


class ApprovedFixedVst3ParameterCopyStore(ProjectStore):
    def __init__(self,root,approval):
        aid,digest,step,prior,prior_digest=approval
        if not (type(aid) is str and type(digest) is str and type(prior) is str and type(prior_digest) is str
                and type(step) is int and 0<=step<=3 and ID.fullmatch(aid) and SHA.fullmatch(digest) and
                ((prior,prior_digest)==('-','-') or
                 ID.fullmatch(prior) and SHA.fullmatch(prior_digest) and aid!=prior)):
            raise ReadFault('INVALID_FIXED_VST3_PARAMETER_APPROVAL')
        super().__init__(root,pin_media=True)
        try:self._privacy()
        except ReadFault:self.close();raise
        self._approval=approval;self._used=False

    def _privacy(self):
        if not all(_private(fd) for fd in (self._fd,self._media_fd)):
            raise ReadFault('FIXED_VST3_PARAMETER_ROOT_NOT_PRIVATE')

    def _read_pinned(self,name,cap,witnesses):
        fd=self._media_fd
        before=os.stat(name,dir_fd=fd,follow_symlinks=False)
        if (not _ordinary(before) or before.st_uid!=os.geteuid()
            or stat.S_IMODE(before.st_mode)&0o022 or before.st_size>cap):
            raise ReadFault('FIXED_VST3_PARAMETER_INPUT_INVALID')
        with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as src:
            if _signature(os.fstat(src.fileno()))!=_signature(before):
                raise ReadFault('FIXED_VST3_PARAMETER_INPUT_CHANGED')
            raw=src.read(cap+1)
            if len(raw)!=before.st_size or _signature(os.fstat(src.fileno()))!=_signature(before):
                raise ReadFault('FIXED_VST3_PARAMETER_INPUT_CHANGED')
        witnesses.append((name,before))
        return raw

    def _snapshot(self,aid,digest,stage,bits,witnesses):
        raw=self._read_pinned(aid+'.wav',CAP,witnesses)
        if hashlib.sha256(raw).hexdigest()!=digest:raise ReadFault('FIXED_VST3_PARAMETER_DIGEST_MISMATCH')
        meta=json.loads(self._read_pinned(aid+'.json',META,witnesses).decode('utf-8'),
                        object_pairs_hook=_pairs,parse_constant=_unknown_constant)
        proof=meta.get('appleEqPcmSource') if type(meta) is dict else None
        if type(proof) is not dict or set(proof)!={'bits','frames'} or type(proof['bits']) is not int or proof['bits']!=bits:
            raise ReadFault('FIXED_VST3_PARAMETER_INPUT_INVALID')
        try:frames=native.frame_count(proof['frames'])
        except ValueError:raise ReadFault('FIXED_VST3_PARAMETER_INPUT_INVALID') from None
        if (type(meta) is not dict or meta.get('id')!=aid or meta.get('filename')!=aid+'.wav'
            or meta.get('url')!='/media/'+aid or meta.get('type')!='audio'
            or meta.get('hasAudio') is not True or meta.get('duration')!=round(frames/48000,6)
            or any(k in meta for k in ('previewFilename','previewUrl','proxyUrl','proxyFilename',
                                      'appleEq','appleHighpass','appleDynamics'))
            or bits==16 and 'fixedVst3Gain' in meta
            or bits==24 and (type(meta.get('fixedVst3Gain')) is not dict
                             or meta['fixedVst3Gain'].get('schema')!=native.schema_for_frames(frames)
                             or type(meta['fixedVst3Gain'].get('stepIndex')) is not int
                             or meta['fixedVst3Gain']['stepIndex']!=self._approval[2])):
            raise ReadFault('FIXED_VST3_PARAMETER_INPUT_INVALID')
        loc=stage/(aid+'.wav');loc.write_bytes(raw)
        if pcm_layout(loc)!=(frames,2,bits):raise ReadFault('FIXED_VST3_PARAMETER_INPUT_INVALID')
        return meta,loc

    def apply(self,source_id,step_index,previous_id):
        aid,digest,step,prior,prior_digest=self._approval
        if type(step_index) is not int or (source_id,step_index,previous_id)!=(aid,step,None if prior=='-' else prior):
            raise ReadFault('FIXED_VST3_PARAMETER_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            try:
                publication_deadline=time.monotonic()+native.MAX_TRANSACTION_WALL
                self._privacy();native.require_enabled();native.checked_artifacts()
                witnesses=[]
                with tempfile.TemporaryDirectory(prefix='cut-mcp-fixed-vst3-parameter-') as folder:
                    stage=Path(folder)
                    source,src=self._snapshot(aid,digest,stage,16,witnesses)
                    frames=native.source_frames(source)
                    previous=None if prior=='-' else self._snapshot(prior,prior_digest,stage,24,witnesses)
                    out=stage/'derived.wav'
                    recipe=native.derive(source,src,out,stage,step,previous=previous)
                    from server import store_media,write_json
                    new_id=uuid4().hex
                    asset=store_media(out,new_id,'Selectable VST3 gain.wav',media_dir=stage,
                                      source_ext='.wav',preview_timeout=8,private_wav_import=True)
                    if (asset.get('appleEqPcmSource')!={'frames':frames,'bits':24}
                        or asset.get('nativeWavSamples')!=frames or asset.get('duration')!=round(frames/48000,6)
                        or asset.get('type')!='audio' or asset.get('hasAudio') is not True):
                        raise ReadFault('FIXED_VST3_PARAMETER_OUTPUT_INVALID')
                    registered=stage/(new_id+'.wav')
                    if (pcm_layout(registered)!=(frames,2,24)
                        or hashlib.sha256(native.pcm(registered,24,frames)).hexdigest()!=recipe['outputPcmSha256']):
                        raise ReadFault('FIXED_VST3_PARAMETER_OUTPUT_INVALID')
                    item=stage/(new_id+'.json');doc=json.loads(item.read_text())
                    if doc.get('id')!=new_id or doc.get('filename')!=new_id+'.wav':
                        raise ReadFault('FIXED_VST3_PARAMETER_OUTPUT_INVALID')
                    doc['fixedVst3Gain']=recipe
                    write_json(item,doc)
                    def verify():
                        if time.monotonic()>=publication_deadline:raise ReadFault('FIXED_VST3_PARAMETER_PROOF_UNAVAILABLE')
                        native.require_enabled();native.checked_artifacts()
                        for name,before in witnesses:
                            if _signature(os.stat(name,dir_fd=self._media_fd,follow_symlinks=False))!=_signature(before):
                                raise ReadFault('FIXED_VST3_PARAMETER_INPUT_CHANGED')
                    _ApprovedStagedImportStore._publish(self,new_id,((stage/(new_id+'.wav'),'.wav',CAP),
                                                                    (item,'.json',META)),check_inputs=verify)
                return {'id':new_id,'sourceId':aid,'frames':frames,'channels':2,
                        'sampleRate':48000,'bitsPerSample':24,'strictSeatbeltRequired':True,
                        'stateVerified':True,'stepIndex':step,'replay':previous is not None}
            except ReadFault:raise
            except (OSError,ValueError,TypeError,KeyError,OverflowError,RecursionError,UnicodeError):
                raise ReadFault('FIXED_VST3_PARAMETER_PROOF_UNAVAILABLE') from None
