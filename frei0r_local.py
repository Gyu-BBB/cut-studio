"""One fixed already-installed Homebrew Frei0r 2.3.3 compatibility proof."""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

import frei0r_seatbelt

from native_tone import GATE,MAX_BYTES,ToneError,_compatible,_env,_private_write,_read_owned,decode,encode

ROOT=Path(__file__).resolve().parent
INSTALL=ROOT/'.frei0r-invert0r-v1'
CHILD=ROOT/'native'/'frei0r_invert_worker.py'
PACKAGE=Path('/opt/homebrew/Cellar/frei0r/2.3.3')
BUNDLE=PACKAGE/'lib'/'frei0r-1'/'invert0r.so'
CHECK_SHA='a0f99fa9004a7d50ff7b6c34805c6efdb199179d0e9330b266dd8f6d48b25dff'
CHECK_SIZE=33816


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _receipt():
    # Fixed already-installed package, no selectors or Homebrew execution.
    for p in (PACKAGE,PACKAGE/'lib',BUNDLE.parent,BUNDLE,PACKAGE/'INSTALL_RECEIPT.json'):
        if p.is_symlink():raise ToneError('externalUnavailable')
    with (PACKAGE/'INSTALL_RECEIPT.json').open('rb') as f:receipt=json.loads(f.read(8193))
    source=receipt.get('source',{})
    if (receipt.get('arch')!='arm64' or receipt.get('poured_from_bottle') is not True
        or source.get('tap')!='homebrew/core' or source.get('versions',{}).get('stable')!='2.3.3'):
        raise ToneError('externalUnavailable')


def _bundle():
    _receipt()
    fd=os.open(BUNDLE,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,'rb') as f:body=f.read(CHECK_SIZE+1)
    if (len(body)!=CHECK_SIZE or _digest(body)!=CHECK_SHA
        or struct.unpack_from('<III',body)[:2]!=(0xfeedfacf,0x0100000c)
        or struct.unpack_from('<I',body,12)[0]!=8):
        raise ToneError('externalUnavailable')
    return body


def _child_code():
    if CHILD.is_symlink():raise ToneError('externalUnavailable')
    with CHILD.open('rb') as f:code=f.read(32*1024+1)
    if not 0<len(code)<=32*1024:raise ToneError('externalUnavailable')
    return code


def _desired(code):
    return {'schema':'cut-studio.frei0r-invert0r-v1','provider':'Homebrew Frei0r 2.3.3',
            'arch':'arm64','bundleSha256':CHECK_SHA,'bundleSize':CHECK_SIZE,
            'workerSourceSha256':_digest(code)}


def checked():
    if not _compatible():raise ToneError('externalUnavailable')
    try:
        fd=os.open(INSTALL,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            ds=os.fstat(fd)
            if ds.st_uid!=os.getuid() or ds.st_mode&0o7777!=0o700:raise ToneError('externalUnavailable')
            raw=_read_owned(fd,'receipt.json',0o600,1024)
            code=_child_code()
            expected=json.dumps(_desired(code),sort_keys=True).encode('ascii')
            if raw!=expected:raise ToneError('externalUnavailable')
            return _bundle(),code
        finally:os.close(fd)
    except (OSError,ValueError,AttributeError,TypeError) as e:
        raise ToneError('externalUnavailable') from e


def available():
    try:
        if frei0r_seatbelt.required() and not frei0r_seatbelt.available():return False
        checked()
    except ToneError:return False
    return True


def register():
    if not _compatible() or INSTALL.exists() or INSTALL.is_symlink():raise ToneError('externalUnavailable')
    try:
        _bundle()
        expected=json.dumps(_desired(_child_code()),sort_keys=True).encode('ascii')
        os.mkdir(INSTALL,0o700)
        try:_private_write(INSTALL/'receipt.json',expected,0o600)
        except OSError:
            if not any(INSTALL.iterdir()):INSTALL.rmdir()
            raise
    except (OSError,ValueError,AttributeError,TypeError) as e:
        raise ToneError('externalUnavailable') from e


def try_worker(width,height,rgba,root,*,frames=1,fps=1):
    if (type(width) is not int or type(height) is not int
        or not all(8<=v<=512 and v%8==0 for v in (width,height))
        or type(frames) is not int or type(fps) is not int
        or not ((frames,fps)==(1,1) or fps in (24,25,30,50,60) and 2<=frames<=2*fps)
        or not 0<len(rgba)==width*height*frames*4<=24*1024**2):
        raise ToneError('externalGeometry')
    body,code=checked()
    try:
        with tempfile.TemporaryDirectory(prefix='.frei0r-invert0r-',dir=root) as directory:
            stage=Path(directory)
            _private_write(stage/'invert0r.so',body,0o600)
            script=stage/'worker.py';_private_write(script,code,0o600)
            clock=[str(frames),str(fps)] if frames>1 else []
            argv=[str(width),str(height),*clock]
            command=frei0r_seatbelt.command(stage,[sys.executable,'-I','-S','-B',str(script),*argv],argv)
            return subprocess.run(command,
                cwd=stage,env=_env(stage),input=rgba,capture_output=True,timeout=2,check=False)
    except (OSError,subprocess.TimeoutExpired) as e:raise ToneError('engine') from e


_INVERT=bytes(range(255,-1,-1))


def verified_result(rgba,completed):
    result=completed.stdout
    if (completed.returncode or completed.stderr or len(result)!=len(rgba)
        or result[3::4]!=rgba[3::4]
        or any(result[i::4]!=rgba[i::4].translate(_INVERT) for i in range(3))):
        raise ToneError('engine')
    return result


STILL_TIMELINE='Frei0r 색 반전은 다른 효과·전환이나 레이어 편집이 없는 일반 PNG 이미지 클립에서만 사용할 수 있어요.'
STILL_MISSING='Frei0r 색 반전 작업기를 확인할 수 없어 원본으로 바꾸지 않았어요. 작업기를 등록하거나 효과를 끄세요.'


def still_asset(a):
    return (a.get('type')=='image' and str(a.get('filename',a.get('name',''))).lower().endswith('.png')
            and all(type(a.get(k)) is int and 8<=a[k]<=512 and a[k]%8==0 for k in ('width','height')))


def still_clip(c):
    return (c.get('kind')=='image' and not any(c.get(k) for k in (
        'linkedSource','stampDocument','regionDocument','vectorDocument','brushDocument',
        'fillDocument','trackMatte','layerShadow','layerOutline','layerGloss','transition','stabilization',
        'lutId','effects','maskCompound','maskKeys','motionKeys','transformKeys'))
        and c.get('blendMode') in (None,'normal'))



def derive(source,root,*,timeline=False):
    ready=GATE.acquire(timeout=2) if timeline else GATE.acquire(blocking=False)
    if not ready:raise ToneError('busy')
    try:
        with source.open('rb') as f:data=f.read(MAX_BYTES+1)
        width,height,profile,rgba=decode(data)
        result=verified_result(rgba,try_worker(width,height,rgba,root))
        return encode(width,height,profile,result)
    finally:GATE.release()


if __name__=='__main__':
    if sys.argv[1:]!=['--register']:
        raise SystemExit('사용법: python3 -B frei0r_local.py --register')
    try:register()
    except ToneError:raise SystemExit('검증된 Homebrew Frei0r 2.3.3 Invert0r 작업기 또는 빈 등록 위치가 없습니다.')
    print('Frei0r Invert0r: fixed local bundle registered.')
