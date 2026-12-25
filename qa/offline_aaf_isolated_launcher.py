"""Fixed static AAF package plan/copy CLI, not a typed execution launcher."""
import json
import os
from pathlib import Path
import stat
import sys

prefix=Path('/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13')
root=Path(__file__).resolve(strict=True).parent.parent
stdlib=[str(prefix/'lib/python313.zip'),str(prefix/'lib/python3.13'),str(prefix/'lib/python3.13/lib-dynload')]


def launch(argv):
    flags=sys.flags
    if not (sys.platform=='darwin' and os.uname().machine=='arm64' and sys.version_info[:3]==(3,13,3)
            and flags.isolated==flags.no_site==flags.no_user_site==flags.dont_write_bytecode==flags.ignore_environment==1
            and flags.safe_path and not flags.optimize and 'site' not in sys.modules
            and sys.path==stdlib and Path(sys.executable).resolve(strict=True)==prefix/'bin/python3.13'
            and root.parent==Path('/private/tmp')):
        raise ValueError('isolated trusted CPython startup required')
    for path in (root,Path(__file__),root/'offline_sdk_startup.py',root/'offline_aaf_private_stage.py'):
        st=path.lstat()
        if not (path==path.resolve(strict=True) and st.st_uid==os.geteuid() and not stat.S_IMODE(st.st_mode)&0o022
                and (stat.S_ISDIR(st.st_mode) if path==root else stat.S_ISREG(st.st_mode) and st.st_nlink==1)):
            raise ValueError('trusted source required')
    sys.path.append(str(root))
    import offline_aaf_private_stage as aaf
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
        raw=aaf.static.read(manifest,aaf.CAP)
        result=aaf.stage(source,raw,pin,destination,approve=True)
        print(json.dumps(result,sort_keys=True));return 0
    raise ValueError('fixed static AAF mode required')


if __name__=='__main__':
    try:raise SystemExit(launch(sys.argv[1:]))
    except (ValueError,TypeError,KeyError,OSError,RuntimeError,UnicodeError,RecursionError):
        print('isolated static AAF package verification refused',file=sys.stderr)
        raise SystemExit(1) from None
