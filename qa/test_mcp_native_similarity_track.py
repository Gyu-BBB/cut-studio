"""Official SDK boundary tests for one approved native mask_track."""
import asyncio
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_read_store import SUFFIX,ReadFault,snapshot_revision
from mcp_native_mask_track import _review
from mcp_native_similarity_track import ApprovedNativeSimilarityTrackStore
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

ID='native-similarity-track-check'
FLAG='--approve-native-similarity-track'
TOOL='apply_approved_native_similarity_track'


def fixture():
    return {'id':ID,'version':1,'name':'Synthetic private chart','fps':24,'width':720,'height':720,
            'tracks':[{'id':'t','type':'visual'}],
            'clips':[{'id':'v','assetId':'asset','trackId':'t','kind':'video','start':.125,
                      'duration':.75,'sourceIn':0}],
            'assets':[{'id':'asset','type':'video','width':240,'height':144,'hasAudio':False,
                       'duration':.75,'reverseSource':{'fps':24,'frames':18}}]}


def request(doc):
    return {'projectId':doc['id'],'clipId':'v','trackId':'t','expectedRevision':snapshot_revision(doc)}


async def sdk(root,doc,digest,*,missing=False,weak=False):
    revision=snapshot_revision(doc)
    kwargs=dict(project_id=doc['id'],clip_id='v',track_id='t',expected_revision=revision,source_sha256=digest)
    flags=(FLAG,doc['id'],'v','t',revision,digest)
    async with stdio_client(parameters(root,*flags)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=30) as client:
            await client.initialize()
            async def call(args,code=None):
                result=await client.call_tool(TOOL,args);raw=result.model_dump_json()
                assert str(root) not in raw and 'private-no-echo' not in raw and digest not in raw
                if code:assert result.is_error and code in raw,result
                else:assert not result.is_error,result
                return result.structured_content
            for change in ({'clip_id':'another'},{'source_sha256':'2'*64},{'track_id':'another'},
                           {'expected_revision':'sha256:'+'0'*64}):
                await call(kwargs|change,'NATIVE_SIMILARITY_TRACK_NOT_APPROVED')
            await call(kwargs|{'path':'private-no-echo'},'INVALID_NATIVE_SIMILARITY_TRACK_ARGUMENTS')
            file=root/'projects'/(ID+SUFFIX)
            before=file.read_bytes()
            other=deepcopy(doc);other['clips'][0]['start']=.25;file.write_text(json.dumps(other))
            await call(kwargs,'REVISION_MISMATCH')
            file.write_bytes(before)
            if missing:
                return await call(kwargs,'NATIVE_SIMILARITY_TRACK_ANALYSIS_REFUSED')
            if weak:
                return await call(kwargs,'NATIVE_SIMILARITY_TRACK_TARGET_UNCERTAIN')
            result=await call(kwargs)
            await call(kwargs,'APPROVAL_ALREADY_USED')
            return result


async def verify_bad_digest(root,doc,digest):
    # A separately issued wrong-digest permission must not publish anything.
    wrong=('0' if digest[0]!='0' else '1')+digest[1:]
    rev=snapshot_revision(doc)
    async with stdio_client(parameters(root,FLAG,doc['id'],'v','t',rev,wrong)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=8) as client:
            await client.initialize()
            result=await client.call_tool(TOOL,dict(project_id=doc['id'],clip_id='v',
                                         track_id='t',expected_revision=rev,source_sha256=wrong))
            raw=result.model_dump_json()
            assert result.is_error and 'NATIVE_SIMILARITY_TRACK_DIGEST_MISMATCH' in raw,result
            assert wrong not in raw and str(root) not in raw


class NativeSimilarityTrackTest(unittest.TestCase):
    def test_strict_plain_scope(self):
        doc=fixture();self.assertEqual(_review(doc,request(doc))[-1],18)
        for patch in ({'duration':.25},{'sourceIn':.5},{'reverseVideo':True},{'speedCurve':'linear-150-50'},
                      {'effects':[{'type':'privacyMosaic'}]},{'maskShape':'rectangle'},
                      {'rotation':4},{'maskKeys':[{'t':0,'x':.5,'y':.5}]},{'maskInvert':True},{'maskFeather':4}):
            other=deepcopy(doc);other['clips'][0].update(patch)
            with self.assertRaises(ReadFault,msg=repr(patch)):_review(other,request(other))
        for patch in ({'hasAudio':True},{'width':1280},{'reverseSource':{'fps':30,'frames':18}},
                      {'previewFilename':'not-the-original.mp4'}):
            other=deepcopy(doc);other['assets'][0].update(patch)
            with self.assertRaises(ReadFault,msg=repr(patch)):_review(other,request(other))

    def test_profile_guards_before_media(self):
        doc=fixture();state=_review(doc,request(doc))
        store=object.__new__(ApprovedNativeSimilarityTrackStore)
        saved,_,clip,_,asset,length=state
        store._check_project(saved,clip,asset,length)
        for profile,part,data in (({'width':3840,'height':2160},{},{}), ({'width':False},{},{}),
                                  ({},{'duration':.625},{}), ({},{},{'width':360,'height':144})):
            with self.assertRaisesRegex(ReadFault,'NATIVE_SIMILARITY_TRACK_PROJECT_UNSUPPORTED'):
                store._check_project(saved|profile,clip|part,asset|data,length)

    def test_official_sdk_refuses_missing_media_and_scope(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);projects=root/'projects';projects.mkdir(mode=0o700);(root/'media').mkdir(mode=0o700)
            doc=fixture();file=projects/(ID+SUFFIX);file.write_text(json.dumps(doc));original=file.read_bytes()
            asyncio.run(sdk(root,doc,'1'*64,missing=True))
            self.assertEqual(list(projects.iterdir()),[file])
            self.assertEqual(file.read_bytes(),original)


if __name__=='__main__':
    if len(sys.argv) in (2,3):
        root=Path(sys.argv[1]);doc=json.loads((root/'projects'/(ID+SUFFIX)).read_bytes())
        path=root/'media'/(doc['assets'][0]['id']+'.mp4')
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        before={name.name for name in (root/'projects').iterdir()}
        weak=len(sys.argv)==3 and sys.argv[2]=='weak'
        if not weak:asyncio.run(verify_bad_digest(root,doc,digest))
        assert {name.name for name in (root/'projects').iterdir()}==before
        result=asyncio.run(sdk(root,doc,digest,weak=weak))
        if weak:assert {name.name for name in (root/'projects').iterdir()}==before
        print(json.dumps(result))
    else:unittest.main()
