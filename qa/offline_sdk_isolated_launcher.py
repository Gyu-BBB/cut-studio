"""Run only static SDK plan/copy QA using trusted isolated CPython.

Interpreter flags are checked before adding the exact disposable worktree.
No SDK installation, site, PYTHONPATH or installed venv is imported.
"""
import os
from pathlib import Path
import stat
import sys

# Do not import any repository code until the interpreter and source path
# boundary is established. The helper rechecks the complete boundary.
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
        raise ValueError('isolated trusted local CPython startup required')
    for path in (root,root/'offline_sdk_startup.py'):
        st=path.lstat()
        if not (path==path.resolve(strict=True) and st.st_uid==os.geteuid() and not stat.S_IMODE(st.st_mode)&0o022
                and (stat.S_ISDIR(st.st_mode) if path==root else stat.S_ISREG(st.st_mode) and st.st_nlink==1)):
            raise ValueError('trusted disposable source required')
    sys.path.append(str(root))
    from offline_sdk_startup import require
    require(root)
    if argv==['--check-startup']:
        print('isolated trusted CPython startup verified; SDK not imported')
        return 0
    if argv and argv[0]=='plan':
        from offline_sdk_dependency_plan import main
        return main(argv[1:])
    if argv and argv[0]=='stage':
        from offline_sdk_private_stage import main
        return main(argv[1:])
    raise ValueError('fixed static SDK QA mode required')


if __name__=='__main__':
    try:raise SystemExit(launch(sys.argv[1:]))
    except (ValueError,OSError):
        print('isolated static SDK QA startup refused')
        raise SystemExit(1) from None
