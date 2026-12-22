"""Official stdio SDK and pure native video/image fade guardrail proofs."""
import asyncio
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_read_store import SUFFIX, snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client
from video_fade_edit import preview_video_fades, video_fades_copy

PREVIEW='preview_video_fades'
APPLY='apply_approved_video_fades_copy'
NAME='PRIVATE_SYNTHETIC_PICTURE_FADE'


def fixture(kind):
    return {'id':'picture-fade','name':NAME,'version':1,'width':1280,'height':720,'fps':30,
            'tracks':[{'id':'v1','type':'visual','name':'Picture'}],
            'assets':[{'id':'source','type':kind,'duration':1.2,'name':NAME,'width':640,'height':360,'hasAudio':False}],
            'clips':[{'id':'target','kind':kind,'trackId':'v1','assetId':'source','start':0,'duration':.6,
                     'sourceIn':0,'fadeIn':.03,'fadeOut':.06,'audioFadeIn':.05,'audioFadeOut':.07}]}


def native(model,fi=6,fo=6):
    return {'projectId':model['id'],'clipId':'target','trackId':'v1','fadeInFrames':fi,'fadeOutFrames':fo,
            'expectedRevision':snapshot_revision(model)}


async def real_sdk(root,model,probe_negative):
    spec=native(model)
    request=dict(project_id=spec['projectId'],clip_id=spec['clipId'],track_id=spec['trackId'],
                 fade_in_frames=6,fade_out_frames=6,expected_revision=spec['expectedRevision'])
    options=('--approve-video-fades-copy',request['project_id'],'target','v1','6','6',request['expected_revision'])
    if probe_negative:
        for flags in ((),('--enable-video-fades-preview',)):
            async with stdio_client(parameters(root,*flags)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    tools={t.name:t for t in (await client.list_tools()).tools}
                    assert APPLY not in tools
                    assert (PREVIEW in tools)==bool(flags)
                    if flags:
                        assert tools[PREVIEW].annotations.read_only_hint
                        hint=await client.call_tool(PREVIEW,request)
                        assert not hint.is_error,hint
                        assert hint.structured_content['targetFadeInFrames']==6
    async with stdio_client(parameters(root,*options)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=12) as client:
            await client.initialize()
            tools={t.name:t for t in (await client.list_tools()).tools}
            assert not tools[APPLY].annotations.open_world_hint
            assert tools[PREVIEW].annotations.read_only_hint
            async def invoke(body,code=None):
                reply=await client.call_tool(APPLY,body)
                raw=reply.model_dump_json()
                for m in (NAME,str(root),'/private/untrusted'):
                    assert m not in raw,raw
                if code:assert reply.is_error and code in raw,reply
                else:assert not reply.is_error,reply
                return reply.structured_content
            if probe_negative:
                for extra,code in (({'fade_in_frames':5},'VIDEO_FADES_NOT_APPROVED'),
                    ({'expected_revision':'sha256:'+'0'*64},'VIDEO_FADES_NOT_APPROVED'),
                    ({'fade_in_frames':True},'INVALID_VIDEO_FADES_COPY_ARGUMENTS'),
                    ({'destination':'/private/untrusted'},'INVALID_VIDEO_FADES_COPY_ARGUMENTS')):
                    await invoke(request|extra,code)
            reply=await invoke(request)
            await invoke(request,'APPROVAL_ALREADY_USED')
            return reply


class VideoFades(unittest.TestCase):
    def test_two_kinds_and_fails_closed(self):
        for kind in ('video','image'):
            model=fixture(kind)
            outcome=video_fades_copy(model,native(model),new_project_id='new-fade')
            self.assertTrue(outcome['ok'],outcome)
            expected=copy.deepcopy(model);expected['id']='new-fade'
            expected['clips'][0].update(fadeIn=.2,fadeOut=.2)
            self.assertEqual(outcome['project'],expected)
        for edits,code in (({'avPeerId':'peer'},'LINKED_MEDIA'),({'ratePercent':125},'RETIME_UNSUPPORTED'),
            ({'opacity':.8,'transformKeys':{'opacity':[{'t':0,'v':1}]}},'OPACITY_COMPOSITE_UNSUPPORTED'),
            ({'sourceIn':.9},'SOURCE_WINDOW_INVALID'),({'fadeIn':True},'BAD_SNAPSHOT')):
            model=fixture('video');model['clips'][0].update(edits)
            result=preview_video_fades(model,native(model))
            self.assertEqual(result['error']['code'],code,result)
        model=fixture('image');model['clips'][0]['duration']=15/30
        self.assertTrue(preview_video_fades(model,native(model,7,7))['ok'])
        self.assertEqual(preview_video_fades(model,native(model,8,7))['error']['code'],'VIDEO_FADE_TOO_LONG')

    def test_stdio_new_copy_and_no_exposure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'projects').mkdir(mode=0o700)
            model=fixture('video');source=root/'projects'/('picture-fade'+SUFFIX)
            source.write_text(json.dumps(model));before=source.read_bytes()
            result=asyncio.run(real_sdk(root,model,True))
            copy_file=root/'projects'/(result['projectId']+SUFFIX)
            native_copy=json.loads(copy_file.read_bytes())
            expect=copy.deepcopy(model);expect['id']=result['projectId']
            expect['clips'][0].update(fadeIn=.2,fadeOut=.2)
            self.assertEqual(native_copy,expect)
            self.assertEqual(source.read_bytes(),before)
            self.assertEqual(set((root/'projects').iterdir()),{source,copy_file})


if __name__=='__main__':
    if len(sys.argv)==3:
        root=Path(sys.argv[1]);identifier=sys.argv[2]
        if identifier!='picture-fade':raise ValueError('fixed synthetic test ID required')
        source=root/'projects'/(identifier+SUFFIX)
        model=json.loads(source.read_bytes())
        result=asyncio.run(real_sdk(root,model,False))
        print(json.dumps(result))
    else:unittest.main()
