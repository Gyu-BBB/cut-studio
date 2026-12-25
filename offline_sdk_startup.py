"""Strict trusted local CPython startup boundary for static SDK QA only."""
import os
from pathlib import Path
import stat
import sys

PREFIX=Path('/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13')
EXE=PREFIX/'bin/python3.13'
STDLIB=[str(PREFIX/'lib/python313.zip'),str(PREFIX/'lib/python3.13'),str(PREFIX/'lib/python3.13/lib-dynload')]


def require(root,*,injected=True):
    root=Path(root)
    def need(ok):
        if not ok:raise ValueError('isolated trusted local CPython startup required')
    flags=sys.flags
    need(sys.platform=='darwin' and os.uname().machine=='arm64' and sys.version_info[:3]==(3,13,3)
         and sys.implementation.name=='cpython')
    need(flags.isolated==flags.no_site==flags.no_user_site==flags.dont_write_bytecode==flags.ignore_environment==1
         and flags.safe_path and not flags.optimize and 'site' not in sys.modules)
    need(Path(sys.executable).resolve(strict=True)==EXE and Path(sys._base_executable).resolve(strict=True)==EXE
         and all(Path(p)==PREFIX for p in (sys.prefix,sys.base_prefix,sys.exec_prefix,sys.base_exec_prefix)))
    need(root==root.resolve(strict=True) and root.parent==Path('/private/tmp'))
    st=root.lstat()
    need(stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and not stat.S_IMODE(st.st_mode)&0o022)
    for name in ('.git','offline_sdk_startup.py','offline_sdk_dependency_plan.py','offline_sdk_private_stage.py'):
        file=root/name;st=file.lstat()
        need(file==file.resolve(strict=True) and stat.S_ISREG(st.st_mode) and st.st_nlink==1
             and st.st_uid==os.geteuid() and not stat.S_IMODE(st.st_mode)&0o022)
    need(sys.path==STDLIB+([str(root)] if injected else []))
    need(not any(name=='mcp' or name.startswith('mcp.') or name in ('pydantic','httpx2','uvicorn')
                for name in sys.modules))
