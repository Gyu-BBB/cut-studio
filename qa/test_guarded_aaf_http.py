"""Pure checks of AAF HTTP acceptance: never starts HTTP, parser, or a renderer."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from qa import aaf_http_fixture as fixture
from qa import guarded_aaf_http as guard


def positive_log(evidence=None):
    return '\n'.join([guard.PREFIX+s for s in guard.STAGES]+[
        guard.PROOF+json.dumps(guard.EXPECTED if evidence is None else evidence)])


def clock(raw,tail=False):
    return dict(revision=fixture.digest(raw),fps=25,length=10,
                tracks={kind:dict(offset=at*u,sourceStart=src*u,length=span*u,
                                  editRate=rate,unit=u,sourceTotal=total)
                        for kind,u,rate,total in (('video',1,[25,1],25),('audio',1920,[48000,1],48000))
                        for at,src,span in (fixture.ROWS[kind],)},
                **({'implicitTrailingFillers':{'audio':7680}} if tail else {}))


class GuardedAafHttpTests(unittest.TestCase):
    def test_exact_marker_and_metadata_only_scope(self):
        result=guard.diagnostic(positive_log())
        self.assertTrue(result['stageSequenceValid'])
        self.assertEqual(result['proof'],guard.EXPECTED)
        for k in ('mediaRegistrationVerified','mediaDecodeVerified','renderVerified','adobeHostVerified','mcpVerified'):
            self.assertIs(result['proof'][k],False)
        for k,value in (('mediaRegistrationVerified',True),('exactClips',True),('trailingAudioSamples',7679),('extra','private')):
            self.assertIsNone(guard.diagnostic(positive_log({**guard.EXPECTED,k:value}))['proof'])

    def test_incomplete_reordered_duplicate_or_mismatch_fail_closed(self):
        log=positive_log()
        for changed in (log.replace(guard.PREFIX+'metadata\n',''),
                        log.replace(guard.PREFIX+'native',guard.PREFIX+'refusals',1),
                        log+'\n'+guard.PROOF+json.dumps(guard.EXPECTED),
                        log.replace('"exactClips": 2','"exactClips": 2,"exactClips": 2',1),
                        log+'\n'+guard.MATCH+json.dumps({'route':'plan','expected':200,'actual':422})):
            self.assertIsNone(guard.diagnostic(changed)['proof'])

    def test_mismatch_fixed_fields_no_raw_private_text(self):
        value={'route':'plan','expected':200,'actual':422}
        log=guard.PREFIX+'policy\n'+guard.MATCH+json.dumps(value)+'\nprivate user data'
        report=guard.diagnostic(log)
        self.assertEqual(report['httpMismatch'],value)
        self.assertIsNone(report['proof'])
        self.assertNotIn('private user data',str(report))
        self.assertIsNone(guard.diagnostic(log.replace('plan','private'))['httpMismatch'])

    def test_fixed_command_environment_no_general_app_or_media_worker(self):
        owned=Path('/private/tmp/aaf-http-owned-mock')
        cmd=guard.command(owned)
        self.assertEqual(cmd[:6],[guard.MAC,'-p',guard.FILTER,guard.PY,'-I','-B'])
        self.assertEqual(cmd[-2:],['--fixture',str(owned)])
        with patch.object(guard,'configured_worker',return_value='/private/tmp/cut-aaf-qa.mock/venv/bin/python'):
            env=guard.environment(owned)
        self.assertEqual(env['CUT_STUDIO_AAF_PYTHON'],'/private/tmp/cut-aaf-qa.mock/venv/bin/python')
        self.assertEqual(env['CUT_STUDIO_QA_OWNED_TEMP'],str(owned))
        self.assertEqual(env['CUT_STUDIO_QA_LOOPBACK_ONLY'],'1')
        for name in ('CUT_STUDIO_DATA','PYTHONPATH','DYLD_LIBRARY_PATH','HTTP_PROXY'):
            self.assertNotIn(name,env)
        with patch('http.client.HTTPConnection',side_effect=AssertionError('unexpected connection')):
            api=fixture.Api(19872)
            with self.assertRaises(AssertionError):api.post('/api/render',{})
            with self.assertRaises(AssertionError):api.post(fixture.RELINK+'relink-plan',b'x'*512,selection='0'*64)

    def test_worker_path_rejects_arbitrary_invocation(self):
        for raw in ('/bin/sh','relative/python','/private/tmp/other/venv/bin/python',
                    '/private/tmp/cut-aaf-qa.mock/venv/bin/python3','/private/tmp/cut-aaf-qa.mock/bin/python'):
            with patch.dict('os.environ',{'CUT_STUDIO_AAF_PYTHON':raw}):
                with self.assertRaises(ValueError):guard.configured_worker()

    def test_exact_project_frame_geometry_and_asset_binding(self):
        data=fixture.prior_project()
        self.assertEqual(fixture.exact_graph(data),fixture.ROWS)
        for field,value in [('sourceIn',1/50),('duration',7/25),('assetId',fixture.AUDIO),('audioFadeIn',1/25)]:
            bad=copy.deepcopy(data);bad['clips'][0][field]=value
            with self.assertRaises(AssertionError):fixture.exact_graph(bad)

    def test_exact_report_source_frame_and_audio_sample_units(self):
        raw=b'fixture metadata report';base=clock(raw)
        positive=clock(raw,tail=True)
        self.assertEqual(fixture.exact_report(base,raw),fixture.exact_report(positive,raw,tail=True))
        for field,value in [('offset',1),('sourceStart',1921),('length',6),('sourceTotal',48001),('unit',1)]:
            bad=copy.deepcopy(positive);bad['tracks']['audio'][field]=value
            with self.assertRaises(AssertionError):fixture.exact_report(bad,raw,tail=True)
        with self.assertRaises(AssertionError):fixture.exact_report(positive,raw)
        with self.assertRaises(AssertionError):fixture.exact_report(base,raw+b'changed')

    def test_private_metadata_only_witnesses_and_inventory_refuse_links(self):
        with tempfile.TemporaryDirectory() as temp:
            media=Path(temp)/'media';media.mkdir(mode=0o700)
            fixture.stage_metadata(media)
            self.assertEqual(len(list(media.iterdir())),4)
            a=json.loads((media/(fixture.AUDIO+'.json')).read_text())
            self.assertEqual(a['aafPcmSource'],{'samples':48000})
            self.assertIn(b'metadata-only', (media/a['filename']).read_bytes())
            before=fixture.inventory(Path(temp));(media/a['filename']).write_bytes(b'changed')
            self.assertNotEqual(fixture.inventory(Path(temp)),before)
            (media/'link').symlink_to(media/a['filename'])
            with self.assertRaises(AssertionError):fixture.inventory(Path(temp))


if __name__=='__main__':unittest.main()
