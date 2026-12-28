"""Synthetic static preflight; no Apple tools, runtime, or installer executed."""
import hashlib
import io
import json
from pathlib import Path
import stat
import tempfile
import unittest
import zipfile

import offline_install_preflight as preflight
import offline_source_package as source
from qa.test_offline_runtime_manifest import ManifestQA


class InstallPreflightQA(unittest.TestCase):
    def test_combined_gate(self):
        fixture = ManifestQA()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        raw, pin, runner, calls = fixture.deployment_fixture()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            archive = root/'source.zip'; manifest = root/'manifest.json'
            files = {name:b'fixture' for name in source.required_sources(source.FORMAT,{})}
            files['VERSION'] = b'0.191.0\n'
            files[source.LAUNCHER] = b'#!/bin/zsh\n'+source.GUARD+b'\n'
            metadata = {'format':source.FORMAT,'revision':'a'*40,
                        'files':{name:source.sha(data) for name,data in files.items()}}
            with zipfile.ZipFile(archive,'w') as z:
                for name,data in {**files, source.MANIFEST:json.dumps(metadata).encode()}.items():
                    item=zipfile.ZipInfo(name);item.create_system=3
                    item.external_attr=(stat.S_IFREG|0o644)<<16;z.writestr(item,data)
            manifest.write_bytes(raw)
            sp=hashlib.sha256(archive.read_bytes()).hexdigest()
            def check(dest='13.3.1', source_pin=sp, revision='a'*40, manifest_pin=pin):
                return preflight.preflight(archive,source_pin,revision,fixture.root,manifest,manifest_pin,dest,runner=runner)
            for dest,expected in [('13.3','declared_destination_below_floor'),('13.3.1','static_preassembly_passed')]:
                result=check(dest)
                self.assertEqual(result['status'],expected)
                self.assertEqual(result['runtime']['declared_macos_minimum'],'13.3.1')
                self.assertEqual(result['source_version'],'0.191.0')
                for key in ('assembly_created','runtime_executed','clean_mac_install_verified','redistribution_rights_verified','publishing_permitted'):
                    self.assertIs(result[key],False)
            calls.clear()
            for kwargs in ({'source_pin':'0'*64},{'revision':'b'*40},{'manifest_pin':'0'*64}):
                with self.assertRaises(ValueError): check(**kwargs)
            self.assertEqual(calls,[])
            altered=json.loads(raw)
            altered['entries']['ffprobe']['path']='other/ffprobe'
            changed=json.dumps(altered).encode()
            manifest.write_bytes(changed)
            with self.assertRaisesRegex(ValueError,'adjacent'):
                check(manifest_pin=hashlib.sha256(changed).hexdigest())
            self.assertEqual(calls,[])
            self.assertEqual(set(p.name for p in root.iterdir()),{'source.zip','manifest.json'})
            self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(),sp)

    def test_portable_runtime_ancestors(self):
        preflight.portable_declared_paths(['bin/python','bin/ffmpeg','bin/ffprobe'])
        for names in (['Bin/python','bin/ffmpeg'],['lib/Café','lib/Cafe\u0301'],['lib/A','lib/a']):
            with self.assertRaises(ValueError):preflight.portable_declared_paths(names)


if __name__=='__main__':unittest.main()
