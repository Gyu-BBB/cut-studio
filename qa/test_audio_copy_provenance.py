"""Loss prevention: synthetic registry and project metadata only, no media/worker."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import audio_copy_provenance as p
import project_package
import project_migration

SOURCE={'id':'source','type':'audio','name':'source.wav','width':0,'height':0,'duration':1,'hasAudio':True}
DERIVED=SOURCE|{'id':'derived','name':'derived.wav'}
RECIPE={'sourceId':'source','frames':48000,'recipeVersion':2,'gainDb':6,'centerHz':1000}
BASE={'id':'fixture','version':1,'name':'fixture','width':1280,'height':720,'fps':25,'tracks':[{'id':'audio','type':'audio'}],'clips':[],'assets':[SOURCE,DERIVED]}
def marked(key='appleEq'):
    raw=copy.deepcopy(BASE);raw['assets'][1][key]=dict(RECIPE);return raw

class LossGuards(unittest.TestCase):
    def test_package_registry_guard_before_media_open(self):
        for key in p.KEYS:
            raw=marked(key);before=copy.deepcopy(raw)
            error=p.VST3_DEPEND if key=='fixedVst3Gain' else p.APPLE_DEPEND
            with self.assertRaisesRegex(ValueError,error.split(' ')[0]):
                project_package.dependencies(raw,'unused',[],[])
            one={'assets':[raw['assets'][1]]}
            with self.assertRaises(ValueError):
                project_package.export(Path('/NEVER-CREATE.zip'),one,lambda _:self.fail('read not allowed'),{'.wav'})
            # Direct callers that stripped the JSON receipt still cannot
            # strip the registry's real receipt into a package.
            with self.assertRaises(ValueError):
                project_package.export(Path('/NEVER-CREATE.zip'),{'assets':[{'id':'derived'}]},
                    lambda _: (raw['assets'][1],None),{'.wav'})
            self.assertEqual(raw,before)
        project_package.dependencies(BASE,'unused',[],[])
        project_package.dependencies({'assets':[SOURCE|{'appleEqPcmSource':{'frames':48000,'bits':16}}],'clips':[]},'unused',[],[])

    def test_exchange_actual_validate_canonical_registry(self):
        import server
        for key in p.KEYS:
            raw=marked(key);registry={a['id']:a for a in raw['assets']}
            with patch.object(server,'read_asset',side_effect=lambda aid:(registry[aid],Path('/NEVER-OPEN.wav'))):
                # Omitting the recipe in input cannot bypass the registry guard.
                error=p.VST3_DEPEND if key=='fixedVst3Gain' else p.APPLE_DEPEND
                with self.assertRaisesRegex(ValueError,error.split(' ')[0]):server.exchange_project(BASE)
                with self.assertRaisesRegex(ValueError,error.split(' ')[0]):server.exchange_project(raw)
                # Ordinary native save/validation still preserves canonical recipe.
                self.assertEqual(server.validate(raw)['assets'][1][key],RECIPE)

    def test_relink_protects_both_endpoints_and_canonical_registry(self):
        import server
        raw=marked();registry={a['id']:a for a in raw['assets']}
        for missing in ('source','derived'):
            def read(aid):
                if aid==missing:raise FileNotFoundError
                return registry[aid],Path('/NEVER-OPEN.wav')
            with patch.object(server,'project_for_relink',return_value=copy.deepcopy(raw)),patch.object(server,'read_asset',side_effect=read),patch.object(server,'read_relink_asset_metadata',return_value=None):
                with self.assertRaisesRegex(ValueError,'Apple EQ'):
                    server.relink_copy(dict(id='fixture',mapping={missing:'replacement'}))
        # Missing source with stripped raw metadata but intact registered
        # derivative receipt must also refuse before replacement read.
        def read(aid):
            if aid=='source':raise FileNotFoundError
            return registry[aid],Path('/NEVER-OPEN.wav')
        stripped=copy.deepcopy(BASE);before=copy.deepcopy(stripped)
        with patch.object(server,'project_for_relink',return_value=stripped),patch.object(server,'read_asset',side_effect=read),patch.object(server,'read_relink_asset_metadata',return_value=None):
            with self.assertRaisesRegex(ValueError,'Apple EQ'):
                server.relink_copy(dict(id='fixture',mapping={'source':'replacement'}))
        self.assertEqual(stripped,before)
        p.reject_relink(raw['assets'],{'unrelated':'replacement'})
        with self.assertRaises(ValueError):p.reject_relink([DERIVED|{'appleEq':None}],{'unrelated':'replacement'})

    def test_same_registry_migration_exact_recipe_only(self):
        inspect=lambda _:dict(missing=[],issues=[])
        raw=marked()
        report,ready=project_migration.review(json.dumps(raw).encode(),inspect,lambda _:copy.deepcopy(raw))
        self.assertTrue(report['canCopy']);self.assertEqual(ready,raw)
        for changed in (BASE,marked('appleHighpass'),marked()|{'assets':[SOURCE,DERIVED|{'appleEq':RECIPE|{'gainDb':-6}}]}):
            report,ready=project_migration.review(json.dumps(raw).encode(),inspect,lambda _:copy.deepcopy(changed))
            self.assertFalse(report['canCopy']);self.assertIsNone(ready)

    def test_aaf_ready_rejects_canonical_recipe_without_writer(self):
        import aaf_export
        from qa.test_aaf_audio_only import project,validate,AUDIO
        raw=project()
        ordinary=aaf_export.ready(raw,validate,audio_only=True)
        self.assertTrue(ordinary['audioOnly'])
        for key in p.KEYS:
            def guarded(value):
                normalized=validate(value)
                normalized['assets'][0][key]=dict(RECIPE)
                return normalized
            with self.assertRaisesRegex(aaf_export.ExportError,'unsupported'):
                aaf_export.ready(raw,guarded,audio_only=True)
        raw['assets'][0]['appleEq']=dict(RECIPE)
        with self.assertRaisesRegex(aaf_export.ExportError,'unsupported'):
            aaf_export.ready(raw,lambda _:self.fail('raw guard bypass'),audio_only=True)

    def test_aaf_paired_pcm24_and_ordinary_export_unchanged(self):
        import server,aaf_export
        video={'id':'video','type':'video','duration':1,'hasAudio':False,'rgbVideoSource':{'fps':25,'frames':25}}
        audio=DERIVED|{'aafStereoSource':True,'aafStereoPcmSource':{'samples':48000,'bits':24}}
        raw=copy.deepcopy(BASE)
        raw['assets']=[{'id':'video'},{'id':'derived'}]
        raw['tracks']=[{'id':'v','type':'visual'},{'id':'a','type':'audio'}]
        raw['clips']=[dict(id='v1',assetId='video',kind='video',trackId='v',start=0,sourceIn=.08,duration=.12),
                      dict(id='a1',assetId='derived',kind='audio',trackId='a',start=0,sourceIn=.08,duration=.12)]
        available={'video':(video,None),'derived':(audio,None)}
        native=lambda draft:server.validate(draft,isolated_assets=copy.deepcopy(available))
        plan=aaf_export.ready(raw,native,paired_stereo=True)
        self.assertEqual(plan['tracks']['audio']['sourceBits'],[24])
        for key in p.KEYS:
            def altered(draft):
                value=native(draft);value['assets'][1][key]=dict(RECIPE);return value
            with self.assertRaisesRegex(aaf_export.ExportError,'unsupported'):
                aaf_export.ready(raw,altered,paired_stereo=True)
        self.assertEqual(aaf_export.ready(raw,native,paired_stereo=True),plan)
        with patch.object(server,'read_asset',side_effect=lambda aid:(available[aid][0],Path('/NEVER-OPEN.wav'))):
            self.assertEqual(server.exchange_project(raw)['assets'],native(raw)['assets'])

    def test_missing_derived_metadata_and_derived_replacement_refused(self):
        import server
        raw=copy.deepcopy(BASE);before=copy.deepcopy(raw)
        for key in p.KEYS:
            marked=DERIVED|{key:dict(RECIPE)}
            def read(aid):
                if aid=='derived':raise FileNotFoundError
                if aid=='source':return SOURCE,Path('/NEVER-OPEN.wav')
                self.fail('replacement must not be read')
            with patch.object(server,'project_for_relink',return_value=raw),patch.object(server,'read_asset',side_effect=read),patch.object(server,'read_relink_asset_metadata',return_value=marked) as receipt:
                with self.assertRaises(ValueError):server.relink_copy(dict(id='fixture',mapping={'derived':'replacement'}))
                receipt.assert_called_once_with('derived')
            self.assertEqual(raw,before)
            # Missing original's replacement must not itself be a derived
            # registration, even when the raw project has no recipe marker.
            def read2(aid):
                if aid=='source':raise FileNotFoundError
                if aid=='derived':return DERIVED,Path('/NEVER-OPEN.wav')
                return SOURCE|{'id':'replacement',key:dict(RECIPE)},Path('/NEVER-OPEN.wav')
            with patch.object(server,'project_for_relink',return_value=raw),patch.object(server,'read_asset',side_effect=read2),patch.object(server,'read_relink_asset_metadata',return_value=None):
                with self.assertRaises(ValueError):server.relink_copy(dict(id='fixture',mapping={'source':'replacement'}))
            self.assertEqual(raw,before)
        # Ordinary relink with no surviving canonical receipt remains possible.
        def plain(aid):
            if aid=='source':raise FileNotFoundError
            return (DERIVED if aid=='derived' else SOURCE|{'id':aid}),Path('/NEVER-OPEN.wav')
        with patch.object(server,'project_for_relink',return_value=copy.deepcopy(raw)),patch.object(server,'read_asset',side_effect=plain),patch.object(server,'read_relink_asset_metadata',return_value=None):
            self.assertEqual(server.relink_copy(dict(id='fixture',mapping={'source':'replacement'}))['assets'][0]['id'],'replacement')

    def test_metadata_only_exact_id_bounded_nofollow_lookup(self):
        import server,io,os,stat,types
        class File(io.BytesIO):
            def fileno(self):return 19
        row=DERIVED|{'filename':'derived.wav','appleEq':dict(RECIPE)}
        for raw,accepted in [(json.dumps(row).encode(),True),
                             (json.dumps(row|{'filename':'../elsewhere.wav'}).encode(),False),
                             (json.dumps(row|{'id':'other'}).encode(),False),
                             (b'{"id":"derived","id":"other","filename":"derived.wav"}',False)]:
            meta=types.SimpleNamespace(st_dev=1,st_ino=2,st_uid=os.geteuid(),st_mode=stat.S_IFREG|0o600,
                                       st_size=len(raw),st_mtime_ns=1,st_ctime_ns=2)
            with patch.object(server.os,'open',return_value=19) as opened,patch.object(server.os,'fdopen',return_value=File(raw)),patch.object(server.os,'fstat',return_value=meta),patch.object(Path,'lstat',return_value=meta):
                if accepted:self.assertEqual(server.read_relink_asset_metadata('derived'),row)
                else:
                    with self.assertRaises(ValueError):server.read_relink_asset_metadata('derived')
                opened.assert_called_once_with(server.MEDIA/'derived.json',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with patch.object(server.os,'open',side_effect=FileNotFoundError):
            self.assertIsNone(server.read_relink_asset_metadata('derived'))
        with patch.object(server.os,'open',side_effect=OSError('refused')):
            with self.assertRaises(ValueError):server.read_relink_asset_metadata('derived')
        with patch.object(server.os,'open',side_effect=AssertionError('invalid ID must not open')):
            with self.assertRaises(ValueError):server.read_relink_asset_metadata('../derived')
