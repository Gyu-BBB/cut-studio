"""Pure MOGRT data-level harness tests; no native HTTP/socket/renderer launch."""
import copy
import hashlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import zipfile

import mogrt_inspect
from qa import guarded_mogrt_localized_http as guard
from qa import mogrt_localized_http_fixture as fixture


class MogrtHttpTests(unittest.TestCase):
    def test_exact_plan_and_native_graph_proof_scope(self):
        body=fixture.archive()
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            self.assertIn('project.aegraphic',archive.namelist())
            # Known inert sentinel; corrupted CRC is rejected if read.
            with self.assertRaises(zipfile.BadZipFile):archive.read('project.aegraphic')
        report=mogrt_inspect.inspect(body,localized_values=True)
        self.assertEqual(report['mode'],'metadata-only')
        base=fixture.project('a'*32)
        args=fixture.plan_args(base,report['controls'])
        self.assertEqual(fixture.node_plan(args),fixture.expected_plan())
        self.assertIsNone(fixture.node_plan({**args,'at':3}))
        for choices in ([[4,'fr_FR'],[0,'unknown']],[[4,'fr_FR']],[[4,'fr_FR'],[0,'KO_KR']],[[4,'fr_FR'],[0,'ko_KR'],[1,'en_US']]):
            self.assertIsNone(fixture.node_plan({**args,'selections':choices}))
        with self.assertRaises(ValueError):mogrt_inspect.inspect(fixture.archive(invalid=True),localized_values=True)
        self.assertEqual(mogrt_inspect.inspect(body),{**report,'controls':[{k:v for k,v in c.items() if k not in ('localizations','defaultLocale')} for c in report['controls']]})
        self.assertIsNone(fixture.node_plan(fixture.plan_args(fixture.project('b'*32,True),report['controls'])))
        graph=fixture.append_plan(base,fixture.expected_plan())
        fixture.exact_graph(graph,base)
        self.assertEqual(len(base['clips']),1)
        portrait=fixture.project('d'*32,portrait=True)
        planned=fixture.node_plan(fixture.plan_args(portrait,report['controls']))
        self.assertEqual(planned,fixture.expected_plan(portrait=True))
        portrait_graph=fixture.append_plan(portrait,planned)
        fixture.exact_graph(portrait_graph,portrait)
        self.assertEqual([c['fontSize'] for c in portrait_graph['clips'][1:]],[240,240])
        portrait_graph['clips'][1]['fontSize']=384
        with self.assertRaises(AssertionError):fixture.exact_graph(portrait_graph,portrait)
        for key,value in [('text','wrong'),('start',3),('duration',4),('color','#000000'),('fontFamily','wrong'),('fontSize',240)]:
            bad=copy.deepcopy(graph);bad['clips'][1][key]=value
            with self.assertRaises(AssertionError):fixture.exact_graph(bad,base)

    def test_proof_flags_and_closed_stage_order(self):
        good='\n'.join([guard.PREFIX+s for s in guard.STAGES]+[guard.PROOF+json.dumps(guard.EXPECTED)])
        self.assertEqual(guard.diagnostic(good)['proof'],guard.EXPECTED)
        self.assertIsNone(guard.diagnostic(good.replace('"portrait4kTitleFontSize": 240','"portrait4kTitleFontSize": 384'))['proof'])
        for key in ('browserVerified','uiUndoRedoVerified','renderVerified','adobeHostVerified','mcpVerified'):
            self.assertIs(guard.EXPECTED[key],False)
            self.assertIsNone(guard.diagnostic(good.replace('"'+key+'": false','"'+key+'": true'))['proof'])
        self.assertIsNone(guard.diagnostic(good.replace(guard.PREFIX+'preview\n',''))['proof'])
        self.assertIsNone(guard.diagnostic(good+'\n'+guard.PROOF+json.dumps(guard.EXPECTED))['proof'])
        mismatch={'route':'inspect','expected':200,'actual':400}
        self.assertEqual(guard.diagnostic(guard.PREFIX+'policy\n'+guard.MATCH+json.dumps(mismatch))['httpMismatch'],mismatch)

    def test_exact_existing_guard_command_and_product_pins(self):
        own=Path('/private/tmp/mogrt-localized-http-owned-mock')
        self.assertEqual(guard.command(own)[:3],[guard.MAC,'-p',guard.FILTER])
        self.assertEqual(guard.command(own)[-2:],['--fixture',str(own)])
        self.assertEqual(guard.environment(own)[guard.OPT],'1')
        for key in ('CHROME_PATH','CUT_STUDIO_PUPPETEER','CUT_STUDIO_DATA','HTTP_PROXY','PYTHONPATH'):
            self.assertNotIn(key,guard.environment(own))
        for name,pin in guard.PRODUCT_PINS.items():
            self.assertEqual(hashlib.sha256((guard.ROOT/name).read_bytes()).hexdigest(),pin)
        with patch.object(guard.subprocess,'Popen') as launch,patch.object(guard,'quiet',return_value=False):
            self.assertEqual(guard.run(own,own)['status'],'userIdleUnavailable')
            launch.assert_not_called()


if __name__=='__main__':unittest.main()
