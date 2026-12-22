"""Control probe for the disposable QA project's inherited network policy."""
import errno
import os
import socket
import subprocess
import sys

FILTER = '''(version 1)
(allow default)
(deny network*)
(allow network-bind network-inbound (local ip "localhost:*"))
(allow network-outbound (remote ip "localhost:*"))
'''


def reserved_denied():
    # RFC 5737 documentation address, never a production endpoint. A routed
    # timeout is NOT proof: accept only a policy errno before a connection.
    with socket.socket() as sock:
        sock.settimeout(.5)
        code=sock.connect_ex(('192.0.2.1',80))
    if code not in (errno.EPERM, errno.EACCES):
        raise RuntimeError(f'Expected immediate local network denial, got errno {code}.')


def loopback_ok():
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0))
        listener.listen()
        listener.settimeout(2)
        with socket.create_connection(listener.getsockname(),timeout=2) as tx:
            rx,_=listener.accept()
            with rx:
                tx.sendall(b'qa')
                if rx.recv(2)!=b'qa':raise RuntimeError('Loopback control failed.')


def main():
    if sys.argv[1:]==['--profile']:
        print(FILTER)
        return
    if sys.argv[1:]==['--child']:
        reserved_denied()
        return
    if len(sys.argv) not in (3,5):
        raise ValueError('expected isolated Finder launcher, test port and optional prepared tool pair')
    loopback_ok()
    reserved_denied()
    # A descendant must receive the same policy, as the FFmpeg helpers do.
    subprocess.run([sys.executable,'-I','-B',__file__,'--child'],timeout=4,check=True)
    print('Seatbelt platform guard: loopback works, reserved non-loopback denied in parent and child',flush=True)
    args=[sys.argv[1],'--parallel-test',sys.argv[2]]
    if len(sys.argv)==5:
        try:os.listdir('/opt/homebrew/Cellar/ffmpeg')
        except PermissionError:pass
        except FileNotFoundError:
            if os.environ.get('CUT_STUDIO_QA_LEGACY_FFMPEG_PRESENT')=='1':
                raise RuntimeError('Expected kernel denial for the installed legacy FFmpeg path.')
        else:raise RuntimeError('Homebrew FFmpeg must be inaccessible to prepared-runtime QA.')
        print('Seatbelt media guard: legacy Homebrew FFmpeg directory inaccessible',flush=True)
        args=[sys.argv[1],'--offline-workspace',sys.argv[2],sys.argv[3],sys.argv[4]]
    os.execv(sys.argv[1],args)


if __name__=='__main__':
    main()
