"""Fixed copied FFmpeg pair deployment-target projection; no loader admission.

Only exact previously approved private copied objects can be read by the
future separately opted-in reader. No runtime, tool, SDK or subprocess.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import sys
from contextlib import ExitStack

MODE='CUT_STUDIO_QA_FFMPEG_DEPLOYMENT_FLOOR'
APPROVE='--approve-fixed-copied-ffmpeg-deployment-floor'
CHECKOUT=Path('/private/tmp/cut-hidden-ffmpeg-integrated-195')
PREFIX=Path('/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13')
PARENT='cut-158-runtime-private'
RUNTIME='private-runtime'
PLAN_PIN='919e00124830bd6055bbc80a62c441d6ae5c47e3ed5bc4bbbf662f36d1b9419c'
RECEIPT_PIN='9a72f389b865f0138504d865caf23c0e04921363d1203f9e52a9a89f74cc7be4'
FORMAT='cut-studio.private-arm64-static-relocation-v2'
ROLES={'ffmpeg':'bin/ffmpeg','ffprobe':'bin/ffprobe'}
FILES=94
TOTAL_BYTES=79056512
MAX_FILE=512*1024**2
MAX_METADATA=4*1024**2
MAX_COMMAND_BYTES=1024*1024
MAX_COMMANDS=1024
ARM64=0x0100000c
ERROR='FIXED_FFMPEG_DEPLOYMENT_FLOOR_REFUSED'
DIR_FLAGS=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
FILE_FLAGS=os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK


def need(ok):
    if not ok:raise ValueError(ERROR)


def sha(data):return hashlib.sha256(data).hexdigest()


def signed_pin(value):return type(value) is str and re.fullmatch(r'[0-9a-f]{64}',value) is not None


def unique(rows):
    out={}
    for k,v in rows:
        need(k not in out);out[k]=v
    return out


def decode_meta(raw,pin):
    need(type(raw) is bytes and 0<len(raw)<=MAX_METADATA and signed_pin(pin) and sha(raw)==pin)
    return json.loads(raw.decode('utf8'),object_pairs_hook=unique,parse_constant=lambda _:need(False))


def inventory(plan_raw,receipt_raw):
    # Both raw pins are external previously approved constants. This is
    # only a projection of the *existing* relocation closure receipt.
    plan=decode_meta(plan_raw,PLAN_PIN);receipt=decode_meta(receipt_raw,RECEIPT_PIN)
    need(type(plan) is dict and type(receipt) is dict
         and plan.get('format')==receipt.get('format')==FORMAT
         and receipt.get('status')=='private_copied_static_closure_verified'
         and receipt.get('adHocSignaturesVerified') is True and plan.get('privateOnly') is True)
    for flag in ('copiedBinaryExecuted','dynamicLoadingVerified','independentRuntimeVerified','redistributionRightsVerified','publishingPermitted'):
        need(plan.get(flag) is False and receipt.get(flag) is False)
    canonical=json.dumps(plan,sort_keys=True,separators=(',',':')).encode()
    need(sha(canonical)==receipt.get('planCanonicalSha256'))
    need(receipt.get('entries')==ROLES and set(plan['entries'])==set(ROLES) and set(plan['entryAliases'])==set(ROLES))
    records=plan['records'];files=receipt['files']
    need(type(records) is dict and type(files) is dict and len(records)==len(files)==plan['binaryCount']==FILES)
    by_name={}
    for old,record in records.items():
        name=record['destination']
        need(type(name) is str and (name in ROLES.values() or re.fullmatch(r'lib/d[0-9]{4}\.dylib',name))
             and name not in by_name and signed_pin(record['sourceSha256'])
             and type(record['sourceSize']) is int and 0<record['sourceSize']<=MAX_FILE)
        by_name[name]=record
    need(sum(r['sourceSize'] for r in records.values())==plan['sourceBytes']<=MAX_FILE)
    need(set(files)==set(by_name))
    for role,name in ROLES.items():need(records[plan['entries'][role]]['destination']==name)
    for name,row in files.items():
        need(type(row) is dict and set(row)=={'sha256','bytes','sourceSha256'}
             and signed_pin(row['sha256']) and row['sourceSha256']==by_name[name]['sourceSha256']
             and type(row['bytes']) is int and 0<row['bytes']<=MAX_FILE)
    need(sum(r['bytes'] for r in files.values())==TOTAL_BYTES)
    return files


def packed_version(value):
    major,minor,patch=value>>16,(value>>8)&255,value&255
    need(10<=major<=99 and minor<=99 and patch<=99)
    return major,minor,patch


def min_target(read,size,kind):
    """Pure exact read(offset,count) callback; known ARM64-only image.

    Framing mirrors earlier bounded header/table reads but does not invoke
    or widen audio_plugin_static_loader.declarations(). Other commands
    are opaque frames: no newly certified paths, segments or dyld behavior.
    """
    need(type(size) is int and 32<=size<=MAX_FILE and type(kind) is int and kind in (2,6))
    def take(offset,length):
        need(type(offset) is int and type(length) is int and 0<=offset<=size and 0<=length<=size-offset)
        raw=read(offset,length);need(type(raw) is bytes and len(raw)==length)
        return raw
    prefix=take(0,8)
    offset,length=0,size
    if prefix[:4] in (b'\xca\xfe\xba\xbe',b'\xca\xfe\xba\xbf'):
        # Existing relocation admitted exactly ARM64, never another slice.
        need(struct.unpack_from('>I',prefix,4)[0]==1)
        layout=struct.Struct('>IIQQII' if prefix[3]==0xbf else '>IIIII')
        cpu,sub,offset,length,align,*reserved=layout.unpack(take(8,layout.size))
        need(cpu==ARM64 and sub==0 and not any(reserved) and align<=30
             and offset>=8+layout.size and not offset%(1<<align)
             and length>=32 and length<=size-offset)
    head=take(offset,32)
    magic,cpu,sub,actual,count,command_bytes,_,reserved=struct.unpack('<IIIIIIII',head)
    need(magic==0xfeedfacf and cpu==ARM64 and sub==0 and actual==kind and reserved==0
         and 1<=count<=MAX_COMMANDS and count*8<=command_bytes<=min(MAX_COMMAND_BYTES,length-32))
    table=take(offset+32,command_bytes)
    at=0;targets=[]
    for _ in range(count):
        need(at+8<=len(table))
        cmd,n=struct.unpack_from('<II',table,at)
        need(n>=8 and n%8==0 and n<=len(table)-at)
        raw=table[at:at+n];at+=n
        if cmd==0x32:
            need(n>=24)
            platform,minos,_,ntools=struct.unpack_from('<IIII',raw,8)
            need(n==24+8*ntools and platform==1)
            targets.append(packed_version(minos))
        elif cmd==0x24:
            need(n==16);targets.append(packed_version(struct.unpack_from('<I',raw,8)[0]))
        elif cmd in (0x25,0x2f,0x30):
            need(False)  # iOS/tvOS/watchOS legacy declarations
    need(at==len(table) and len(targets)==1)
    return targets[0]


def stamp(st):return (st.st_dev,st.st_ino,st.st_uid,st.st_mode,st.st_nlink,st.st_size,st.st_mtime_ns,st.st_ctime_ns)


def directory(parent,name,stack,*,shared=False):
    before=os.stat(name,dir_fd=parent,follow_symlinks=False)
    need(stat.S_ISDIR(before.st_mode) and (before.st_uid==0 and before.st_mode&stat.S_ISVTX if shared
          else before.st_uid==os.geteuid() and stat.S_IMODE(before.st_mode)==0o700))
    fd=os.open(name,DIR_FLAGS,dir_fd=parent);stack.callback(os.close,fd)
    need(stamp(os.fstat(fd))==stamp(before))
    return fd,stamp(before)


def read_bound(parent,name,pin,size_cap,mode,*,expected_size=None,kind=None):
    before=os.stat(name,dir_fd=parent,follow_symlinks=False)
    need(stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid() and before.st_nlink==1
         and stat.S_IMODE(before.st_mode)==mode and 0<before.st_size<=size_cap
         and (expected_size is None or before.st_size==expected_size))
    fd=os.open(name,FILE_FLAGS,dir_fd=parent)
    try:
        need(stamp(os.fstat(fd))==stamp(before))
        h=hashlib.sha256();cursor=0;parts=[]
        while cursor<before.st_size:
            n=min(1024*1024,before.st_size-cursor);block=os.pread(fd,n,cursor)
            need(len(block)==n);h.update(block);cursor+=n
            if kind is None:parts.append(block)
        need(h.hexdigest()==pin)
        value=b''.join(parts) if kind is None else min_target(lambda o,n:os.pread(fd,n,o),before.st_size,kind)
        need(stamp(before)==stamp(os.fstat(fd))==stamp(os.stat(name,dir_fd=parent,follow_symlinks=False)))
        return value,stamp(before)
    finally:os.close(fd)


def result(floors,files):
    need(set(floors)==set(files)==set(ROLES.values())|{n for n in files if n.startswith('lib/')}
         and len(floors)==FILES)
    top=max(floors.values())
    return {'status':'fixed_component_deployment_floor_declared','component':'copied-ffmpeg-pair-only',
            'planSha256':PLAN_PIN,'receiptSha256':RECEIPT_PIN,'arm64Artifacts':len(floors),
            'artifactBytes':TOTAL_BYTES,'declaredMacOSMinimum':'.'.join(map(str,top)),
            'entrypoints':{role:'.'.join(map(str,floors[name])) for role,name in ROLES.items()},
            'pinnedComponentBytesVerified':True,'newLoaderClosureVerified':False,
            'combinedRuntimeFloorVerified':False,'runtimeExecuted':False,'sdkExecuted':False,
            'destinationHostMeasured':False,'cleanMacInstallVerified':False,'redistributionRightsVerified':False}


def boundary():
    actual=dict(os.environ);hint=actual.pop('__CF_USER_TEXT_ENCODING',None)
    if hint is not None:
        m=re.fullmatch(r'0x([0-9A-Fa-f]{1,8}):0x[0-9A-Fa-f]{1,8}:0x[0-9A-Fa-f]{1,8}',hint)
        need(m is not None and int(m[1],16)==os.geteuid())
    f=sys.flags
    need(sys.argv[1:]==[APPROVE] and actual=={'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C',MODE:'1'}
         and sys.platform=='darwin' and os.uname().machine=='arm64' and sys.version_info[:3]==(3,13,3)
         and sys.implementation.name=='cpython' and f.isolated and f.no_site and f.no_user_site
         and f.dont_write_bytecode and f.ignore_environment and f.safe_path and not f.optimize and 'site' not in sys.modules
         and Path(sys.executable).resolve(strict=True)==PREFIX/'bin/python3.13'
         and Path(sys._base_executable).resolve(strict=True)==PREFIX/'bin/python3.13'
         and all(Path(x)==PREFIX for x in (sys.prefix,sys.base_prefix,sys.exec_prefix,sys.base_exec_prefix))
         and sys.path==[str(PREFIX/'lib/python313.zip'),str(PREFIX/'lib/python3.13'),str(PREFIX/'lib/python3.13/lib-dynload')]
         and Path.cwd()==CHECKOUT and Path(__file__).resolve(strict=True)==CHECKOUT/'qa/offline_ffmpeg_deployment_floor.py')
    os.environ.pop('__CF_USER_TEXT_ENCODING',None);need(dict(os.environ)==actual)


def collect():
    # Fixed authorized path only. No user paths, original source tree,
    # additional runtime components, or generic directory scan.
    with ExitStack() as stack:
        base_path=Path('/private/tmp')
        need(base_path==base_path.resolve(strict=True))
        before=base_path.lstat()
        need(stat.S_ISDIR(before.st_mode) and before.st_uid==0 and before.st_mode&stat.S_ISVTX)
        base=os.open(base_path,DIR_FLAGS);stack.callback(os.close,base)
        ident=lambda x:(x.st_dev,x.st_ino,x.st_uid,x.st_mode)
        need(ident(before)==ident(os.fstat(base)))
        parent,ps=directory(base,PARENT,stack)
        runtime,rs=directory(parent,RUNTIME,stack)
        bin_fd,bs=directory(runtime,'bin',stack);lib_fd,ls=directory(runtime,'lib',stack)
        plan,plan_stamp=read_bound(parent,'plan.json',PLAN_PIN,MAX_METADATA,0o600)
        receipt,receipt_stamp=read_bound(runtime,'RELOCATION.json',RECEIPT_PIN,MAX_METADATA,0o600)
        files=inventory(plan,receipt)
        need(set(os.listdir(runtime))=={'bin','lib','RELOCATION.json'})
        dirs={'bin':bin_fd,'lib':lib_fd}
        def check_names():
            for folder,fd in dirs.items():
                need(set(os.listdir(fd))=={n.split('/')[1] for n in files if n.startswith(folder+'/')})
        check_names()
        floors={};stamps={}
        for name,row in sorted(files.items()):
            folder,leaf=name.split('/')
            floors[name],stamps[name]=read_bound(dirs[folder],leaf,row['sha256'],MAX_FILE,0o700,
                expected_size=row['bytes'],kind=2 if folder=='bin' else 6)
        check_names();need(set(os.listdir(runtime))=={'bin','lib','RELOCATION.json'})
        for name,st in stamps.items():
            folder,leaf=name.split('/');need(stamp(os.stat(leaf,dir_fd=dirs[folder],follow_symlinks=False))==st)
        need(stamp(os.stat('plan.json',dir_fd=parent,follow_symlinks=False))==plan_stamp
             and stamp(os.stat('RELOCATION.json',dir_fd=runtime,follow_symlinks=False))==receipt_stamp)
        for fd,st,par,leaf in ((bin_fd,bs,runtime,'bin'),(lib_fd,ls,runtime,'lib'),(runtime,rs,parent,RUNTIME),(parent,ps,base,PARENT)):
            need(stamp(os.fstat(fd))==st==stamp(os.stat(leaf,dir_fd=par,follow_symlinks=False)))
        need(ident(os.fstat(base))==ident(before)==ident(base_path.lstat()))
        return result(floors,files)


def main():
    try:
        boundary()
        # Trusted fixed source diagnostic, not a kernel sandbox; deny any
        # process/network/ctypes/write attempt. Actual launch requires fresh
        # independent exact-checkout and resource/ownership approval.
        def audit(event,args):
            if event.startswith(('subprocess.','socket.','ctypes.')) or event in ('os.system','os.exec','os.posix_spawn','os.fork','os.forkpty','os.rename','os.remove','os.mkdir','os.rmdir','os.link','os.symlink','os.chmod','os.chown','os.chdir','os.truncate','os.putenv','os.unsetenv'):
                raise ValueError(ERROR)
            if event=='open':
                name,_,flags=args
                need(type(flags) is int and not flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND))
                # Every actual os.open in collect() is descriptor-relative
                # after the one exact /private/tmp open. Binary leaves are
                # further constrained to exact receipt entries by inventory.
                need(type(name) in (str,bytes))
                name=os.fsdecode(name)
                need(name in ('/private/tmp',PARENT,RUNTIME,'bin','lib','plan.json','RELOCATION.json','ffmpeg','ffprobe')
                     or re.fullmatch(r'd[0-9]{4}\.dylib',name))
            elif event in ('os.listdir','os.scandir'):
                need(type(args[0]) is int)
        sys.addaudithook(audit)
        print(json.dumps(collect(),sort_keys=True))
    except (OSError,ValueError,TypeError,KeyError,UnicodeError,struct.error,RecursionError):
        print(ERROR,file=sys.stderr);return 1
    return 0


if __name__=='__main__':
    sys.exit(main())
