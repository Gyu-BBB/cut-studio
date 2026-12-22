import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import apple_au_preflight as au


def plist(rows, bundle=au.BUNDLE):
    return plistlib.dumps({"CFBundleIdentifier": bundle, "AudioComponents": rows})


def record(**overrides):
    row = {"type": "aufx", "subtype": "nbeq", "manufacturer": "appl",
           "version": 0x010100, "name": "Apple: AUNBandEQ"}
    return {**row, **overrides}


class Metadata(unittest.TestCase):
    def test_no_paths_or_fields_from_manifest_propagated(self):
        one = au._describe(plist([
            record(factoryFunction="AUNBandEQFactory"), record(manufacturer="TEST"),
            record(type="aumu"), record(subtype="nsnd")]))[0]
        self.assertEqual(one, {"type": "aufx", "subtype": "nbeq", "manufacturer": "appl",
                              "expectedName": "Apple: AUNBandEQ", "sdkConstant": "kAudioUnitSubType_NBandEQ",
                              "status": "declared", "manifestVersion": 0x010100})
        self.assertEqual(au._describe(plist([]))[0]["status"], "not-listed")
        self.assertEqual(au._describe(plist([record(version=True)]))[0]["status"], "unexpected")
        self.assertEqual(au._describe(plist([record(name="different")]))[0]["status"], "unexpected")

    def test_invalid_root_bounds_and_duplicate_refused(self):
        for raw in (b"", b"bad plist", b"x" * (au.MAX_BYTES + 1),
                    plist([record()], bundle="com.example.other"),
                    plist([record()] * (au.MAX_COMPONENTS + 1)), plist([record(), record()])):
            with self.subTest(size=len(raw)):
                with self.assertRaises((ValueError, plistlib.InvalidFileException)):
                    au._describe(raw)

    def test_unsupported_platform_never_reads_manifest(self):
        with patch.object(au.sys, "platform", "linux"), patch.object(au, "_read_system_manifest") as read:
            self.assertEqual(au.inspect()["status"], "macos-required")
            read.assert_not_called()

    def test_bad_system_manifest_reports_unavailable(self):
        with patch.object(au.sys, "platform", "darwin"), patch.object(
                au, "_read_system_manifest", return_value=b"<?xml version='1.0'?><plist>"):
            result = au.inspect()
            self.assertEqual(result["status"], "manifest-unavailable")
            self.assertEqual(result["units"], [])

    @unittest.skipUnless(sys.platform == "darwin", "macOS system manifest integration")
    def test_live_metadata_single_open_no_load_or_spawn(self):
        script = """
import json, os, sys
sys.path.insert(0, sys.argv[1])
import apple_au_preflight as au
opened = []
def audit(event, args):
    if event == 'open':
        opened.append(args[0])
    elif event.startswith(('ctypes.', 'socket.', 'subprocess.')) or event in ('os.system', 'os.exec', 'os.posix_spawn'):
        raise AssertionError(event)
sys.addaudithook(audit)
result = au.inspect()
assert result['status'] == 'inspected', result
assert result['runtimeAvailability'] == 'not-tested'
assert result['hosting'] == 'unsupported'
assert len(result['units']) == 5
assert all(u['status'] == 'declared' for u in result['units']), result
assert opened and opened[0] == str(au.MANIFEST)
assert not any(type(entry) is str for entry in opened[1:]), opened
assert os.listdir() == []
print(json.dumps(result))
"""
        with tempfile.TemporaryDirectory() as td:
            cmd = [sys.executable, "-I", "-B"]
            result = subprocess.run([*cmd, "-c", script, str(ROOT)], cwd=td, check=True,
                                    capture_output=True, encoding="utf-8", timeout=15)
            self.assertIn('static-system-metadata', result.stdout)
            bad_cli = subprocess.run([*cmd, str(ROOT / "apple_au_preflight.py"), "not-the-system-plist"],
                                     cwd=td, capture_output=True, timeout=15)
            self.assertNotEqual(bad_cli.returncode, 0)
            self.assertFalse(bad_cli.stdout)
            self.assertEqual(os.listdir(td), [])


if __name__ == "__main__":
    unittest.main()
