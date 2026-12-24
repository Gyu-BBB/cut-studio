"""Actual SDK stdio with one operator-staged synthetic non-executable package."""
import asyncio
import json
import os
from pathlib import Path
import plistlib
import tempfile
import unittest

import audio_plugin_selection as native
from audio_plugin_preflight import DIR_FLAGS
from test_audio_plugin_selection import header
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client

FLAG = "--approve-audio-plugin-selection"
TOOL = "get_approved_audio_plugin_selection"
TOKEN = "a" * 32
NAME = "Private-Fixture.vst3"


class AudioPluginSelectionSDK(unittest.TestCase):
    def test_real_exact_staged_inventory(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "data"
            root.mkdir(mode=0o700)
            (root / "projects").mkdir(mode=0o700)
            stage = root / "mcp-media-import"
            stage.mkdir(mode=0o700)
            approved = stage / (TOKEN + ".plugin-selection")
            approved.mkdir(mode=0o700)
            install = approved / "VST3"
            install.mkdir(mode=0o700)
            bundle = install / NAME
            binary = bundle / "Contents" / "MacOS" / "Fixture"
            binary.parent.mkdir(parents=True)
            binary.write_bytes(header())
            binary.chmod(0o600)
            meta = bundle / "Contents" / "Info.plist"
            meta.write_bytes(plistlib.dumps({"CFBundleExecutable": "Fixture", "CFBundleShortVersionString": "12.3.4"}))
            resource = bundle / "Contents" / "Resources" / "private-data"
            resource.parent.mkdir()
            resource.write_bytes(b"non-executable-data")
            resource.chmod(0o600)
            fd = os.open(approved, DIR_FLAGS)
            try:
                selection = native.prepare_at(fd, "vst3", NAME)
            finally:
                os.close(fd)
            digest = selection["inventorySHA256"]
            expected = {
                "kind": "approved_audio_plugin_selection", "format": "vst3",
                "fileCount": selection["fileCount"], "totalFileBytes": selection["totalFileBytes"],
                "architectures": selection["architectures"], "arm64HeaderPresent": selection["arm64HeaderPresent"],
                "inventoryMatched": True, "privateStaging": True, "workerExecuted": False,
                "signatureVerified": False, "runtimeDependenciesVerified": False,
                "extendedAttributesIncluded": False, "hostingEnabled": False, "projectWritten": False,
            }

            async def exercise():
                async with stdio_client(parameters(root)) as (recv, send):
                    async with ClientSession(recv, send, read_timeout_seconds=30) as client:
                        await client.initialize()
                        self.assertNotIn(TOOL, {x.name for x in (await client.list_tools()).tools})
                async with stdio_client(parameters(root, FLAG, TOKEN, "vst3", NAME, digest)) as (recv, send):
                    async with ClientSession(recv, send, read_timeout_seconds=30) as client:
                        await client.initialize()
                        tools = {x.name: x for x in (await client.list_tools()).tools}
                        self.assertEqual(set(tools), {TOOL})
                        self.assertTrue(tools[TOOL].annotations.read_only_hint)
                        self.assertFalse(tools[TOOL].annotations.open_world_hint)

                        async def call(args=None):
                            return await client.call_tool(TOOL, args if args is not None else {"approval_id": TOKEN})

                        result = await call()
                        self.assertFalse(result.is_error, result)
                        self.assertEqual(result.structured_content, expected)
                        for item in (TOKEN, digest, NAME, str(approved), "private-data", "12.3.4", "non-executable-data"):
                            self.assertNotIn(item, result.model_dump_json())
                        for args, code in (({"approval_id": "b"*32}, "AUDIO_PLUGIN_SELECTION_NOT_APPROVED"),
                                           ({"approval_id": TOKEN, "path": "/private/escape"}, "INVALID_AUDIO_PLUGIN_SELECTION_ARGUMENTS")):
                            result = await call(args)
                            self.assertTrue(result.is_error, result)
                            self.assertIn(code, result.model_dump_json())
                            self.assertNotIn("/private/escape", result.model_dump_json())
                        # Same-size bytes change, then restore. No project or media copy.
                        original = resource.read_bytes()
                        resource.write_bytes(b"x" * len(original))
                        result = await call()
                        self.assertTrue(result.is_error, result)
                        self.assertIn("AUDIO_PLUGIN_SELECTION_INVALID_OR_CHANGED", result.model_dump_json())
                        resource.write_bytes(original)
                        resource.chmod(0o666)
                        self.assertTrue((await call()).is_error)
                        resource.chmod(0o600)
                        rogue = install / "Other.vst3"
                        rogue.mkdir()
                        self.assertTrue((await call()).is_error)
                        rogue.rmdir()
                        back = resource.with_name("back")
                        resource.rename(back)
                        resource.symlink_to(back)
                        self.assertTrue((await call()).is_error)
                        resource.unlink()
                        back.rename(resource)
                        self.assertEqual((await call()).structured_content, expected)
            asyncio.run(exercise())
            self.assertEqual(resource.read_bytes(), b"non-executable-data")
            self.assertEqual(binary.read_bytes(), header())
            self.assertEqual(list((root / "projects").iterdir()), [])
            self.assertEqual(list(stage.iterdir()), [approved])


if __name__ == "__main__":
    unittest.main()
