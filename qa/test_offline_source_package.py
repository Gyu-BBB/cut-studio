"""Archive contract: v2 known native helper closure, not a runtime installer."""
import json
from pathlib import Path
import stat
import tempfile
import unittest
import zipfile
from unittest.mock import patch

import offline_source_package as package


class OfflineSourceContract(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.files={name:b'fixture' for name in package.required_sources(package.FORMAT,{})}
        self.files[package.LAUNCHER]=b'#!/bin/zsh\n'+package.GUARD+b'\n'

    def archive(self,files,format_id=package.FORMAT,symlink=None,manifest_bytes=None):
        output=self.root/'fixture.zip'
        metadata={'format':format_id,'revision':'a'*40,
                  'files':{k:package.sha(v) for k,v in files.items()}}
        members={**files,package.MANIFEST:json.dumps(metadata).encode() if manifest_bytes is None else manifest_bytes}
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

    def test_manifest_duplicate_fields_and_nonstring_revision_refused(self):
        files=self.files;metadata={'format':package.FORMAT,'revision':'a'*40,'files':{k:package.sha(v) for k,v in files.items()}}
        raw=json.dumps(metadata).encode();first=next(iter(files));key=json.dumps(first).encode();value=json.dumps(package.sha(files[first])).encode()
        nested=raw.replace(b'"files": {',b'"files": {'+key+b': '+value+b', ',1)
        for corrupt in (raw[:-1]+b', "revision": "'+b'a'*40+b'"}',nested,
                        json.dumps({**metadata,'revision':int('1'*40)}).encode()):
            with self.subTest(corrupt=corrupt[:24]),self.assertRaises(ValueError):
                package.install(self.archive(files,manifest_bytes=corrupt),self.root/'refuse')
            self.assertFalse((self.root/'refuse').exists())

    def test_portable_case_collision_refused_before_install_or_build(self):
        for a,b in (('static/asset.js','static/ASSET.js'),('Alpha.py','alpha.py')):
            files={**self.files,a:b'fixture',b:b'fixture'}
            with self.subTest(a=a),self.assertRaises(ValueError):package.install(self.archive(files),self.root/'refuse')
            self.assertFalse((self.root/'refuse').exists())
            with patch.object(package,'tracked_sources',return_value=iter(['a'*40,*files.items()])),self.assertRaises(ValueError):
                package.build(self.root,self.root/'rejected.zip')
            self.assertFalse((self.root/'rejected.zip').exists())
        old={name:self.files[name] for name in package.CORE}
        with self.assertRaises(ValueError):package.checked(self.archive({**old,'static/a.js':b'a','static/A.js':b'b'},package.LEGACY_FORMAT))

    def test_zip_embedded_nul_name_refused_even_if_truncated_name_has_digest(self):
        # zipfile exposes a normalized filename truncated at NUL; the raw
        # member name must not be silently interpreted as the valid alias.
        files={**self.files,'static/main.jsX':b'fixture'}
        expected={**self.files,'static/main.js':b'fixture'}
        manifest=json.dumps({'format':package.FORMAT,'revision':'a'*40,
                             'files':{k:package.sha(v) for k,v in expected.items()}}).encode()
        raw=self.archive(files,manifest_bytes=manifest).read_bytes()
        self.assertEqual(raw.count(b'static/main.jsX'),2)
        corrupted=raw.replace(b'static/main.jsX',b'static/main.js\x00')
        with self.assertRaises(ValueError):package.checked_bytes(corrupted)

    def test_actual_local_html_script_and_stylesheet_floor(self):
        files={**self.files,'static/index.html':b'<link rel="stylesheet" href="/style.css"><script defer src="./main.js?v=1"></script>',
               'static/workbench.html':b'<script src="tool.js"></script><script>/* inline */</script>',
               'static/style.css':b'body{}','static/main.js':b'// main','static/tool.js':b'// tool'}
        package.checked(self.archive(files))
        for missing in ('static/style.css','static/main.js','static/tool.js'):
            bad={k:v for k,v in files.items() if k!=missing}
            # Recomputed manifest is still not proof of complete page assets.
            with self.subTest(missing=missing),self.assertRaises(ValueError):package.install(self.archive(bad),self.root/'refuse')
            self.assertFalse((self.root/'refuse').exists())
        broken={k:v for k,v in files.items() if k!='static/main.js'}
        with patch.object(package,'tracked_sources',return_value=iter(['a'*40,*broken.items()])),self.assertRaises(ValueError):
            package.build(self.root,self.root/'broken.zip')
        self.assertFalse((self.root/'broken.zip').exists())
        for html in (b'<script src="https://example.invalid/main.js"></script>',b'<script src="../main.js"></script>',
                     b'<script src="main.js" src="tool.js"></script>',b'<link rel="stylesheet">'):
            with self.assertRaises(ValueError):package.checked(self.archive({**files,'static/index.html':html}))
        old={name:self.files[name] for name in package.CORE}
        package.checked(self.archive(old,package.LEGACY_FORMAT))

    def test_authored_base_href_refused_before_check_install_or_build(self):
        files={**self.files,'static/main.js':b'// local fixture'}
        script=b'<script src="main.js"></script>'
        for base in (b'<base href="https://example.invalid/">',b'<base href="./alternate/">',b'<base href="/other/">',
                     b'<BASE HREF="">',b'<base href>',b'<base href="/" href="./alternate/">'):
            for page in (base+script,script+base):
                bad={**files,'static/index.html':page}
                with self.subTest(page=page):
                    archive=self.archive(bad)
                    with self.assertRaises(ValueError):package.checked(archive)
                    dest=self.root/'refuse'
                    with self.assertRaises(ValueError):package.install(archive,dest)
                    self.assertFalse(dest.exists())
                    with patch.object(package,'tracked_sources',return_value=iter(['a'*40,*bad.items()])),self.assertRaises(ValueError):
                        package.build(self.root,self.root/'rejected.zip')
                    self.assertFalse((self.root/'rejected.zip').exists())
        good={**files,'static/index.html':b'<base target="_self">'+script}
        package.checked(self.archive(good))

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
