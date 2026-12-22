"""Explicit local-only foreground test checkout; never reuses normal app state."""
import errno
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

import launcher_preflight

HOST = '127.0.0.1'
DEFAULT_PORT = 8768
USAGE = '사용법: 컷 스튜디오 열기.command --parallel-test 포트 (1024–65535, 8768 제외)'


def parse_port(args):
    if len(args)!=1 or not re.fullmatch(r'[0-9]{4,5}',args[0]):
        raise ValueError(USAGE)
    port=int(args[0])
    if not 1024<=port<=65535 or port==DEFAULT_PORT:
        raise ValueError(USAGE)
    return port


def start(port):
    # A fixed system scratch root avoids inheriting live CUT_STUDIO_DATA or a
    # caller's TMPDIR that happens to point into a real project. mkdtemp creates
    # a private fresh directory, never reuses or traverses a candidate store.
    data=Path(tempfile.mkdtemp(prefix='cut-studio-parallel-',dir='/tmp')).resolve()
    ready=False
    try:
        scratch=data/'tmp'
        scratch.mkdir(mode=0o700)
        os.environ['CUT_STUDIO_DATA']=str(data)
        os.environ['TMPDIR']=str(scratch)
        tempfile.tempdir=str(scratch) # tempfile cached its default above.
        import server

        class ExclusiveLoopback(server.LocalServer):
            allow_reuse_address=False

        # No GET against the chosen port, no process lookup, no kill, no fallback
        # port: the OS bind is the single source of truth and closes the race.
        try:
            listener=ExclusiveLoopback((HOST,port),server.Handler)
        except OSError as exc:
            if exc.errno==errno.EADDRINUSE:
                print(f'[포트 사용 중] {HOST}:{port}을 열지 않았어요. 기존 서비스를 종료하지 않았어요. 다른 포트를 고르세요.',file=sys.stderr)
            else:
                print(f'[시작 불가] {HOST}:{port}: {exc.strerror}',file=sys.stderr)
            return 1
        with listener:
            if not launcher_preflight.evaluate():
                return 1
            if server.DATA!=data:
                raise RuntimeError('isolated store did not initialize')
            # Unlike ordinary launch, no demo seeding or searching for projects.
            for path in (server.MEDIA,server.PROJECTS,server.EXPORTS):
                path.mkdir(mode=0o700)
            print(f'테스트 워크스페이스: {data}',flush=True)
            print('이 터미널에서 Control-C로 테스트 서버만 종료합니다. 워크스페이스는 남습니다.',flush=True)
            print(f'컷 스튜디오 격리 테스트 준비 완료: http://{HOST}:{port}/',flush=True)
            ready=True
            try:
                listener.serve_forever()
            except KeyboardInterrupt:
                print('격리 테스트 서버를 종료했어요. 워크스페이스는 그대로 있어요.',flush=True)
            return 0
    finally:
        if not ready:
            shutil.rmtree(data,ignore_errors=True)


def main(args):
    try:
        port=parse_port(args)
    except ValueError as exc:
        print(exc,file=sys.stderr)
        return 2
    try:
        return start(port)
    except (OSError,RuntimeError) as exc:
        print(f'[격리 테스트 시작 불가] {exc}',file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__=='__main__':
    sys.exit(main(sys.argv[1:]))
