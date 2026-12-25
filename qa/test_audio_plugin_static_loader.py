"""Local temporary non-executable byte fixtures; no SDK, media, or subprocess."""
import builtins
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
import audio_plugin_static_loader as loader
from audio_plugin_preflight import DIR_FLAGS
from mcp_approved_audio_plugin_selection import ApprovedAudioPluginSelectionStore
from mcp_read_store import ReadFault

TOKEN = 'a' * 32
NAME = 'Fixture.vst3'
SYSTEM = '/usr/lib/libSystem.B.dylib'
LOCAL = '@loader_path/../Frameworks/Helper.dylib'


def dylib(command, value):
    raw = value.encode('ascii') + b'\0'
    size = (24 + len(raw) + 7) // 8 * 8
    return struct.pack('<IIIIII', command, size, 24, 0, 0, 0) + raw + bytes(size-24-len(raw))


def binary(commands=(), kind=8, cpu=loader.ARM64, subtype=0):
    # Header/command data only: no code/sections, cannot load or execute.
    commands = [struct.pack('<II16s', 0x1b, 24, bytes(16)), *commands]
    table = b''.join(commands)
    return struct.pack('<IIIIIIII', 0xfeedfacf, cpu, subtype, kind, len(commands), len(table), 0, 0) + table


def fat(arm, intel):
    # Two non-executable metadata slices aligned to 8 bytes.
    first = 48; second = (first + len(arm) + 7) // 8 * 8
    return (struct.pack('>II', 0xcafebabe, 2)
            + struct.pack('>IIIII', loader.ARM64, 0, first, len(arm), 3)
            + struct.pack('>IIIII', 0x01000007, 0, second, len(intel), 3)
            + arm + bytes(second - first - len(arm)) + intel)


class StaticLoaderTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name) / 'data'
        self.root.mkdir(mode=0o700)
        (self.root / 'projects').mkdir(mode=0o700)
        self.imports = self.root / 'mcp-media-import'
        self.imports.mkdir(mode=0o700)
        self.stage = self.imports / (TOKEN + '.plugin-selection')
        self.stage.mkdir(mode=0o700)
        folder = self.stage / 'VST3'
        folder.mkdir(mode=0o700)
        self.bundle = folder / NAME
        self.main = self.bundle / 'Contents/MacOS/Fixture'
        self.main.parent.mkdir(parents=True, mode=0o700)
        self.main.write_bytes(binary((dylib(0xc, SYSTEM),)))
        self.main.chmod(0o600)
        self.manifest = self.bundle / 'Contents/Info.plist'
        self.manifest.write_bytes(plistlib.dumps({'CFBundleExecutable':'Fixture'}))
        self.manifest.chmod(0o600)
        self.support = self.bundle / 'Contents/Frameworks/Helper.dylib'
        self.resource = self.bundle / 'Contents/Resources/no-music-data'
        self.resource.parent.mkdir(mode=0o700)
        self.resource.write_bytes(b'metadata only')
        self.resource.chmod(0o600)

    def prepare(self):
        fd = os.open(self.stage, DIR_FLAGS)
        try:
            return selection.prepare_at(fd, 'vst3', NAME)['inventorySHA256']
        finally:
            os.close(fd)

    def store(self, expected=None):
        store = ApprovedAudioPluginSelectionStore(str(self.root), (TOKEN,'vst3',NAME,expected or self.prepare()))
        self.addCleanup(store.close)
        return store

    def local(self):
        self.main.write_bytes(binary((dylib(0xc, SYSTEM), dylib(0xc, LOCAL))))
        self.support.parent.mkdir(mode=0o700)
        self.support.write_bytes(binary((dylib(0xd,'@loader_path/Helper.dylib'),
                                        dylib(0xc,'/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')), kind=6))
        self.support.chmod(0o600)

    def snapshot(self):
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}

    def assert_block(self, code):
        with self.assertRaisesRegex(ReadFault, code):
            self.store().assess_static_loader(TOKEN)

    def test_exact_private_selection_declared_graph_and_unchanged_legacy(self):
        self.local()
        before = self.snapshot()
        store = self.store()
        with mock.patch('subprocess.Popen', side_effect=AssertionError('no process launch')), \
             mock.patch('offline_runtime_manifest.inspect', side_effect=AssertionError('no developer tool')):
            original_import = builtins.__import__
            def without_optional(name, *args, **kwargs):
                if name == 'audio_plugin_static_loader':
                    raise ImportError('optional diagnostic absent')
                return original_import(name, *args, **kwargs)
            with mock.patch('builtins.__import__', side_effect=without_optional):
                old = store.assess(TOKEN)
            result = store.assess_static_loader(TOKEN)
        self.assertNotIn('staticLoader', old)
        self.assertEqual(result, {'schema':loader.SCHEMA,'declaredMachOBinaries':2,'bundleLocalLoadEdges':1,
            'allowedSystemLoadDeclarations':2,'declaredArm64DependencyClosureMatched':True,
            'runtimeDependenciesVerified':False,'dynamicLoadingVerified':False,'hostContextVerified':False,
            'signatureVerified':False,'workerExecuted':False,'hostingEnabled':False,'projectWritten':False,
            'inventoryMatched':True,'privateStaging':True,'format':'vst3'})
        self.assertEqual(before, self.snapshot())
        for value in (NAME,TOKEN,str(self.root),LOCAL,SYSTEM):
            self.assertNotIn(value,json.dumps(result))

    def test_universal_arm64_slice_and_no_unsupported_subtype(self):
        self.main.write_bytes(fat(binary((dylib(0xc,SYSTEM),)), binary(cpu=0x01000007)))
        result = self.store().assess_static_loader(TOKEN)
        self.assertEqual(result['declaredMachOBinaries'],1)
        wrong_subtype = bytearray(fat(binary(),binary(cpu=0x01000007)))
        struct.pack_into('>I',wrong_subtype,12,2)
        self.main.write_bytes(wrong_subtype)
        self.assert_block('AUDIO_STATIC_LOADER_INVALID')
        for cpu, subtype in ((0x01000007,0),(loader.ARM64,2)):
            self.main.write_bytes(binary(cpu=cpu,subtype=subtype))
            self.assert_block('AUDIO_STATIC_LOADER_ARM64_REQUIRED')

    def test_external_host_context_and_unknown_declarations_refused(self):
        for path, code in (
            ('/opt/vendor/libfoo.dylib','AUDIO_STATIC_LOADER_EXTERNAL_DEPENDENCY'),
            ('/usr/lib/../tmp/x','AUDIO_STATIC_LOADER_EXTERNAL_DEPENDENCY'),
            ('@loader_path/../../../../outside.dylib','AUDIO_STATIC_LOADER_EXTERNAL_DEPENDENCY'),
            ('@loader_path/NotThere.dylib','AUDIO_STATIC_LOADER_UNMATCHED_DEPENDENCY'),
            ('@rpath/libfoo.dylib','AUDIO_STATIC_LOADER_HOST_CONTEXT_REQUIRED'),
            ('@executable_path/libfoo.dylib','AUDIO_STATIC_LOADER_HOST_CONTEXT_REQUIRED')):
            with self.subTest(path=path):
                self.main.write_bytes(binary((dylib(0xc,path),)))
                self.assert_block(code)
        for cmd, code in ((loader.LC_RPATH,'AUDIO_STATIC_LOADER_HOST_CONTEXT_REQUIRED'),
                         (loader.LC_DYLD_ENVIRONMENT,'AUDIO_STATIC_LOADER_UNSUPPORTED_COMMAND'),
                         (0x80000035,'AUDIO_STATIC_LOADER_UNSUPPORTED_COMMAND')):
            self.main.write_bytes(binary((struct.pack('<II',cmd,8),)))
            self.assert_block(code)

    def test_raw_loader_components_require_pinned_directories_without_escape_reentry(self):
        self.local()
        # These names formerly normalized to the exact approved library but
        # a missing/non-directory intermediate is not traversable.
        for path, code in (
            ('@loader_path/../Frameworks/nonexistent/../Helper.dylib','AUDIO_STATIC_LOADER_UNMATCHED_DEPENDENCY'),
            ('@loader_path/../Frameworks/Helper.dylib/../Helper.dylib','AUDIO_STATIC_LOADER_UNMATCHED_DEPENDENCY'),
            ('@loader_path/../../../__cut_studio_bound_plugin__/Contents/Frameworks/Helper.dylib',
             'AUDIO_STATIC_LOADER_EXTERNAL_DEPENDENCY')):
            with self.subTest(path=path):
                self.main.write_bytes(binary((dylib(0xc,path),)))
                self.assert_block(code)
        # A real pinned directory can legitimately be traversed and exited.
        (self.support.parent / 'Nested').mkdir(mode=0o700)
        for path in (LOCAL, '@loader_path/../Frameworks/Nested/../Helper.dylib',
                     '@loader_path/../Frameworks/./Helper.dylib'):
            with self.subTest(path=path):
                self.main.write_bytes(binary((dylib(0xc,path),)))
                self.assertEqual(self.store().assess_static_loader(TOKEN)['bundleLocalLoadEdges'],1)

    def test_missing_nonbinary_dependency_and_unreached_binary(self):
        self.local()
        self.support.write_bytes(b'not a Mach-O binary')
        self.assert_block('AUDIO_STATIC_LOADER_UNMATCHED_DEPENDENCY')
        self.support.write_bytes(binary((dylib(0xd,'@loader_path/Helper.dylib'),),kind=6))
        self.main.write_bytes(binary((dylib(0xc,SYSTEM),)))
        self.assert_block('AUDIO_STATIC_LOADER_UNREACHED_BINARY')

    def test_bad_command_size_count_or_alternate_dylib_encoding(self):
        original = binary((dylib(0xc,SYSTEM),))
        for offset,new in ((16,4),(20,8),(36,7),(60,0xfffffff8)):
            malformed = bytearray(original)
            struct.pack_into('<I', malformed, offset, new)
            self.main.write_bytes(malformed)
            # If the original header inspector catches first, it gives its
            # existing generic fixed error. No acceptance or fallback.
            with self.assertRaises(ValueError):
                self.store().assess_static_loader(TOKEN)
        alt = bytearray(dylib(0xc,SYSTEM)); struct.pack_into('<I',alt,12,0x1a741800)
        self.main.write_bytes(binary((alt,)))
        self.assert_block('AUDIO_STATIC_LOADER_UNSUPPORTED_COMMAND')

    def test_stale_approval_never_dispatches_loader_and_wrong_token_refused(self):
        digest = self.prepare()
        store = self.store(digest)
        self.resource.write_bytes(b'same-size abc')
        with mock.patch('audio_plugin_static_loader.audit_selected', side_effect=AssertionError('must not parse')):
            with self.assertRaisesRegex(ReadFault,'AUDIO_PLUGIN_SELECTION_INVALID_OR_CHANGED'):
                store.assess_static_loader(TOKEN)
            with self.assertRaisesRegex(ReadFault,'AUDIO_PLUGIN_SELECTION_NOT_APPROVED'):
                store.assess_static_loader('b'*32)
        # Existing package root/single-sibling constraints also hold.
        self.resource.write_bytes(b'metadata only')
        (self.stage / 'VST3' / 'Other.vst3').mkdir()
        with self.assertRaisesRegex(ReadFault,'AUDIO_PLUGIN_SELECTION_INVALID_OR_CHANGED'):
            store.assess_static_loader(TOKEN)

    def test_unsupported_local_binary_role_cycle_and_change_during_audit(self):
        self.local()
        self.support.write_bytes(binary(kind=8))
        self.assert_block('AUDIO_STATIC_LOADER_UNMATCHED_DEPENDENCY')
        self.support.write_bytes(binary((dylib(0xd,'@loader_path/Helper.dylib'),
            dylib(0xc,'@loader_path/../MacOS/Fixture')),kind=6))
        self.assert_block('AUDIO_STATIC_LOADER_HOST_CONTEXT_REQUIRED')
        self.support.write_bytes(binary((dylib(0xd,'@loader_path/Helper.dylib'),),kind=6))
        store = self.store()
        original = loader.audit_selected
        def changed(*args):
            result = original(*args)
            self.resource.write_bytes(b'changed-data!')
            return result
        with mock.patch('audio_plugin_static_loader.audit_selected', side_effect=changed):
            with self.assertRaisesRegex(ReadFault,'AUDIO_PLUGIN_SELECTION_INVALID_OR_CHANGED'):
                store.assess_static_loader(TOKEN)

    def test_cli_uses_exact_private_approval_and_redacted_status(self):
        args = [str(self.root),TOKEN,NAME,self.prepare()]
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch('subprocess.Popen', side_effect=AssertionError('no process launch')):
            self.assertEqual(loader.main(args),0)
        obj = json.loads(out.getvalue())
        self.assertTrue(obj['declaredArm64DependencyClosureMatched'])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(loader.main(args[:-1]+['f'*64]),2)
        refusal = json.loads(out.getvalue())
        self.assertEqual(refusal['reasonCode'],'AUDIO_PLUGIN_SELECTION_INVALID_OR_CHANGED')
        self.assertFalse(refusal['hostingEnabled'])
        self.assertNotIn(str(self.root),out.getvalue())


if __name__ == '__main__':
    unittest.main()
