"""Own generated sentinels only; run actual fixed Apple EQ before checking policy."""
import errno
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import apple_eq_local
import apple_au_seatbelt as isolation


class Policy(unittest.TestCase):
    def test_missing_required_sandbox_has_no_fallback(self):
        with patch.dict(os.environ, {isolation.ENV_NAME: "1"}), patch.object(
            isolation, "SANDBOX_EXEC", Path("/no-such-sandbox-exec")
        ):
            self.assertFalse(apple_eq_local.available())
            with self.assertRaises(ValueError):
                isolation.command(Path("/unused-test-stage"), ["/unused-test-worker"])

    @unittest.skipUnless(os.getenv("CUT_STUDIO_QA_DISPOSABLE_AU") == "1", "explicit SDK isolation test")
    def test_actual_apple_highpass_and_synthetic_os_denials(self):
        with tempfile.TemporaryDirectory(prefix="cut-au-seatbelt-qa-") as outside, \
             tempfile.TemporaryDirectory(prefix="cut-apple-eq-worker-") as d, socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(2)
            listener.settimeout(1)
            stage = Path(d).resolve()
            sentinel = Path(outside).resolve() / "read-sentinel"
            sentinel.write_bytes(b"generated test sentinel")
            write = sentinel.with_name("write-sentinel")
            stage_write = stage / "write-sentinel"
            port = listener.getsockname()[1]
            worker = stage / "worker"
            source = apple_eq_local.HIGHPASS_SOURCE.read_text()
            marker = "    exit(reject ? 70 : 0)"
            self.assertEqual(source.count(marker), 1)
            import json
            source = source.replace(marker, f'''    func attempt(_ path: String, _ flags: Int32) -> Int32 {{
        let fd = open(path, flags, S_IRUSR | S_IWUSR)
        if fd < 0 {{ return errno }}
        close(fd)
        return 0
    }}
    let fileRead = attempt({json.dumps(str(sentinel))}, O_RDONLY)
    let fileWrite = attempt({json.dumps(str(write))}, O_WRONLY | O_CREAT | O_EXCL)
    let stageWrite = attempt({json.dumps(str(stage_write))}, O_WRONLY | O_CREAT | O_EXCL)
    func connectFixture() -> Int32 {{
        let fd = socket(AF_INET, SOCK_STREAM, 0)
        if fd < 0 {{ return errno }}
        defer {{ close(fd) }}
        var addr = sockaddr_in()
        addr.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        addr.sin_family = sa_family_t(AF_INET)
        addr.sin_port = UInt16({port}).bigEndian
        addr.sin_addr.s_addr = inet_addr("127.0.0.1")
        let result = withUnsafePointer(to: &addr) {{
           $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {{
               connect(fd, $0, socklen_t(MemoryLayout<sockaddr_in>.size))
           }}
        }}
        return result == 0 ? 0 : errno
    }}
    let errors = [fileRead, fileWrite, stageWrite, connectFixture()]
    try FileHandle.standardError.write(contentsOf: try JSONEncoder().encode(errors))
    exit(reject ? 70 : 0)''')
            proof = Path(outside) / "fixed_test.swift"
            proof.write_text(source)
            subprocess.run(["/usr/bin/swiftc", "-module-cache-path", str(Path(outside) / "cache"),
                            "-O", str(proof), "-o", str(worker)], timeout=120, check=True)
            argv = [str(worker), "--frames", "1024", "--cutoff-hz", "120", "--render"]
            # Generated stereo Float32 impulse and silence, no project/media inputs.
            import struct
            samples = struct.pack("<ff", .15, .07) + bytes(1023 * 8)
            opts = dict(input=samples, cwd=stage, env=apple_eq_local.ENV, timeout=8, capture_output=True)
            bare = subprocess.run(argv, **opts)
            self.assertEqual(bare.returncode, 0, bare.stderr)
            self.assertEqual(json.loads(bare.stderr), [0, 0, 0, 0])
            self.assertEqual(len(bare.stdout), 8192)
            self.assertNotEqual(bare.stdout, samples)
            peer, _ = listener.accept()
            peer.close()
            write.unlink()
            stage_write.unlink()
            with patch.dict(os.environ, {isolation.ENV_NAME: "1"}):
                confined = subprocess.run(isolation.command(stage, argv), **opts)
            self.assertEqual(confined.returncode, 0, confined.stderr)
            self.assertEqual(confined.stdout, bare.stdout)
            denied = json.loads(confined.stderr)
            self.assertEqual(len(denied), 4)
            self.assertTrue(all(code in (errno.EPERM, errno.EACCES) for code in denied), denied)
            self.assertEqual(sentinel.read_bytes(), b"generated test sentinel")
            self.assertFalse(write.exists())
            self.assertFalse(stage_write.exists())
            with self.assertRaises(TimeoutError):
                listener.accept()


if __name__ == "__main__":
    unittest.main()
