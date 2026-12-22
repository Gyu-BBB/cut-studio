"""Optional OS-policy test; all attempted access targets this test's own fixtures."""
import errno
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import frei0r_local
import frei0r_seatbelt
from native_tone import ToneError


class Mode(unittest.TestCase):
    def test_opt_in_does_not_fall_back(self):
        with patch.dict(os.environ, {frei0r_seatbelt.ENV_NAME: "1"}), patch.object(
            frei0r_seatbelt, "SANDBOX_EXEC", Path("/nonexistent-sandbox-exec")
        ):
            self.assertFalse(frei0r_local.available())
            with self.assertRaises(ToneError):
                frei0r_seatbelt.command(Path("/unused-test-stage"), ["unsandboxed"], ["8", "8"])


@unittest.skipUnless(os.getenv("CUT_STUDIO_QA_DISPOSABLE_FREI0R") == "1", "explicit local OS-policy test")
class SystemBoundary(unittest.TestCase):
    def test_fixed_worker_real_pixels_and_os_denials(self):
        outside = Path(tempfile.mkdtemp(prefix="cut-frei0r-outside-probe-"))
        self.addCleanup(outside.rmdir)
        sentinel = outside / "read-sentinel"
        known = b"synthetic proof only"
        sentinel.write_bytes(known)
        self.addCleanup(sentinel.unlink)
        write_target = outside / "write-sentinel"
        # Local test listener only; no public or remote connection.
        with socket.socket() as listener, tempfile.TemporaryDirectory(prefix=".frei0r-invert0r-") as d:
            listener.bind(("127.0.0.1", 0))
            listener.listen(2)
            listener.settimeout(1)
            port = listener.getsockname()[1]
            stage = Path(d).resolve()
            script = stage / "worker.py"
            stage_write = stage / "write-sentinel"
            original = bytes(range(256))
            expected = bytes(255 - v if i % 4 != 3 else v for i, v in enumerate(original))
            (stage / "invert0r.so").write_bytes(frei0r_local._bundle())
            code = frei0r_local._child_code().decode()
            needle = '        apply(w,h,rgba,frames,fps)\n        return 0'
            self.assertEqual(code.count(needle), 1)
            code = code.replace(needle, f'''        apply(w,h,rgba,frames,fps)
        import socket, errno
        import json
        def attempt(action):
            try:
                action()
                return 0
            except OSError as e:
                return e.errno
        def connect():
            with socket.socket() as connection:
                connection.settimeout(.5)
                connection.connect(("127.0.0.1", {port}))
        result = [
            attempt(lambda: Path({str(sentinel)!r}).read_bytes()),
            attempt(lambda: Path({str(write_target)!r}).write_bytes(b"write probe")),
            attempt(lambda: Path({str(stage_write)!r}).write_bytes(b"write probe")),
            attempt(connect),
        ]
        print(json.dumps(result), file=sys.stderr)
        return 0''')
            script.write_text(code)
            opts = dict(cwd=stage, env=frei0r_local._env(stage), input=original, capture_output=True, timeout=4)
            bare = subprocess.run([sys.executable, "-I", "-S", "-B", str(script), "8", "8"], **opts)
            self.assertEqual((bare.returncode, bare.stdout, bare.stderr), (0, expected, b"[0, 0, 0, 0]\n"))
            peer, _ = listener.accept()
            peer.close()
            write_target.unlink()
            stage_write.unlink()
            confined = subprocess.run(frei0r_seatbelt.wrap(stage, ["8", "8"]), **opts)
            self.assertEqual((confined.returncode, confined.stdout), (0, expected), confined.stderr)
            import json
            denied = json.loads(confined.stderr)
            self.assertEqual(len(denied), 4)
            self.assertTrue(all(code in (errno.EPERM, errno.EACCES) for code in denied), denied)
            self.assertEqual(sentinel.read_bytes(), known)
            self.assertFalse(write_target.exists())
            self.assertFalse(stage_write.exists())
            with self.assertRaises(TimeoutError):
                listener.accept()


if __name__ == "__main__":
    unittest.main()
