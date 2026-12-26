"""One explicit owner-approved canonical synthetic selectable-step VST3 gain WAV copy."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import time
from uuid import uuid4

import fixed_vst3_parameter_extended as native
import vst3_copy_publish as publication
from mcp_approved_audio_import import pcm_layout
from mcp_approved_render import _private
from mcp_range_plan_store import _ordinary
from mcp_read_store import ProjectStore,READ_FLAGS,ReadFault,_pairs,_unknown_constant

ID=re.compile(r'[0-9a-f]{32}')
SHA=re.compile(r'[0-9a-f]{64}')
CAP=native.MAX_WAV
META=16384


class ApprovedFixedVst3ExtendedCopyStore(ProjectStore):
    def __init__(self,root,approval):
        aid,digest,step,prior,prior_digest=approval
        if not (type(aid) is str and type(digest) is str and type(prior) is str and type(prior_digest) is str
                and type(step) is int and 0<=step<=3 and ID.fullmatch(aid) and SHA.fullmatch(digest) and
                ((prior,prior_digest)==('-','-') or
                 ID.fullmatch(prior) and SHA.fullmatch(prior_digest) and aid!=prior)):
            raise ReadFault('INVALID_FIXED_VST3_EXTENDED_APPROVAL')
        self._root_path=Path(root);self._root_fd=None
        super().__init__(root,pin_media=True)
        try:
            self._root_fd=os.open(self._root_path,publication.DIR_FLAGS)
            self._privacy()
        except (ReadFault,ValueError,OSError):
            self.close();raise ReadFault('FIXED_VST3_EXTENDED_ROOT_NOT_PRIVATE') from None
        self._approval=approval;self._used=False

    def close(self):
        super().close()
        if self._root_fd is not None:
            fd=self._root_fd;self._root_fd=None;os.close(fd)

    def _privacy(self):
        try:
            if not all(_private(fd) for fd in (self._fd,self._media_fd)):
                raise ReadFault('FIXED_VST3_EXTENDED_ROOT_NOT_PRIVATE')
            root_id=publication.directory(self._root_fd)
            if root_id!=publication.dir_ident(self._root_path.lstat()):
                raise ReadFault('FIXED_VST3_EXTENDED_ROOT_NOT_PRIVATE')
            for name,fd in (('projects',self._fd),('media',self._media_fd)):
                if publication.directory(fd,private=True)!=publication.dir_ident(os.stat(name,dir_fd=self._root_fd,follow_symlinks=False)):
                    raise ReadFault('FIXED_VST3_EXTENDED_ROOT_NOT_PRIVATE')
        except (ValueError,OSError,TypeError):
            raise ReadFault('FIXED_VST3_EXTENDED_ROOT_NOT_PRIVATE') from None

    def _read_pinned(self,name,cap,witnesses):
        fd=self._media_fd
        before=os.stat(name,dir_fd=fd,follow_symlinks=False)
        if (not _ordinary(before) or before.st_uid!=os.geteuid()
            or stat.S_IMODE(before.st_mode)&0o022 or before.st_size>cap):
            raise ReadFault('FIXED_VST3_EXTENDED_INPUT_INVALID')
        with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as src:
            if publication.stamp(os.fstat(src.fileno()))!=publication.stamp(before):
                raise ReadFault('FIXED_VST3_EXTENDED_INPUT_CHANGED')
            raw=src.read(cap+1)
            if len(raw)!=before.st_size or publication.stamp(os.fstat(src.fileno()))!=publication.stamp(before) or publication.stamp(os.stat(name,dir_fd=fd,follow_symlinks=False))!=publication.stamp(before):
                raise ReadFault('FIXED_VST3_EXTENDED_INPUT_CHANGED')
        witnesses.append((name,before,hashlib.sha256(raw).hexdigest(),cap))
        return raw

    def _snapshot(self,aid,digest,stage,bits,witnesses,deadline):
        raw=self._read_pinned(aid+'.wav',CAP,witnesses)
        if hashlib.sha256(raw).hexdigest()!=digest:raise ReadFault('FIXED_VST3_EXTENDED_DIGEST_MISMATCH')
        meta=json.loads(self._read_pinned(aid+'.json',META,witnesses).decode('utf-8'),
                        object_pairs_hook=_pairs,parse_constant=_unknown_constant)
        proof=meta.get('appleEqPcmSource') if type(meta) is dict else None
        if type(proof) is not dict or set(proof)!={'bits','frames'} or type(proof['bits']) is not int or proof['bits']!=bits:
            raise ReadFault('FIXED_VST3_EXTENDED_INPUT_INVALID')
        try:frames=native.frame_count(proof['frames'])
        except ValueError:raise ReadFault('FIXED_VST3_EXTENDED_INPUT_INVALID') from None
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
            raise ReadFault('FIXED_VST3_EXTENDED_INPUT_INVALID')
        loc=stage/(aid+'.wav')
        def deadline_check():
            if time.monotonic()>=deadline:raise ReadFault('FIXED_VST3_EXTENDED_PROOF_UNAVAILABLE')
        publication.stage_write(loc,raw,deadline_check)
        if pcm_layout(loc)!=(frames,2,bits):raise ReadFault('FIXED_VST3_EXTENDED_INPUT_INVALID')
        return meta,loc,hashlib.sha256(native.pcm_bytes(raw,bits,frames)).hexdigest()

    def apply(self,source_id,step_index,previous_id):
        aid,digest,step,prior,prior_digest=self._approval
        if type(step_index) is not int or (source_id,step_index,previous_id)!=(aid,step,None if prior=='-' else prior):
            raise ReadFault('FIXED_VST3_EXTENDED_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            try:
                publication_deadline=time.monotonic()+native.MAX_TRANSACTION_WALL
                self._privacy();native.require_enabled();native.checked_artifacts()
                witnesses=[];new_id=uuid4().hex
                preflight=json.loads(self._read_pinned(aid+'.json',META,witnesses).decode('utf-8'),object_pairs_hook=_pairs,parse_constant=_unknown_constant)
                native.source_frames(preflight)  # refuse legacy 24k before retention allocation

                media_path=(self._root_path/'media').resolve(strict=True)
                if publication.dir_ident(media_path.lstat())!=publication.directory(self._media_fd,private=True):
                    raise ReadFault('FIXED_VST3_EXTENDED_ROOT_NOT_PRIVATE')
                expected_names={'derived.wav',aid+'.wav',new_id+'.wav',new_id+'.json'}
                if prior!='-':expected_names.add(prior+'.wav')
                with publication.private_stage(media_path,expected_names) as retained:
                    stage=retained.path
                    source,src,input_pcm=self._snapshot(aid,digest,stage,16,witnesses,publication_deadline)
                    frames=native.source_frames(source)
                    if source!=preflight:raise ReadFault('FIXED_VST3_EXTENDED_INPUT_CHANGED')
                    prior_snapshot=None if prior=='-' else self._snapshot(prior,prior_digest,stage,24,witnesses,publication_deadline)
                    previous=None if prior_snapshot is None else prior_snapshot[:2]
                    out=stage/'derived.wav'
                    recipe=native.derive(source,src,out,stage,step,previous=previous,expected_input_sha=input_pcm,
                                         expected_previous_sha=None if prior_snapshot is None else prior_snapshot[2])
                    if (hashlib.sha256(publication.capture(src,CAP)).hexdigest()!=digest
                        or previous and hashlib.sha256(publication.capture(previous[1],CAP)).hexdigest()!=prior_digest):
                        raise ReadFault('FIXED_VST3_EXTENDED_INPUT_CHANGED')
                    from server import store_media
                    asset=store_media(out,new_id,'Selectable VST3 gain.wav',media_dir=stage,
                                      source_ext='.wav',preview_timeout=8,private_wav_import=True)
                    if (asset.get('appleEqPcmSource')!={'frames':frames,'bits':24}
                        or asset.get('nativeWavSamples')!=frames or asset.get('duration')!=round(frames/48000,6)
                        or asset.get('type')!='audio' or asset.get('hasAudio') is not True):
                        raise ReadFault('FIXED_VST3_EXTENDED_OUTPUT_INVALID')
                    try:wav_body,meta_body=native.captured_registration(stage,new_id,asset,recipe)
                    except publication.StageUncertain:raise
                    except (ValueError,OSError,TypeError,KeyError):raise ReadFault('FIXED_VST3_EXTENDED_OUTPUT_INVALID') from None
                    def verify():
                        if time.monotonic()>=publication_deadline:raise ReadFault('FIXED_VST3_EXTENDED_PROOF_UNAVAILABLE')
                        native.require_enabled();native.checked_artifacts()
                        for name,before,approved_sha,cap in witnesses:
                            now=[]
                            raw=self._read_pinned(name,cap,now)
                            if publication.stamp(now[0][1])!=publication.stamp(before) or hashlib.sha256(raw).hexdigest()!=approved_sha:
                                raise ReadFault('FIXED_VST3_EXTENDED_INPUT_CHANGED')
                        self._privacy()
                    def consume():self._used=True
                    publication.publish_pair(self._media_fd,new_id,wav_body,meta_body,check_inputs=verify,consume=consume,verify_dir=self._privacy)
                return {'id':new_id,'sourceId':aid,'frames':frames,'channels':2,
                        'sampleRate':48000,'bitsPerSample':24,'strictSeatbeltRequired':True,
                        'stateVerified':True,'stepIndex':step,'replay':previous is not None,'retention':retained.report}
            except publication.RetentionBlocked as e:raise ReadFault(str(e)) from None
            except publication.PublishUncertain:
                self._used=True;raise ReadFault(publication.UNCERTAIN) from None
            except publication.StageUncertain:
                code=publication.UNCERTAIN if self._used else publication.STAGE_UNCERTAIN
                self._used=True;raise ReadFault(code) from None
            except ReadFault:
                if self._used:raise ReadFault(publication.UNCERTAIN) from None
                raise
            except (OSError,ValueError,TypeError,KeyError,OverflowError,RecursionError,UnicodeError):
                raise ReadFault(publication.UNCERTAIN if self._used else 'FIXED_VST3_EXTENDED_PROOF_UNAVAILABLE') from None
