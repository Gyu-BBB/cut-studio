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
    if len(sys.argv)!=3:
        raise ValueError('expected the isolated Finder launcher and its test port')
    loopback_ok()
    reserved_denied()
    # A descendant must receive the same policy, as the FFmpeg helpers do.
    subprocess.run([sys.executable,'-I','-B',__file__,'--child'],timeout=4,check=True)
    print('Seatbelt platform guard: loopback works, reserved non-loopback denied in parent and child',flush=True)
    os.execv(sys.argv[1],[sys.argv[1],'--parallel-test',sys.argv[2]])


if __name__=='__main__':
    main()
