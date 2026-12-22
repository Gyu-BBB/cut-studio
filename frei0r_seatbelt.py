"""Narrow opt-in legacy macOS sandbox for the fixed Frei0r worker only."""
import json
import os
from pathlib import Path
import re
import sys

from native_tone import ToneError

SANDBOX_EXEC = Path("/usr/bin/sandbox-exec")
ENV_NAME = "CUT_STUDIO_FREI0R_REQUIRE_SEATBELT"


def available():
    if sys.platform != "darwin" or not SANDBOX_EXEC.is_file():
        return False
    try:
        _python_framework()
    except (OSError, ValueError):
        return False
    return True


def _python_framework():
    prefix = Path(sys.base_prefix).resolve(strict=True)
    # Deliberately do not accept arbitrary interpreters, editable framework
    # search roots, or the Homebrew bin stub (the latter spawns another process).
    match = re.fullmatch(
        r"/opt/homebrew/Cellar/python@(3\.\d+)/\1\.\d+(?:_\d+)?/Frameworks/Python\.framework/Versions/\1",
        str(prefix),
    )
    if not match:
        raise ValueError("unverified interpreter layout")
    version = match[1]
    python = prefix / "Resources/Python.app/Contents/MacOS/Python"
    library = prefix / "Python"
    standard = prefix / "lib" / ("python" + version)
    for path, kind in ((python, "file"), (library, "file"), (standard, "dir")):
        if path.resolve(strict=True) != path or not getattr(path, "is_" + kind)():
            raise ValueError("unverified runtime path")
    return python, library, standard


def wrap(stage, argv):
    """Fail closed, no private API beyond the OS-provided legacy CLI."""
    try:
        if sys.platform != "darwin" or not SANDBOX_EXEC.is_file():
            raise ValueError("legacy CLI unavailable")
        python, library, standard = _python_framework()
        stage = stage.resolve(strict=True)
        if not stage.name.startswith(".frei0r-invert0r-"):
            raise ValueError("not a fixed worker stage")
        script, bundle = stage / "worker.py", stage / "invert0r.so"
        for child in (script, bundle):
            if child.resolve(strict=True) != child or not child.is_file():
                raise ValueError("not a fixed staged file")
        literal = lambda path: "(literal " + json.dumps(str(path)) + ")"
        data_files = (Path("/"), Path("/dev/null"), python, library, stage, script, bundle)
        ancestors = sorted({p for path in (*data_files, standard) for p in path.parents})
        system_paths = ' (subpath "/usr/lib") (subpath "/System/Library") (subpath ' + json.dumps(str(standard)) + ")"
        profile = "\n".join([
            "(version 1)",
            "(deny default)",
            "(deny network*)",
            "(allow process-exec " + literal(python) + ")",
            # macOS process bootstrap needs literal / read-data. It does not
            # grant content reads below /. The rest are exact worker/runtime
            # files plus OS shared libraries, not project/temp subtrees.
            "(allow file-read-metadata " + " ".join(map(literal, (*data_files, *ancestors))) + system_paths + ")",
            "(allow sysctl-read)",
            "(allow file-read-data " + " ".join(map(literal, data_files)) + system_paths + ")",
        ])
        return [str(SANDBOX_EXEC), "-p", profile, str(python), "-I", "-S", "-B", str(script), *argv]
    except (OSError, ValueError) as error:
        raise ToneError("externalUnavailable") from error


def required():
    mode = os.environ.get(ENV_NAME, "0")
    if mode not in ("0", "1"):
        raise ToneError("externalUnavailable")
    return mode == "1"


def command(stage, normal, argv):
    if required():
        return wrap(stage, argv)
    return normal
