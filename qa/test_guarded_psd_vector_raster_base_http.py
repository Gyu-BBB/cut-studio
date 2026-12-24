"""Pure guarded native PSD acceptance plan tests; no HTTP/worker launch."""
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest

from qa import guarded_psd_vector_raster_base_http as guard
from qa import psd_vector_raster_base_http_fixture as witness
from qa.test_psd_vector_pair import fake_store
from qa.test_psd_vector_raster_base import fixture
import psd_vector_rectangle as native


def good_log(value=None):
    return '\n'.join([guard.PREFIX+s for s in guard.STAGES]+[guard.PROOF+json.dumps(guard.EXPECTED if value is None else value)])


class GuardedNativeVectorRasterBaseTests(unittest.TestCase):
    def test_fixed_stage_evidence(self):
        result=guard.diagnostic(good_log())
        self.assertEqual(result['proof'],guard.EXPECTED)
        self.assertEqual(result['proof']['tightSourcePixelsExact'],360000)
        self.assertEqual(result['proof']['adjacentPerimeterPixelsExact'],2504)
        self.assertEqual(result['proof']['visibleExteriorPixelsExact'],561600)
        self.assertEqual(result['proof']['hiddenConfirmationRefused'],2)
        for field in ('browserVerified','renderVerified','mcpVerified','adobeHostVerified'):
            self.assertIs(result['proof'][field],False)
        for value in ({**guard.EXPECTED,'exactClips':True},{**guard.EXPECTED,'renderVerified':True},
                      {**guard.EXPECTED,'extra':'path'}):
            self.assertIsNone(guard.diagnostic(good_log(value))['proof'])
        self.assertIsNone(guard.diagnostic(good_log().replace(guard.PREFIX+'preview\n',''))['proof'])
        self.assertIsNone(guard.diagnostic(good_log()+'\n'+guard.PROOF+json.dumps(guard.EXPECTED))['proof'])
    def test_fixed_route_mismatch_only(self):
        m={'route':'import','expected':201,'actual':422}
        report=guard.diagnostic(guard.PREFIX+'policy\n'+guard.MATCH+json.dumps(m)+'\nraw text')
        self.assertEqual(report['httpMismatch'],m)
        self.assertNotIn('raw text',str(report));self.assertIsNone(report['proof'])
    def test_exact_command_and_environment(self):
        own=Path('/private/tmp/psd-vector-raster-base-http-owned-mock')
        cmd=guard.command(own);env=guard.environment(own)
        self.assertEqual(cmd[:3],[guard.MAC,'-p',guard.FILTER])
        self.assertEqual(cmd[-3],str(guard.ROOT/'qa/psd_vector_raster_base_http_fixture.py'))
        self.assertEqual(cmd[-2:],['--fixture',str(own)])
        self.assertEqual(env['CUT_STUDIO_QA_OWNED_TEMP'],str(own))
        self.assertEqual(env['CUT_STUDIO_QA_LOOPBACK_ONLY'],'1')
        for field in ('CUT_STUDIO_DATA','PYTHONPATH','HTTP_PROXY','DYLD_LIBRARY_PATH'):
            self.assertNotIn(field,env)
    def test_stage_inventory_counts_same_owned_link_and_rejects_external(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            owned=folder/'owned';owned.mkdir(mode=0o700)
            data=owned/'data';data.mkdir(mode=0o700)
            src=data/'owned.bin';src.write_bytes(b'fixed');src.chmod(0o600)
            self.assertEqual(guard.owned_sizes(owned),(5,5))
            alias=data/'alias';os.link(src,alias)
            self.assertEqual(guard.owned_sizes(owned),(10,5))
            alias.unlink();foreign=folder/'foreign';os.link(src,foreign)
            with self.assertRaises(ValueError):guard.owned_sizes(owned)
            foreign.unlink();alias.symlink_to(src)
            with self.assertRaises(ValueError):guard.owned_sizes(owned)
    def test_geometry_graph_refusals(self):
        ids=['1'*32,'2'*32];p=witness.project('3'*32,ids)
        self.assertEqual(len(witness.exact_graph(p,ids)),2)
        for idx,key,value in ((0,'maskShape','rectangle'),(1,'maskX',.25),(1,'duration',2),(1,'assetId',ids[0])):
            bad=copy.deepcopy(p);bad['clips'][idx][key]=value
            with self.assertRaises(AssertionError):witness.exact_graph(bad,ids)
    def test_valid_changed_input_and_owned_decoded_composite(self):
        original=fixture();changed=fixture(variant=True)
        self.assertNotEqual(witness.digest(original),witness.digest(changed))
        self.assertEqual(len(original),len(changed))
        self.assertEqual(len(native.read_native(changed,native.DIMS)),2)
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp);media=folder/'media';media.mkdir()
            layers=native.register_native(native.read_native(original,native.DIMS),fake_store,media)
            self.assertEqual(witness.exact_pixels(media,layers,original),[x['asset']['id'] for x in layers])
            with self.assertRaises(AssertionError):witness.exact_pixels(media,layers,changed)


if __name__=='__main__':unittest.main()
