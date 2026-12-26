"""Use an explicitly prepared, local media-tool pair without search/fallback."""
import os
from pathlib import Path
import sys

ENV_KEY='CUT_STUDIO_MEDIA_BIN'
PAIR_ERROR='선택한 절대 경로 폴더 안에 실행 가능한 ffmpeg와 ffprobe가 모두 필요해요. 다른 폴더로 대체하지 않았어요.'


def pair(directory):
    if not isinstance(directory,str) or not Path(directory).is_absolute():
        raise ValueError(PAIR_ERROR)
    try:
        root=Path(directory).resolve(strict=True)
        if not root.is_dir():raise ValueError(PAIR_ERROR)
        values=[]
        for name in ('ffmpeg','ffprobe'):
            child=(root/name).resolve(strict=True)
            if child.parent!=root or not child.is_file() or not os.access(child,os.X_OK):
                raise ValueError(PAIR_ERROR)
            values.append(str(child))
        if values[0]==values[1]:raise ValueError(PAIR_ERROR)
        return tuple(values)
    except (OSError,RuntimeError) as exc:
        raise ValueError(PAIR_ERROR) from exc


def configured_pair():
    return pair(os.environ[ENV_KEY]) if ENV_KEY in os.environ else None


def main(args):
    from parallel_launcher import parse_port,start
    from launcher_preflight import evaluate
    if not ((len(args)==2 and args[0]=='check') or (len(args)==3 and args[0]=='workspace')):
        return 2
    try:
        media=pair(args[1])
        port=parse_port(args[2:]) if len(args)==3 else None
        if sys.version_info<(3,10):
            raise ValueError('선택한 Python이 3.10 이상이어야 해요.')
        os.environ[ENV_KEY]=str(Path(media[0]).parent)
        print('[준비된 로컬 도구] 이 실행에서는 지정한 FFmpeg 도구만 사용해요.',flush=True)
        if not evaluate(detail=True,capabilities=args[0]=='check'):return 1
        return start(port) if port is not None else 0
    except (ValueError,OSError,RuntimeError) as exc:
        print(str(exc),file=sys.stderr,flush=True)
        return 1


if __name__=='__main__':
    sys.exit(main(sys.argv[1:]))
