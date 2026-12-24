"""Pure checks for exact native NDF metadata HTTP fixture; no server launch."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from qa import fcp7_ndf_http_fixture as f
from qa import guarded_fcp7_ndf_http as g
import exchange


def proof(overrides=None):
    return '\n'.join([g.PREFIX+s for s in g.STAGES]+[g.PROOF+json.dumps({**g.EXPECTED,**(overrides or {})})])


class GuardedFcp7NdfHttpTests(unittest.TestCase):
    def test_guard_evidence_remains_exact_metadata_only(self):
        self.assertEqual(g.diagnostic(proof())['proof'],g.EXPECTED)
        for field in ('mediaDecoded','sdkSaveReopen','renderVerified','adobeHostVerified'):
            self.assertIsNone(g.diagnostic(proof({field:True}))['proof'])
        self.assertIsNone(g.diagnostic(proof({'sequenceStartFrame':1}))['proof'])
        self.assertIsNone(g.diagnostic(proof().replace(g.PREFIX+'reexport\n',''))['proof'])
        self.assertIsNone(g.diagnostic(proof()+'\n'+g.PROOF+json.dumps(g.EXPECTED))['proof'])

    def test_fixed_guard_command_and_environment(self):
        owned=Path('/private/tmp/fcp7-http-owned-mock')
        cmd=g.command(owned)
        self.assertEqual(cmd[:6],[g.MAC,'-p',g.FILTER,g.PY,'-I','-B'])
        self.assertEqual(cmd[6],str(g.ROOT/'qa/fcp7_ndf_http_fixture.py'))
        self.assertEqual(cmd[-2:],['--fixture',str(owned)])
        env=g.environment(owned)
        for key in (g.OPT,'CUT_STUDIO_QA_GUARDED_FCP7_HTTP','CUT_STUDIO_QA_LOOPBACK_ONLY','CUT_STUDIO_QA_OWNED_GROUP'):
            self.assertEqual(env[key],'1')
        for key in ('CUT_STUDIO_DATA','HTTP_PROXY','PYTHONPATH','DYLD_LIBRARY_PATH'):
            self.assertNotIn(key,env)

    def test_independent_xml_and_native_metadata_entrypoints(self):
        import server
        with tempfile.TemporaryDirectory() as path:
            media=Path(path)
            f.seed_metadata(media)
            before=f.inventory(media)
            assets={k:(json.loads((media/(k+'.json')).read_text()),media/(k+e)) for k,e in ((f.VIDEO,'.mp4'),(f.AUDIO,'.wav'))}
            req={'xml':f.xml_input(),'assetIds':[f.VIDEO,f.AUDIO]}
            with patch.object(server,'read_asset',side_effect=assets.__getitem__):
                native=exchange.import_xml(req,server.read_asset,server.validate)
                self.assertEqual(native['omittedItems'],{})
                self.assertEqual(len(f.exact_graph(native['project'])),4)
                self.assertEqual(f.exact_graph(server.validate(native['project'])),f.exact_graph(native['project']))
                exported=server.run_exchange_export('xml',native['project'])
                self.assertEqual(f.exact_xml(exported['xml']),f.exact_graph(native['project']))
                self.assertEqual(exported['omittedItems'],{})
                for changed in f.negative_xml(req['xml']):
                    with self.assertRaisesRegex(ValueError,exchange.SEQUENCE_ORIGIN_ERROR):
                        exchange.import_xml({**req,'xml':changed},server.read_asset,server.validate)
                with self.assertRaisesRegex(ValueError,exchange.ORIGIN_EXPORT_OTHER_ERROR):
                    server.run_exchange_export('edl',native['project'])
                for key,value in [('sourceIn',1/50),('assetId','other'),('duration',1/25)]:
                    bad=copy.deepcopy(native['project']);bad['clips'][0][key]=value
                    with self.assertRaises(AssertionError):f.exact_graph(bad)
            self.assertEqual(before,f.inventory(media))


if __name__=='__main__':unittest.main()
