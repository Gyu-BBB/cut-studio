"""Official SDK tests for an exact silent native reverse private copy."""
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from mcp_silent_reverse import preview_silent_reverse,silent_reverse_copy
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client
from test_mcp_speed_curve_map import fixture as curve_fixture

PREVIEW='preview_silent_reverse'
APPLY='apply_approved_silent_reverse_copy'
ID='native-silent-reverse'
NAME='PRIVATE_SYNTHETIC_REVERSE_SOURCE'


def fixture():
    doc=curve_fixture();doc['id']=ID;doc['name']=NAME;del doc['clips'][0]['speedCurve']
    return doc


def request(doc):
    return dict(projectId=doc['id'],clipId='clip',trackId='v',expectedRevision=snapshot_revision(doc))


async def sdk(root,model,negative=False):
    revision=snapshot_revision(model)
    kwargs=dict(project_id=model['id'],clip_id='clip',track_id='v',expected_revision=revision)
    if negative:
        async with stdio_client(parameters(root,'--enable-silent-reverse-preview')) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=8) as client:
                await client.initialize()
                tools={t.name:t for t in (await client.list_tools()).tools}
                assert APPLY not in tools and tools[PREVIEW].annotations.read_only_hint
                preview=await client.call_tool(PREVIEW,kwargs)
                assert not preview.is_error and preview.structured_content==preview_silent_reverse(model,request(model)),preview
    async with stdio_client(parameters(root,'--approve-silent-reverse-copy',model['id'],'clip','v',revision)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=8) as client:
            await client.initialize()
            async def call(args,code=None):
                result=await client.call_tool(APPLY,args)
                raw=result.model_dump_json()
                assert NAME not in raw and 'private-source-must-not-echo' not in raw and str(root) not in raw
                if code:assert result.is_error and code in raw,result
                else:assert not result.is_error,result
                return result.structured_content
            if negative:
                for change in ({'clip_id':'different'},{'project_id':'other'},{'track_id':'different'},
                               {'expected_revision':'sha256:'+'0'*64}):
                    await call(kwargs|change,'SILENT_REVERSE_NOT_APPROVED')
                await call(kwargs|{'reverse_audio':True},'INVALID_SILENT_REVERSE_COPY_ARGUMENTS')
                source=root/'projects'/(model['id']+SUFFIX)
                original=source.read_bytes()
                other=deepcopy(model);other['clips'][0]['sourceIn']=8/30;source.write_text(json.dumps(other))
                await call(kwargs,'REVISION_MISMATCH')
                source.write_bytes(original)
            result=await call(kwargs)
            await call(kwargs,'APPROVAL_ALREADY_USED')
            return result


class SilentReverseTest(unittest.TestCase):
    def test_exact_native_flag_and_unsupported_scope(self):
        doc=fixture();result=silent_reverse_copy(doc,request(doc),new_project_id='new')
        expected=deepcopy(doc);expected['id']='new';expected['clips'][0]['reverseVideo']=True
        self.assertEqual(result['project'],expected)
        self.assertEqual((result['timelineInFrame'],result['timelineOutFrameExclusive']), (3,21))
        self.assertEqual((result['sourceInFrame'],result['sourceOutFrameExclusive']), (7,25))
        self.assertEqual((result['firstDisplayedSourceFrame'],result['lastDisplayedSourceFrame']), (24,7))
        self.assertFalse(result['filesVerified'])
        for patch in ({'reverseVideo':True},{'reverseAudio':True},{'speedCurve':'linear-custom-135'},
                      {'frameInterpolation':'motion'},{'maskShape':'ellipse'},{'ratePercent':True},
                      {'ratePercent':50},{'sourceIn':28/30},{'duration':1/30},
                      {'start':.125},{'effects':[{'type':'privacyMosaic','enabled':True}]}):
            bad=deepcopy(doc);bad['clips'][0].update(patch)
            self.assertIn('error',preview_silent_reverse(bad,request(bad)),patch)
        for patch in ({'hasAudio':True},{'reverseSource':{'fps':25,'frames':34}},
                      {'sourceColor':{'color_transfer':'arib-std-b67'}}):
            bad=deepcopy(doc);bad['assets'][0].update(patch)
            self.assertIn('error',preview_silent_reverse(bad,request(bad)),patch)

    def test_official_sdk_private_copy_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);projects=root/'projects';projects.mkdir(mode=0o700)
            doc=fixture();file=projects/(ID+SUFFIX);file.write_text(json.dumps(doc));before=file.read_bytes()
            reply=asyncio.run(sdk(root,doc,True))
            copy=projects/(reply['projectId']+SUFFIX)
            self.assertEqual(json.loads(copy.read_bytes()),
                             silent_reverse_copy(doc,request(doc),new_project_id=reply['projectId'])['project'])
            self.assertEqual(file.read_bytes(),before)
            self.assertEqual(set(projects.iterdir()),{file,copy})
            self.assertEqual(list(root.iterdir()),[projects])


if __name__=='__main__':
    if len(sys.argv)==2:
        root=Path(sys.argv[1]);doc=json.loads((root/'projects'/(ID+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(sdk(root,doc))))
    else:unittest.main()
