"""Fixed Linux ARM64 kernel confinement; only the disposable pinned OCI proof."""
import ctypes as C
import errno
import os
from pathlib import Path
import socket
import sys

class Refuse(RuntimeError):pass

def need(x):
    if not x: raise Refuse('isolation prerequisite')

# Linux asm-generic/unistd.h, landlock.h ABI 3, filter.h/seccomp.h.
EXEC,WRITE,READ,READDIR,REMOVE_DIR,REMOVE_FILE,MAKE_CHAR,MAKE_DIR,MAKE_REG,MAKE_SOCK,MAKE_FIFO,MAKE_BLOCK,MAKE_SYM,REFER,TRUNCATE=(1<<i for i in range(15))
HANDLED=(1<<15)-1
READONLY=READ|READDIR
SCRATCH=READONLY|WRITE|MAKE_REG|REMOVE_FILE|TRUNCATE
DENY_SYSCALLS=(198,199,220,221,281,425,426,427,435) # sockets, clone/exec, io_uring
class Ruleset(C.Structure):_fields_=[('handled_access_fs',C.c_uint64)]
class PathRule(C.Structure):
    _pack_=1
    _fields_=[('allowed_access',C.c_uint64),('parent_fd',C.c_int32)]
class Filter(C.Structure):_fields_=[('code',C.c_uint16),('jt',C.c_uint8),('jf',C.c_uint8),('k',C.c_uint32)]
class Program(C.Structure):_fields_=[('len',C.c_uint16),('filter',C.POINTER(Filter))]

def bpf():
    # Validate audit architecture first; ARM64 Linux only, default allow
    # normal Python operations, reject process/network/io_uring creation.
    values=[(0x20,0,0,4),(0x15,1,0,0xc00000b7),(0x06,0,0,0x80000000),(0x20,0,0,0)]
    for nr in DENY_SYSCALLS:values.extend(((0x15,0,1,nr),(0x06,0,0,0x00050000|errno.EPERM)))
    values.append((0x06,0,0,0x7fff0000));return values

def denied(action,codes):
    try: action()
    except OSError as e:need(e.errno in codes);return
    raise Refuse('negative control unexpectedly succeeded')

def confine():
    need(sys.platform=='linux' and os.uname().machine=='aarch64' and os.getpid()==1 and os.getuid()>0)
    need(sys.version_info[:3]==(3,13,17) and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and not sys.flags.optimize)
    need(Path(sys.executable).resolve(strict=True)==Path('/usr/local/bin/python3.13'))
    status=Path('/proc/self/status').read_text().splitlines(); vals=dict(x.split(':',1) for x in status if ':' in x)
    need(int(vals['NoNewPrivs'])==1 and int(vals['CapEff'],16)==0 and int(vals['CapPrm'],16)==0 and int(vals['CapBnd'],16)==0 and int(vals['Threads'])==1)
    need(set(os.listdir('/proc/self/fd'))<=set('0123')) # enumeration transient fd
    libc=C.CDLL(None,use_errno=True);sc=libc.syscall;sc.restype=C.c_long
    pr=libc.prctl;pr.restype=C.c_int
    need(C.sizeof(PathRule)==12 and C.sizeof(Filter)==8 and C.sizeof(Program)==16)
    need(sc(C.c_long(444),None,C.c_size_t(0),C.c_uint32(1))>=3)
    rules=Ruleset(HANDLED);fd=sc(C.c_long(444),C.byref(rules),C.c_size_t(C.sizeof(rules)),C.c_uint32(0));need(fd>=0)
    try:
        # No write/execute outside the literal private filesystem. System
        # read scope only for pinned OCI CPython stdlib + ARM64 libraries.
        for path,access in (('/app',READONLY),('/sdk',READONLY),('/usr/local/lib/python3.13',READONLY),('/usr/lib/aarch64-linux-gnu',READONLY),('/scratch',SCRATCH)):
            need(Path(path).resolve(strict=True)==Path(path));f=os.open(path,os.O_PATH|os.O_DIRECTORY|os.O_CLOEXEC|os.O_NOFOLLOW)
            try:need(sc(C.c_long(445),C.c_int(fd),C.c_int(1),C.byref(PathRule(access,f)),C.c_uint32(0))==0)
            finally:os.close(f)
        need(pr(C.c_int(38),C.c_ulong(1),C.c_ulong(0),C.c_ulong(0),C.c_ulong(0))==0)
        need(sc(C.c_long(446),C.c_int(fd),C.c_uint32(0))==0)
    finally:os.close(fd)
    # Verify kernel filesystem denial independently BEFORE seccomp. This
    # literal benign exec would replace PID1 and exit non-success if allowed.
    def read_deny():
        with open('/deny','rb') as f:f.read(1)
    def write_deny():
        with open('/deny','wb') as f:f.write(b'x')
    exe='/usr/local/bin/python3.13';cmd=[exe,'-I','-S','-B','-c','raise SystemExit(93)']
    denied(read_deny,(errno.EACCES,errno.EPERM));denied(write_deny,(errno.EACCES,errno.EPERM,errno.EROFS));denied(lambda:os.execve(exe,cmd,{}),(errno.EACCES,errno.EPERM))
    arr=(Filter*len(bpf()))(*(Filter(*x) for x in bpf()));program=Program(len(arr),arr)
    need(pr(C.c_int(22),C.c_ulong(2),C.byref(program),C.c_ulong(0),C.c_ulong(0))==0)
    denied(lambda:os.execve(exe,cmd,{}),(errno.EPERM,));denied(lambda:socket.socket(socket.AF_INET,socket.SOCK_STREAM),(errno.EPERM,))
    # Controlled only: if an unexpected fork succeeds, child exits immediately;
    # no test output is accepted. Docker pids limit is an additional guard.
    try: child=os.fork()
    except OSError as e:need(e.errno==errno.EPERM)
    else:
        if child==0:os._exit(94)
        os.waitpid(child,0);raise Refuse('fork control succeeded')
    with open('/scratch/positive','xb') as f:f.write(b'owned')
    need(Path('/scratch/positive').read_bytes()==b'owned');Path('/scratch/positive').unlink()
    return {'landlock':True,'seccomp':True,'networkSyscallsDenied':True,'executeDenied':True,'forkDenied':True,'outsideReadWriteDenied':True}
