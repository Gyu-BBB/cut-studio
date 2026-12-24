"""Static fixtures only; no compiler, vendor package or plug-in execution."""
import contextlib
import io
import json
import os
from pathlib import Path
import plistlib
import struct
import tempfile
import unittest
from unittest import mock

import audio_plugin_selection as selection
from audio_plugin_preflight import DIR_FLAGS


def header(cpu=0x0100000C):
    # A bounded fake MH_BUNDLE + one 8-byte command, sufficient for existing
    # header metadata inspection. It cannot execute and is not a plug-in.
    return struct.pack("<IIIIIIIIII", 0xfeedfacf, cpu, 0, 8, 1, 8, 0, 0, 0, 8)


class SelectionTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.fd = os.open(self.root, DIR_FLAGS)
        self.addCleanup(os.close, self.fd)
        self.name = "Fixture.vst3"
        self.bundle = self.root / "VST3" / self.name
        self.binary = self.bundle / "Contents" / "MacOS" / "Fixture"
        self.binary.parent.mkdir(parents=True)
        self.binary.write_bytes(header())
        self.binary.chmod(0o600)
        self.manifest = self.bundle / "Contents" / "Info.plist"
        self.manifest.write_bytes(plistlib.dumps({"CFBundleExecutable": "Fixture",
                                                  "CFBundleShortVersionString": "1.0"}))
        self.resource = self.bundle / "Contents" / "Resources" / "model.dat"
        self.resource.parent.mkdir()
        self.resource.write_bytes(b"test-resource")

    def prepare(self, expected=None):
        return selection.prepare_at(self.fd, "vst3", self.name, expected)

    def test_bound_receipt_and_same_size_resource_change(self):
        first = self.prepare()
        self.assertEqual(first["state"], "prepared")
        self.assertEqual(first["fileCount"], 3)
        self.assertEqual(first["totalFileBytes"], sum(p.stat().st_size for p in (self.binary, self.manifest, self.resource)))
        self.assertTrue(first["arm64HeaderPresent"])
        self.assertFalse(first["signatureVerified"])
        self.assertFalse(first["workerExecuted"])
        self.assertFalse(first["runtimeDependenciesVerified"])
        self.assertNotIn("model.dat", json.dumps(first))
        self.assertNotIn(str(self.root), json.dumps(first))
        self.assertEqual(self.prepare(first["inventorySHA256"])["state"], "matched")
        self.resource.write_bytes(b"test-RESOURCe")
        self.assertEqual(self.resource.stat().st_size, len(b"test-resource"))
        changed = self.prepare(first["inventorySHA256"])
        self.assertEqual(changed["state"], "changed")
        self.assertNotEqual(changed["inventorySHA256"], first["inventorySHA256"])

    def test_manifest_binary_permission_and_empty_directory_changes(self):
        expected = self.prepare()["inventorySHA256"]
        self.manifest.write_bytes(plistlib.dumps({"CFBundleExecutable": "Fixture",
                                                  "CFBundleShortVersionString": "2.0"}))
        self.assertEqual(self.prepare(expected)["state"], "changed")
        new = self.prepare()
        self.binary.write_bytes(header(0x01000007))
        changed = self.prepare(new["inventorySHA256"])
        self.assertFalse(changed["arm64HeaderPresent"])
        self.assertEqual(changed["state"], "changed")
        self.binary.chmod(0o700)
        self.assertEqual(self.prepare(changed["inventorySHA256"])["state"], "changed")
        new = self.prepare()
        (self.bundle / "Contents" / "Empty").mkdir()
        self.assertEqual(self.prepare(new["inventorySHA256"])["state"], "changed")

    def test_symlink_hardlink_and_invalid_selection_refused(self):
        outside = self.root / "outside"
        outside.write_bytes(b"do not read")
        link = self.resource.parent / "link"
        link.symlink_to(outside)
        with self.assertRaises(ValueError):
            self.prepare()
        link.unlink()
        os.link(outside, link)
        with self.assertRaises(ValueError):
            self.prepare()
        link.unlink()
        for name in ("../Fixture.vst3", "Fixture.component", "VST3/Fixture.vst3"):
            with self.assertRaises(ValueError):
                selection.prepare_at(self.fd, "vst3", name)
        with self.assertRaises(ValueError):
            self.prepare("anything")

    def test_budget_and_detect_change_during_metadata_inspection(self):
        with mock.patch.object(selection, "MAX_TOTAL_BYTES", 5), self.assertRaises(ValueError):
            self.prepare()
        with mock.patch.object(selection, "MAX_ENTRIES", 3), self.assertRaises(ValueError):
            self.prepare()
        with mock.patch.object(selection, "MAX_DEPTH", 1), self.assertRaises(ValueError):
            self.prepare()
        original = selection.preflight._inspect_at
        def mutate(rootfd, kind, name):
            result = original(rootfd, kind, name)
            self.resource.write_bytes(b"changed")
            return result
        with mock.patch.object(selection.preflight, "_inspect_at", side_effect=mutate), self.assertRaises(ValueError):
            self.prepare()

    def test_au_scope_is_separate_and_renamed_or_added_file_changes_pin(self):
        first = self.prepare()
        (self.root / "Components").mkdir()
        target = self.root / "Components" / "Fixture.component"
        self.bundle.rename(target)
        receipt = selection.prepare_at(self.fd, "au", target.name)
        self.assertEqual(receipt["format"], "au")
        self.assertNotEqual(receipt["inventorySHA256"], first["inventorySHA256"])
        self.assertEqual(selection.prepare_at(self.fd, "au", target.name, receipt["inventorySHA256"])["state"], "matched")
        data = target / "Contents" / "Resources"
        (data / "model.dat").rename(data / "renamed.dat")
        changed = selection.prepare_at(self.fd, "au", target.name, receipt["inventorySHA256"])
        self.assertEqual(changed["state"], "changed")
        (data / "added.dat").write_bytes(b"")
        self.assertEqual(selection.prepare_at(self.fd, "au", target.name, changed["inventorySHA256"])["state"], "changed")

    def test_cli_state_exit_and_no_private_error(self):
        with mock.patch.object(selection, "prepare", side_effect=lambda kind, name, expected: self.prepare(expected)):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(selection.main(["vst3", self.name]), 0)
            expected = json.loads(output.getvalue())["inventorySHA256"]
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(selection.main(["vst3", self.name, "--expect", expected]), 0)
            self.resource.write_bytes(b"changed")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(selection.main(["vst3", self.name, "--expect", expected]), 1)
            self.assertEqual(json.loads(output.getvalue())["state"], "changed")
        with mock.patch.object(selection, "prepare", side_effect=OSError("/private/path")):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(selection.main(["vst3", self.name]), 2)
            self.assertNotIn("/private", output.getvalue())
            self.assertEqual(json.loads(output.getvalue())["state"], "refused")


if __name__ == "__main__":
    unittest.main()
