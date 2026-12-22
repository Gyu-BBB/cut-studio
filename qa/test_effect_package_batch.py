import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import effect_packages
import server

ROOT=Path(__file__).resolve().parents[1]
VIS=(ROOT/'examples/soft-mono.cutfx.json').read_text()
AUD=(ROOT/'examples/voice-presence.cutfx.json').read_text()


class BatchTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data=Path(self.tmp.name)
        self.registry=self.data/'effect-packages-v1.json'

    def plan(self,*texts):
        return effect_packages.batch(dict(action='inspect',entries=list(texts)),self.data,server.write_json)['rows']

    def commit(self,*pairs):
        entries=[dict(manifest=text,expectedRevision=row['expectedRevision'],expectedEnabled=row['expectedEnabled'],
                      candidateRevision=row['item']['revision']) for row,text in pairs]
        return effect_packages.batch(dict(action='commit',entries=entries),self.data,server.write_json)

    def handle(self,action,**extra):
        return effect_packages.handle(dict(action=action,**extra),self.data,server.write_json,server.normalize_effects)

    def test_release_revision_conflicts_and_downgrade_authorization(self):
        self.assertEqual(self.plan(json.dumps(json.loads(VIS)|{'release':True})),[dict(action='invalid')])
        version1=json.dumps(json.loads(VIS)|{'release':1})
        version2=json.dumps(json.loads(VIS)|{'release':2})
        self.handle('install',manifest=version1)
        conflict=json.dumps(json.loads(VIS)|{'release':1,'name':'Conflicting Recipe'})
        self.assertEqual(self.plan(conflict)[0]['action'],'release-conflict')
        row=self.plan(version2)[0]
        self.assertEqual(row['installedRelease'],1)
        self.assertEqual(self.commit((row,version2)),dict(installed=0,updated=1))
        row=self.plan(version1)[0]
        self.assertEqual(row['action'],'rollback')
        before=self.registry.read_bytes()
        with self.assertRaisesRegex(ValueError,'변경 없이 중단'):
            self.commit((row,version1))
        self.assertEqual(self.registry.read_bytes(),before)
        self.assertEqual(self.plan(VIS)[0]['action'],'rollback')
        restored=effect_packages.batch(dict(action='commit',entries=[dict(manifest=version1,
            expectedRevision=row['expectedRevision'],expectedEnabled=row['expectedEnabled'],
            candidateRevision=row['item']['revision'],allowRollback=True)]),self.data,server.write_json)
        self.assertEqual(restored,dict(installed=0,updated=1))
        self.assertEqual(self.handle('list')['items'][0]['release'],1)

    def test_mixed_rows_update_and_atomic_failure(self):
        first, invalid, later=self.plan(VIS,'{',AUD)
        self.assertEqual([r['action'] for r in (first,invalid,later)],['install','invalid','install'])
        self.assertFalse(self.registry.exists())
        self.assertEqual(self.commit((first,VIS)),dict(installed=1,updated=0))
        visual=self.handle('list')['items'][0]
        self.handle('set-enabled',id=visual['id'],revision=visual['revision'],enabled=True)
        changed=json.dumps(json.loads(VIS)|{'name':'Soft Mono Revision'})
        update,noop,other=self.plan(changed,changed,AUD)
        self.assertEqual([r['action'] for r in (update,noop,other)],['collision','collision','install'])
        update,other=self.plan(changed,AUD)
        self.assertEqual(self.plan(VIS)[0]['action'],'unchanged')
        self.assertEqual(update['action'],'update')
        # Inject an ordinary filesystem failure before the atomic rename, not a package program.
        original=self.registry.read_bytes()
        with patch.object(server.os,'replace',side_effect=OSError('synthetic storage fault')):
            with self.assertRaises(OSError):
                self.commit((update,changed),(other,AUD))
        self.assertEqual(self.registry.read_bytes(),original)
        self.assertEqual(list(self.data.iterdir()),[self.registry])
        self.assertTrue(self.handle('list')['items'][0]['enabled'])
        self.assertEqual(self.commit((update,changed),(other,AUD)),dict(installed=1,updated=1))
        new=self.handle('list')['items']
        self.assertEqual([r['enabled'] for r in new],[False,False])
        self.assertEqual(new[0]['name'],'Soft Mono Revision')
        self.assertEqual(new[1]['contract'],'audio-clip')

    def test_catalog_sync_failure_prevents_publication_and_cleans_stage(self):
        def stage(action, **extra):
            return effect_packages.handle(dict(action=action, **extra), self.data,
                                          server.write_effect_registry, server.normalize_effects)

        stage('install', manifest=VIS)
        visual = stage('list')['items'][0]
        stage('set-enabled', id=visual['id'], revision=visual['revision'], enabled=True)
        old = self.registry.read_bytes()
        project = self.data / 'synthetic.cutstudio.json'
        media = self.data / 'synthetic-source.dat'
        project.write_bytes(b'{"name":"synthetic project"}')
        media.write_bytes(b'synthetic source')
        changed = json.dumps(json.loads(VIS) | {'name':'Synced Revision'})
        rows = self.plan(changed, AUD)
        request = dict(action='commit', entries=[
            dict(manifest=text, expectedRevision=row['expectedRevision'],
                 expectedEnabled=row['expectedEnabled'], candidateRevision=row['item']['revision'])
            for row, text in zip(rows, (changed, AUD), strict=True)])
        real_sync = os.fsync
        def validate_flushed_file(fd):
            # The server intentionally opens the staging descriptor write-only.
            # Inspect its visible temporary file from this test fixture only.
            self.assertGreater(os.fstat(fd).st_size, len(old))
            tmp, = self.data.glob('.effect-packages-v1.json.*')
            items = json.loads(tmp.read_bytes())
            self.assertEqual({r['manifest']['name'] for r in items.values()},
                             {'Synced Revision', json.loads(AUD)['name']})
            self.assertEqual(self.registry.read_bytes(), old)

        def fail_sync(fd):
            validate_flushed_file(fd)
            raise OSError('synthetic staged-data I/O fault')

        with patch.object(server.os,'fsync',side_effect=fail_sync), patch.object(server.os,'replace') as rename:
            with self.assertRaisesRegex(ValueError, '이전 목록은 유지'):
                effect_packages.batch(request,self.data,server.write_effect_registry)
            rename.assert_not_called()
        self.assertEqual(self.registry.read_bytes(), old)
        self.assertEqual(set(self.data.iterdir()), {self.registry, project, media})
        self.assertEqual(project.read_bytes(), b'{"name":"synthetic project"}')
        self.assertEqual(media.read_bytes(), b'synthetic source')
        self.assertTrue(stage('list')['items'][0]['enabled'])

        def allow_sync(fd):
            validate_flushed_file(fd)
            return real_sync(fd)

        with patch.object(server.os,'fsync',side_effect=allow_sync) as sync:
            self.assertEqual(effect_packages.batch(request,self.data,server.write_effect_registry),
                             dict(installed=1,updated=1))
            sync.assert_called_once()
        self.assertEqual([r['enabled'] for r in stage('list')['items']], [False, False])

    def test_missing_builtins_do_not_become_install_candidates(self):
        self.handle('install',manifest=VIS)
        doc=json.loads(VIS)
        doc['filters'][1]['type']='futureNativeBlur'
        untrusted=json.dumps(doc)
        missing,valid=self.plan(untrusted,AUD)
        self.assertEqual(missing,dict(action='missing',contract='visual-clip',filters=['futureNativeBlur']))
        self.assertEqual(valid['action'],'install')
        orig=self.registry.read_bytes()
        with self.assertRaises(ValueError):
            self.handle('install',manifest=untrusted)
        with self.assertRaises(ValueError):
            self.commit((valid,untrusted))
        self.assertEqual(self.registry.read_bytes(),orig)
        doc['filters'][1]['type']='https://example.invalid/plugin'
        self.assertEqual(self.plan(json.dumps(doc)),[dict(action='invalid')])
        doc['filters'][1]['type']='eq' # built-in audio, not part of the visual contract
        self.assertEqual(self.plan(json.dumps(doc))[0]['filters'],['eq'])
        self.assertEqual(self.commit((valid,AUD)),dict(installed=1,updated=0))

    def test_stale_and_race_reject_entire_batch(self):
        self.handle('install',manifest=VIS)
        changed=json.dumps(json.loads(VIS)|{'name':'New Soft Mono'})
        update, other=self.plan(changed,AUD)
        orig=self.registry.read_bytes()
        with self.assertRaises(ValueError):
            self.commit((update,VIS),(other,AUD))
        self.assertEqual(self.registry.read_bytes(),orig)
        installed=self.handle('list')['items'][0]
        self.handle('set-enabled',id=installed['id'],revision=installed['revision'],enabled=True)
        orig=self.registry.read_bytes()
        with self.assertRaises(ValueError):
            self.commit((update,changed),(other,AUD))
        self.assertEqual(self.registry.read_bytes(),orig)
        update,other=self.plan(changed,AUD)
        def try_commit():
            try:return self.commit((update,changed),(other,AUD))
            except ValueError:return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:try_commit(),range(2)))
        self.assertEqual(results.count(dict(installed=1,updated=1)),1)
        self.assertEqual(results.count(None),1)
        self.assertEqual(len(self.handle('list')['items']),2)


if __name__=='__main__':
    unittest.main()
