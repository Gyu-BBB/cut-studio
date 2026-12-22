"""Bind exactly one opt-in packaged HDR10 original to its verified SDR copy."""

import hashlib
import json

import hdr10_copy
import hdr10_trim
import hdr_color

ENTRY='source/original-hdr10.mp4'
DENIED='현재 타임라인에 사용한, 검증 가능한 HDR10 원본 한 개와 SDR 사본이 필요해요.'
COMPARISON='HDR10 원본으로 같은 SDR 사본을 재생성하지 못해 패키지를 열지 않았어요.'


def select(project,read_asset,media,ffprobe,file_input):
    ids={c['assetId'] for c in project['clips'] if c['kind']=='video'}
    available=[read_asset(ident)[0] for ident in ids]
    candidates=[a for a in available if a.get('nativeHdr10')]
    if len(candidates)!=1:
        raise ValueError(DENIED)
    asset=candidates[0]
    try:
        path=hdr10_copy.locate(media.parent/hdr10_copy.ROOT,asset)
        info=hdr10_copy.inspect(path,ffprobe,file_input)
        if (info['frames']!=asset['nativeHdr10']['frameCount']
                or info['mastering']!=asset['colorConversion']['mastering']):
            raise ValueError(DENIED)
        with path.open('rb') as source:
            original=source.read(hdr10_copy.MAX_SIZE+1)
        sha=hashlib.sha256(original).hexdigest()
        if len(original)>hdr10_copy.MAX_SIZE or sha!=asset['nativeHdr10']['digest']:
            raise ValueError(DENIED)
        return asset['id'],original,sha
    except (OSError,KeyError,TypeError,ValueError) as exc:
        raise ValueError(DENIED) from exc


def prepare(original,claim,replacement,normalized,local,staging,media,write_json,ffmpeg,ffprobe,file_input):
    if not any(c['kind']=='video' and c.get('assetId')==replacement for c in normalized['clips']):
        raise ValueError(DENIED)
    asset,_=local[replacement]
    if (asset.get('type')!='video' or asset.get('sourceColor')!=dict(zip(hdr_color.COLOR_KEYS,hdr_color.SDR))
            or (asset.get('width'),asset.get('height'))!=hdr10_copy.DIMS):
        raise ValueError(COMPARISON)
    archive=staging/'hdr10-package-original.mp4'
    with archive.open('xb') as output:output.write(original)
    if hdr10_copy.digest(archive)!=claim:
        raise ValueError(DENIED)
    info=hdr10_copy.inspect(archive,ffprobe,file_input)
    derivative=staging/(replacement+'.mp4')
    generated=staging/'hdr10-package-sdr-reference.mp4'
    try:
        conversion=hdr_color.convert(archive,generated,'.mp4',ffmpeg,ffprobe,file_input,hdr_color.MODE)
        if (conversion.get('mastering')!=info['mastering']
                or derivative.is_symlink()
                or generated.stat().st_size!=derivative.stat().st_size
                or _hash(generated)!=_hash(derivative)):
            raise ValueError(COMPARISON)
    except (OSError,ValueError) as exc:
        raise ValueError(COMPARISON) from exc
    finally:generated.unlink(missing_ok=True)
    root=media.parent/hdr10_copy.ROOT
    root.mkdir(mode=0o700,exist_ok=True)
    if root.is_symlink() or sum(p.lstat().st_size for p in root.glob('*.mp4'))+len(original)>hdr10_copy.MAX_ARCHIVE:
        raise ValueError(DENIED)
    record=staging/(replacement+'.json')
    with record.open('rb') as f:
        meta=json.load(f)
    proof={'frameCount':info['frames'],'digest':claim,'trimStartFrames':hdr10_trim.starts(info,allow_audio=True)}
    for view in (asset,meta):
        view.update(colorConversion=conversion,nativeHdr10=proof)
    write_json(record,meta)
    normalized['assets']=[asset if row['id']==replacement else row for row in normalized['assets']]
    return archive,root/(replacement+'.mp4')


def _hash(path):
    with path.open('rb') as source:return hashlib.file_digest(source,'sha256').hexdigest()
