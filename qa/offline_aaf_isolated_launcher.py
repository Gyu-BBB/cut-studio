"""Fixed static AAF package plan/copy CLI, not a typed execution launcher."""
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import types

prefix=Path('/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13')
root=Path(__file__).resolve(strict=True).parent.parent
stdlib=[str(prefix/'lib/python313.zip'),str(prefix/'lib/python3.13'),str(prefix/'lib/python3.13/lib-dynload')]

# Full eager and lazy application import closure: these two fixed source
# modules only. Their other imports are standard library, never app sys.path.
PINS={'offline_aaf_stage_fs':'33b811bced7006f3289ede3b922b54de1298bb94d9ae94ba51e708655bd4690c',
      'offline_aaf_private_stage':'cadb4d3b2217da226a1297119b6199294f9e77061d25acb9517c35301ce4f60d'}
CAP=65536
DIR_FLAGS=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
READ_FLAGS=os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK


def _stamp(st):
    return st.st_dev,st.st_ino,st.st_uid,st.st_mode,st.st_nlink,st.st_size,st.st_mtime_ns,st.st_ctime_ns


def _need(ok):
    if not ok:raise ValueError('unverified static AAF source closure')


def pinned_sources(source):
    # Capture every exact source body before importing any of them. Open
    # through a pinned directory descriptor, without FIFO/symlink blocking.
    source=Path(source)
    _need(source.is_absolute() and source==source.resolve(strict=True))
    parent=os.open('/',DIR_FLAGS)
    try:
        for part in source.parts[1:]:
            child=os.open(part,DIR_FLAGS,dir_fd=parent);os.close(parent);parent=child
        old=os.fstat(parent)
        _need(stat.S_ISDIR(old.st_mode) and old.st_uid==os.geteuid() and not old.st_mode&0o022
              and _stamp(old)==_stamp(source.lstat()))
        result={}
        for name,pin in PINS.items():
            filename=name+'.py';fd=os.open(filename,READ_FLAGS,dir_fd=parent)
            with os.fdopen(fd,'rb') as f:
                st=os.fstat(f.fileno());_need(stat.S_ISREG(st.st_mode) and st.st_nlink==1
                    and st.st_uid==os.geteuid() and not st.st_mode&0o022 and 0<st.st_size<=CAP)
                body=f.read(CAP+1)
                _need(len(body)==st.st_size and hashlib.sha256(body).hexdigest()==pin
                    and _stamp(st)==_stamp(os.fstat(f.fileno()))==
                    _stamp(os.stat(filename,dir_fd=parent,follow_symlinks=False))==_stamp((source/filename).lstat()))
                result[name]=body
        _need(_stamp(old)==_stamp(os.fstat(parent))==_stamp(source.lstat()))
        return result
    finally:os.close(parent)


def load_verified(source):
    _need(not any(k in sys.modules for k in PINS))
    bodies=pinned_sources(source)
    # Never add the worktree to sys.path, and never use its import cache
    # or loader. Both source byte hashes are validated before either body
    # executes; the only app-to-app import resolves to the preloaded module.
    compiled={name:compile(body,str(source/(name+'.py')),'exec',dont_inherit=True) for name,body in bodies.items()}
    loaded={}
    try:
        for name,code in compiled.items():
            module=types.ModuleType(name);module.__file__=str(source/(name+'.py'))
            module.__cut_aaf_source_verified__=True
            sys.modules[name]=module;loaded[name]=module
            exec(code,module.__dict__)
        return loaded['offline_aaf_private_stage']
    except BaseException:
        for name,module in loaded.items():
            if sys.modules.get(name) is module:sys.modules.pop(name)
        raise


def launch(argv):
    flags=sys.flags
    if not (sys.platform=='darwin' and os.uname().machine=='arm64' and sys.version_info[:3]==(3,13,3)
            and flags.isolated==flags.no_site==flags.no_user_site==flags.dont_write_bytecode==flags.ignore_environment==1
            and flags.safe_path and not flags.optimize and 'site' not in sys.modules
            and sys.path==stdlib and Path(sys.executable).resolve(strict=True)==prefix/'bin/python3.13'
            and root.parent==Path('/private/tmp')):
        raise ValueError('isolated trusted CPython startup required')
    for path in (root,Path(__file__)):
        st=path.lstat()
        if not (path==path.resolve(strict=True) and st.st_uid==os.geteuid() and not stat.S_IMODE(st.st_mode)&0o022
                and (stat.S_ISDIR(st.st_mode) if path==root else stat.S_ISREG(st.st_mode) and st.st_nlink==1)):
            raise ValueError('trusted source required')
    aaf=load_verified(root)
    aaf.startup()
    if len(argv)==3 and argv[0]=='plan' and argv[2]=='--approve-pinned-source-read':
        plan,_=aaf.build(Path(argv[1]))
        raw=aaf.canonical(plan)
        if aaf.sha(raw)!=aaf.EXPECTED_PLAN_SHA:raise ValueError('exact source plan changed')
        sys.stdout.write(raw.decode())
        return 0
    if len(argv)==6 and argv[0]=='stage' and argv[5]=='--approve-private-aaf-copy':
        source,manifest,pin,destination=argv[1:5]
        manifest=Path(manifest)
        if stat.S_IMODE(manifest.lstat().st_mode)!=0o600:raise ValueError('private approved manifest required')
        raw=aaf.static.read(manifest,aaf.CAP,exact_mode=0o600)
        try:result=aaf.stage(source,raw,pin,destination,approve=True)
        except aaf.PublicationUnverified:
            print(json.dumps({'format':aaf.RECEIPT,'status':'published_unverified_pending',
                              **{k:False for k in aaf.FALSE_FLAGS}},sort_keys=True));return 1
        print(json.dumps(result,sort_keys=True));return 0
    raise ValueError('fixed static AAF mode required')


if __name__=='__main__':
    try:raise SystemExit(launch(sys.argv[1:]))
    except (ValueError,TypeError,KeyError,OSError,RuntimeError,UnicodeError,RecursionError):
        print('isolated static AAF package verification refused',file=sys.stderr)
        raise SystemExit(1) from None
