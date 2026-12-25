"""Archive contract: v2 known native helper closure, not a runtime installer."""
import json
from pathlib import Path
import stat
import tempfile
import unittest
import zipfile

import offline_source_package as package


class OfflineSourceContract(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.files={name:b'fixture' for name in package.required_sources(package.FORMAT,{})}
        self.files[package.LAUNCHER]=b'#!/bin/zsh\n'+package.GUARD+b'\n'

    def archive(self,files,format_id=package.FORMAT,symlink=None):
        output=self.root/'fixture.zip'
        metadata={'format':format_id,'revision':'a'*40,
                  'files':{k:package.sha(v) for k,v in files.items()}}
        members={**files,package.MANIFEST:json.dumps(metadata).encode()}
        with zipfile.ZipFile(output,'w') as target:
            for name,body in members.items():
                info=zipfile.ZipInfo(name)
                info.create_system=3
                info.external_attr=((stat.S_IFLNK if name==symlink else stat.S_IFREG)|0o644)<<16
                target.writestr(info,body)
        return output

    def test_v2_installs_private_native_source_without_runtime(self):
        source=self.archive(self.files)
        dest=self.root/'isolated source'
        manifest=package.install(source,dest)
        self.assertEqual(manifest['format'],package.FORMAT)
        self.assertEqual(stat.S_IMODE((dest/'native').stat().st_mode),0o700)
        for name in package.NATIVE_SOURCES:
            self.assertEqual((dest/name).read_bytes(),self.files[name])
            self.assertEqual(stat.S_IMODE((dest/name).stat().st_mode),0o600)
        self.assertFalse((dest/'.native-tone-local-v1').exists())
        self.assertFalse((dest/'data').exists())
        with self.assertRaises(FileExistsError):package.install(source,dest)

    def test_legacy_archive_remains_readable_without_native_claim(self):
        old={name:self.files[name] for name in package.CORE}
        dest=self.root/'legacy'
        manifest=package.install(self.archive(old,package.LEGACY_FORMAT),dest)
        self.assertEqual(manifest['format'],package.LEGACY_FORMAT)
        self.assertFalse((dest/'native').exists())
        with self.assertRaises(ValueError):package.checked(self.archive(self.files,package.LEGACY_FORMAT))

    def test_missing_mandatory_worker_or_conditional_adapter_refused(self):
        dest=self.root/'refuse'
        for name in ('native/tone_copy.c','native_tone.py'):
            with self.subTest(name=name):
                files={k:v for k,v in self.files.items() if k!=name}
                with self.assertRaises(ValueError):package.install(self.archive(files),dest)
                self.assertFalse(dest.exists())
        for entry,adapter in package.NATIVE_ADAPTERS.items():
            parsers=package.ADAPTER_BROWSER_SOURCES[entry]
            good={**self.files,entry:b'fixture python',adapter:b'fixture cjs',
                  **{parser:b'fixture js' for parser in parsers}}
            package.checked(self.archive(good))
            for missing in (entry,adapter,*sorted(parsers)):
                with self.subTest(missing=missing):
                    files={name:v for name,v in good.items() if name!=missing}
                    with self.assertRaises(ValueError):package.install(self.archive(files),dest)
                    self.assertFalse(dest.exists())

    def test_optional_staged_audio_loader_direct_source_closure(self):
        # Top-level Python source is already included by the existing
        # source whitelist; the optional CLI now has a conditional closure.
        for name in package.AUDIO_STATIC_LOADER_SOURCES:
            self.assertTrue(package.safe_name(name))
        previous={**self.files,'mcp_approved_audio_plugin_selection.py':b'old metadata only'}
        package.checked(self.archive(previous))
        good={**self.files,**{n:b'fixture python' for n in package.AUDIO_STATIC_LOADER_SOURCES}}
        package.checked(self.archive(good))
        for missing in package.AUDIO_STATIC_LOADER_SOURCES-{package.AUDIO_STATIC_LOADER_ENTRY}:
            with self.subTest(missing=missing):
                files={k:v for k,v in good.items() if k!=missing}
                with self.assertRaises(ValueError):
                    package.checked(self.archive(files))

    def test_native_allowlist_rejects_binary_unknown_nested_and_traversal(self):
        dest=self.root/'refuse'
        for name in ('native/worker','native/receipt.json','native/invert0r.so',
                     'native/extra.swift','native/../server.py',
                     'native/premiere-cut-handoff/panel.js',
                     '/native/tone_copy.c','native\\tone_copy.c'):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    package.install(self.archive({**self.files,name:b'extra'}),dest)
                self.assertFalse(dest.exists())
        with self.assertRaises(ValueError):
            package.install(self.archive(self.files,symlink='native/tone_copy.c'),dest)
        self.assertFalse(dest.exists())
