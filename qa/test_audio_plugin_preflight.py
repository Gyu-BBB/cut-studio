"""No product plugin is used: executable metadata of a locally compiled fixture only."""
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest

import audio_plugin_preflight as preflight


@unittest.skipUnless(sys.platform == "darwin" and os.getenv("CUT_STUDIO_QA_COMPILE_PLUGIN_HEADERS") == "1",
                     "runs only with explicit local toolchain permission")
class PluginHeaderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.root = Path(scratch.name)
        src = cls.root / "empty.c"
        src.write_text("int fixture_not_a_plugin(void) { return 42; }\n")
        for arch in ("arm64", "x86_64"):
            subprocess.run(["/usr/bin/clang", "-arch", arch, "-bundle", str(src), "-o", str(cls.root / arch)],
                           check=True, timeout=30)
        subprocess.run(["/usr/bin/lipo", "-create", str(cls.root / "arm64"), str(cls.root / "x86_64"),
                        "-output", str(cls.root / "universal")], check=True, timeout=30)

    def setUp(self):
        scratch = tempfile.TemporaryDirectory(dir=self.root)
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        self.fd = os.open(self.folder, preflight.DIR_FLAGS)
        self.addCleanup(os.close, self.fd)

    def bundle(self, fmt, compiled, xml=False):
        install_folder, suffix = preflight.FORMATS[fmt]
        name = "Cut Studio fixture" + suffix
        contents = self.folder / install_folder / name / "Contents"
        (contents / "MacOS").mkdir(parents=True)
        path = contents / "MacOS" / "Fixture"
        shutil.copyfile(self.root / compiled, path)
        # Mode 0600 further confirms this reads an object, not an executable validation.
        path.chmod(0o600)
        contents.joinpath("Info.plist").write_bytes(plistlib.dumps({
            "CFBundleExecutable": "Fixture", "CFBundleShortVersionString": "1.2.3",
            "CFBundleVersion": "345", "IgnoredPrivateFixtureProperty": "not in result",
        }, fmt=plistlib.FMT_XML if xml else plistlib.FMT_BINARY))
        return name, path

    def test_au_thin_binary_plist(self):
        name, path = self.bundle("au", "arm64")
        result = preflight._inspect_at(self.fd, "au", name)
        self.assertEqual(result["architectures"], ["arm64"])
        self.assertEqual(result["mainBinaryBytes"], path.stat().st_size)
        self.assertEqual(result["shortVersion"], "1.2.3")
        self.assertEqual(result["buildVersion"], "345")
        self.assertEqual(result["bundleLocation"], "Components/" + name)
        self.assertNotIn("fixtureproperty", str(result).lower())
        self.assertEqual(result["hosting"], "not-tested-or-enabled")

    def test_vst_universal_xml_against_installed_lipo(self):
        name, path = self.bundle("vst3", "universal", xml=True)
        independent = subprocess.check_output(["/usr/bin/lipo", "-archs", str(path)], text=True, timeout=10)
        result = preflight._inspect_at(self.fd, "vst3", name)
        self.assertEqual(result["architectures"], sorted(independent.split()))
        self.assertEqual(result["architectures"], ["arm64", "x86_64"])

    def test_regular_truncated_binary_and_incorrect_suffix_refused(self):
        name, path = self.bundle("au", "arm64")
        path.write_bytes(path.read_bytes()[:12])
        with self.assertRaises(ValueError):
            preflight._inspect_at(self.fd, "au", name)
        with self.assertRaises(ValueError):
            preflight._inspect_at(self.fd, "vst3", name)


if __name__ == "__main__":
    unittest.main()
