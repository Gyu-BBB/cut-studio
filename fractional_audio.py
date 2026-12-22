"""Bounded sample-exact overlay support for the separate fractional editor."""
import json
import subprocess

import native_wav_clock

RATE=48000
MAX_SAMPLES=RATE*12
MAX_BYTES=4*1024*1024
WIDTH=6
SOURCE='오디오 트랙에는 48 kHz 스테레오 PCM16/24 WAV 원본만 사용할 수 있어요.'
ALIGN='오디오 클립은 현재 시퀀스 안에 놓고, 서로 겹치지 않는 정수 샘플 경계를 사용하세요.'
CLIP='오디오 원본과 영상 소리를 합치면 클리핑이 생겨 출력하지 않았어요. 입력 소리를 줄인 사본을 사용하세요.'


def probe(aid, read_asset, ffprobe, file_input):
    try:
        asset,path=read_asset(aid)
        if (asset.get('type')!='audio' or path.suffix.lower()!='.wav' or path.is_symlink()
            or not path.is_file() or not 1<=path.stat().st_size<=MAX_BYTES):
            raise ValueError(SOURCE)
        proof=subprocess.run([ffprobe,'-v','error',*file_input('.wav'),'-show_streams',
            '-show_format','-of','json',str(path)],capture_output=True,check=True,timeout=5)
        if proof.stderr or len(proof.stdout)>65536:raise ValueError(SOURCE)
        info=json.loads(proof.stdout)
        count=native_wav_clock.sample_count(info,'.wav')
        a=info['streams'][0]
        if (count is None or not 0<count<=MAX_SAMPLES or a.get('channels')!=2
            or a.get('channel_layout') not in (None,'stereo') or a.get('codec_name') not in ('pcm_s16le','pcm_s24le')):
            raise ValueError(SOURCE)
        return path,count
    except (KeyError,TypeError,ValueError,OSError,subprocess.SubprocessError):
        raise ValueError(SOURCE) from None


def mix(destination, offset, source):
    """Exact signed PCM24 unity sum. Reject overflow rather than limit or clip."""
    start=offset*WIDTH
    end=start+len(source)
    if start<0 or end>len(destination) or len(source)%WIDTH:raise ValueError(ALIGN)
    for s in range(0,len(source),3):
        p=start+s
        value=int.from_bytes(destination[p:p+3],'little',signed=True)+int.from_bytes(source[s:s+3],'little',signed=True)
        if not -(1<<23)<=value<(1<<23):raise ValueError(CLIP)
        destination[p:p+3]=value.to_bytes(3,'little',signed=True)
