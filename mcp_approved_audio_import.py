"""One private operator-staged canonical PCM WAV, pinned by token and digest."""
import json
import os
from pathlib import Path
import stat
import struct
import subprocess
import tempfile
from uuid import uuid4

from mcp_approved_render import _copy_bytes, _private
from mcp_approved_video_import import DIGEST, MAX_BYTES, MAX_METADATA, TOKEN, _fingerprint, publish_private_registration
from mcp_range_plan_store import _ordinary, _signature
from mcp_read_store import READ_FLAGS, ProjectStore, ReadFault

MAX_FRAMES=48000*30
_PCM_GUID=bytes.fromhex('0100000000001000800000aa00389b71')


def pcm_layout(source):
    """Accept one exact RIFF PCM fmt+data pair; no extra chunks or tail."""
    with source.open('rb') as f:
        header=f.read(20)
        size=source.stat().st_size
        if (len(header)!=20 or header[:4]!=b'RIFF' or header[8:16]!=b'WAVEfmt '
            or struct.unpack_from('<I',header,4)[0]+8!=size):
            raise ReadFault('AUDIO_IMPORT_UNSUPPORTED')
        fmt_bytes=struct.unpack_from('<I',header,16)[0]
        if fmt_bytes not in (16,40):
            raise ReadFault('AUDIO_IMPORT_UNSUPPORTED')
        fmt=f.read(fmt_bytes)
        data_header=f.read(8)
        if len(fmt)!=fmt_bytes or len(data_header)!=8 or data_header[:4]!=b'data':
            raise ReadFault('AUDIO_IMPORT_UNSUPPORTED')
        tag,channels,rate,byte_rate,align,bits=struct.unpack_from('<HHIIHH',fmt)
        if (channels not in (1,2) or rate!=48000 or bits not in (16,24)
            or align!=channels*(bits//8) or byte_rate!=rate*align):
            raise ReadFault('AUDIO_IMPORT_UNSUPPORTED')
        if fmt_bytes==40:
            extra,valid,mask=struct.unpack_from('<HHI',fmt,16)
            if (tag!=0xfffe or extra!=22 or valid!=bits or mask not in (0,4 if channels==1 else 3)
                or fmt[24:]!=_PCM_GUID):
                raise ReadFault('AUDIO_IMPORT_UNSUPPORTED')
        elif tag!=1:
            raise ReadFault('AUDIO_IMPORT_UNSUPPORTED')
        n=struct.unpack_from('<I',data_header,4)[0]
        frames,remaining=divmod(n,align)
        if remaining or not 0<frames<=MAX_FRAMES or f.tell()+n+(n%2)!=size:
            raise ReadFault('AUDIO_IMPORT_UNSUPPORTED')
        if n%2:
            f.seek(-1,os.SEEK_END)
            if f.read(1)!=b'\x00':raise ReadFault('AUDIO_IMPORT_UNSUPPORTED')
        return frames,channels,bits


class ApprovedAudioImportStore(ProjectStore):
    def __init__(self,root,approval):
        token,digest=approval
        if not TOKEN.fullmatch(token) or not DIGEST.fullmatch(digest):
            raise ReadFault('INVALID_AUDIO_IMPORT_APPROVAL')
        super().__init__(root,pin_media=True,pin_media_import=True)
        try:self._privacy()
        except ReadFault:
            self.close()
            raise
        self._approval=(token,digest)
        self._used=False

    def _privacy(self):
        if not all(_private(fd) for fd in (self._fd,self._media_fd,self._media_import_fd)):
            raise ReadFault('AUDIO_IMPORT_ROOT_NOT_PRIVATE')

    def apply_approved_audio_import(self,approval_id):
        token,digest=self._approval
        if approval_id!=token:
            raise ReadFault('AUDIO_IMPORT_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._privacy()
            try:
                with tempfile.TemporaryDirectory(prefix='cut-mcp-audio-import-') as directory:
                    folder=Path(directory)
                    source=folder/'source.wav'
                    fd=self._media_import_fd
                    name=token+'.wav'
                    before=os.stat(name,dir_fd=fd,follow_symlinks=False)
                    if (not _ordinary(before) or before.st_uid!=os.geteuid()
                        or stat.S_IMODE(before.st_mode)&0o077 or not 0<before.st_size<=MAX_BYTES):
                        raise ReadFault('AUDIO_IMPORT_SOURCE_UNAVAILABLE')
                    with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as origin,source.open('xb') as copy:
                        if _signature(os.fstat(origin.fileno()))!=_signature(before):
                            raise ReadFault('AUDIO_IMPORT_SOURCE_CHANGED')
                        _copy_bytes(origin,copy,before.st_size,MAX_BYTES)
                        if _signature(os.fstat(origin.fileno()))!=_signature(before):
                            raise ReadFault('AUDIO_IMPORT_SOURCE_CHANGED')
                    if _signature(os.stat(name,dir_fd=fd,follow_symlinks=False))!=_signature(before):
                        raise ReadFault('AUDIO_IMPORT_SOURCE_CHANGED')
                    if _fingerprint(source)!=digest:
                        raise ReadFault('AUDIO_IMPORT_DIGEST_MISMATCH')
                    frames,channels,bits=pcm_layout(source)
                    from server import store_media, write_json
                    aid=uuid4().hex
                    asset=store_media(source,aid,'승인된 오디오.wav',media_dir=folder,source_ext='.wav',preview_timeout=8,private_wav_import=True)
                    payload=folder/(aid+'.wav')
                    metadata=folder/(aid+'.json')
                    doc=json.loads(metadata.read_text(encoding='utf-8'))
                    if (type(doc) is not dict or {'previewFilename','previewUrl'} & doc.keys()
                        or doc.get('filename')!=aid+'.wav'
                        or any(doc.get(key)!=asset.get(key) for key in ('id','type','duration','hasAudio','nativeWavSamples'))
                        or asset.get('id')!=aid or asset.get('type')!='audio' or asset.get('hasAudio') is not True
                        or asset.get('nativeWavSamples')!=frames or abs(asset['duration']-frames/48000)>1e-6
                        or _fingerprint(payload)!=digest):
                        raise ReadFault('AUDIO_IMPORT_UNSUPPORTED')
                    doc['mcpApprovedAudioImport']=True
                    write_json(metadata,doc)
                    publish_private_registration(self,aid,((payload,'.wav',MAX_BYTES),(metadata,'.json',MAX_METADATA)))
            except ReadFault:raise
            except (ValueError,KeyError,TypeError,OverflowError,OSError,subprocess.SubprocessError):
                raise ReadFault('AUDIO_IMPORT_UNSUPPORTED_OR_UNAVAILABLE') from None
            return {'id':aid,'duration':asset['duration'],'channels':channels,'sampleRate':48000,'bitsPerSample':bits}

