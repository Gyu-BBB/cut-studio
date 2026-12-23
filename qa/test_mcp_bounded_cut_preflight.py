"""Exact saved native hard-cut eligibility via official SDK; no media needed."""
import asyncio
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_bounded_cut_preflight import inspect_saved
from mcp_read_store import SUFFIX,snapshot_revision
from test_bounded_cut_mix import fixture
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOOL='inspect_approved_bounded_cut_preflight'
FLAG='--approve-bounded-cut-preflight'
PRIVATE_NAME='PRIVATE_QA03_SYNTHETIC_SOURCES'


async def reports(root,doc,negative=False,source=None):
    revision=snapshot_revision(doc)
    args=dict(project_id=doc['id'],expected_revision=revision,output_profile='hevc_full_native')
    if negative:
        async with stdio_client(parameters(root)) as (recv,send):
            async with ClientSession(recv,send,read_timeout_seconds=10) as client:
                await client.initialize()
                assert TOOL not in {t.name for t in (await client.list_tools()).tools}
    async with stdio_client(parameters(root,FLAG,doc['id'],revision)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=10) as client:
            await client.initialize()
            tools={t.name:t for t in (await client.list_tools()).tools}
            assert tools[TOOL].annotations.read_only_hint and not tools[TOOL].annotations.open_world_hint
            assert all(t.annotations.read_only_hint for t in tools.values())
            async def call(body,code=None):
                response=await client.call_tool(TOOL,body)
                raw=response.model_dump_json()
                for secret in (PRIVATE_NAME,str(root),revision,'/private/noecho'):
                    assert secret not in raw
                if code:assert response.is_error and code in raw,response
                else:assert not response.is_error,response
                return response.structured_content
            results={profile:await call(args|{'output_profile':profile}) for profile in
                     ('hevc_full_native','hevc_range','hevc_custom_output','other')}
            assert results['hevc_full_native']==inspect_saved(doc,'hevc_full_native')
            for profile in ('hevc_range','hevc_custom_output','other'):
                assert not results[profile]['structuralCandidate']
                assert results[profile]['reason']=='output_profile'
            if negative:
                await call(args|{'project_id':'different'},'BOUNDED_CUT_NOT_APPROVED')
                await call(args|{'expected_revision':'sha256:'+'0'*64},'BOUNDED_CUT_NOT_APPROVED')
                await call(args|{'path':'/private/noecho'},'INVALID_BOUNDED_CUT_ARGUMENTS')
                await call(args|{'output_profile':'hevc'},'INVALID_BOUNDED_CUT_ARGUMENTS')
                if source is not None:
                    changed=copy.deepcopy(doc);changed['clips'][0]['opacity']=.5
                    before=source.read_bytes()
                    try:
                        source.write_text(json.dumps(changed))
                        await call(args,'REVISION_MISMATCH')
                    finally:source.write_bytes(before)
            return results


class BoundedCutPreflight(unittest.TestCase):
    def test_read_only_saved_candidate_and_regular_output(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);projects=root/'projects';projects.mkdir(mode=0o700)
            p=fixture();p['name']=PRIVATE_NAME;source=projects/(p['id']+SUFFIX)
            source.write_text(json.dumps(p));before=source.read_bytes()
            result=asyncio.run(reports(root,p,True,source))['hevc_full_native']
            self.assertEqual((result['structuralCandidate'],result['candidateSourceCount'],
                              result['candidateDurationFrames'],result['candidateScaledVideoBranches'],
                              result['candidateContiguousAudioBranches'],result['unoptimizedClipBranches']),
                             (True,3,90,1,1,3))
            self.assertTrue(result['requiresMediaCertification'])
            self.assertFalse(result['mediaFilesOpened']);self.assertFalse(result['mediaCertified'])
            self.assertFalse(result['resourceGuardEvaluated']);self.assertFalse(result['renderSubmitted'])
            self.assertEqual(source.read_bytes(),before)
            p['clips'][1]['opacity']=.5;source.write_text(json.dumps(p));before=source.read_bytes()
            no=asyncio.run(reports(root,p))['hevc_full_native']
            self.assertFalse(no['structuralCandidate']);self.assertEqual(no['reason'],'saved_structure')
            self.assertFalse(no['requiresMediaCertification'])
            self.assertEqual(source.read_bytes(),before)
            self.assertEqual(list(root.iterdir()),[projects])
    def test_structural_boundaries(self):
        p=fixture()
        for profile in ('hevc_range','hevc_custom_output','other'):
            self.assertFalse(inspect_saved(p,profile)['structuralCandidate'])
        for delta in ({'opacity':.5},{'sourceIn':.1},{'audioFadeOut':.1}):
            q=copy.deepcopy(p);q['clips'][0].update(delta)
            self.assertEqual(inspect_saved(q,'hevc_full_native')['reason'],'saved_structure')


if __name__=='__main__':
    if len(sys.argv)==3:
        root=Path(sys.argv[1]);doc=json.loads((root/'projects'/(sys.argv[2]+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(reports(root,doc))))
    else:unittest.main()
