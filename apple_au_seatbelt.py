"""Optional least-privilege process policy for the app-owned Apple AU workers."""
import json
import os
from pathlib import Path
import sys

SANDBOX_EXEC = Path("/usr/bin/sandbox-exec")
ENV_NAME = "CUT_STUDIO_APPLE_AU_REQUIRE_SEATBELT"


def required():
    mode = os.environ.get(ENV_NAME, "0")
    if mode not in ("0", "1"):
        raise ValueError("Unknown fixed Apple Audio Unit isolation setting.")
    return mode == "1"


def available():
    # This is a static prerequisite, not a claim that invocation succeeded.
    return sys.platform == "darwin" and SANDBOX_EXEC.is_file()


def command(stage, argv):
    if not required():
        return argv
    try:
        if not available():
            raise ValueError("legacy sandbox-exec unavailable")
        stage = stage.resolve(strict=True)
        worker = stage / "worker"
        if (not stage.name.startswith("cut-apple-eq-worker-") or worker.resolve(strict=True) != worker
                or not worker.is_file() or Path(argv[0]).resolve(strict=True) != worker):
            raise ValueError("not an app-owned fixed stage")
        literal = lambda p: "(literal " + json.dumps(str(p)) + ")"
        reads = (Path("/"), Path("/dev/null"), stage, worker)
        ancestors = sorted({p for path in reads for p in path.parents})
        system = ' (subpath "/usr/lib") (subpath "/System/Library")'
        profile = "\n".join([
            "(version 1)",
            "(deny default)",
            "(deny network*)",
            "(allow process-exec " + literal(worker) + ")",
            "(allow sysctl-read)",
            '(allow mach-lookup (global-name "com.apple.audio.AudioComponentRegistrar")'
            ' (global-name "com.apple.audio.audiohald"))',
            "(allow file-read-metadata " + " ".join(map(literal, (*reads, *ancestors))) + system + ")",
            "(allow file-read-data " + " ".join(map(literal, reads)) + system + ")",
        ])
        return [str(SANDBOX_EXEC), "-p", profile, str(worker), *argv[1:]]
    except (OSError, ValueError) as error:
        raise ValueError("Required fixed Apple Audio Unit isolation unavailable.") from error
