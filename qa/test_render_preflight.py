import copy
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from edit_preflight import snapshot_revision
from render_preflight import plan_range_render


def shot_project(fps=30):
    return {'version':1,'id':'approved','name':'PRIVATE_TITLE','width':1280,'height':720,'fps':fps,
            'tracks':[{'id':'v1','type':'visual'},{'id':'a1','type':'audio'}],
            'assets':[{'id':'picture','type':'video','duration':2,'hasAudio':True,
                       'path':'/PRIVATE_SOURCE.mp4','name':'PRIVATE_SOURCE'}],
            'clips':[{'id':'cut1','assetId':'picture','trackId':'v1','kind':'video',
                      'start':1,'duration':1,'sourceIn':1/fps},
                     {'id':'title1','kind':'text','text':'PRIVATE_CAPTION','trackId':'v1','start':3,
                      'duration':1,'sourceIn':0}]}


def for_range(proj, start, end, preset='mp4'):
    return {'projectId':'approved','expectedRevision':snapshot_revision(proj),
            'startFrame':start,'endFrameExclusive':end,'preset':preset}


class Plan(unittest.TestCase):
    def reason(self, p, q, expected, **kwargs):
        result=plan_range_render(p,q,**kwargs)
        self.assertFalse(result['ok'])
        self.assertEqual(result['error']['code'],expected)
        self.assertNotIn('PRIVATE',str(result))

    def test_one_frame_at_all_supported_rates_mp4_and_prores(self):
        for fps in (24,25,30,50,60):
            for fmt, ext,mime, v,a in (('mp4','.mp4','video/mp4','h264','aac'),
                                       ('prores422','.mov','video/quicktime','prores422','pcm_s24le')):
                with self.subTest(fps=fps,fmt=fmt):
                    current=shot_project(fps)
                    ctrl=copy.deepcopy(current)
                    req=for_range(current,fps,fps+1,fmt)
                    plan=plan_range_render(current,req,verified_asset_ids={'picture'})
                    self.assertTrue(plan['ok'])
                    self.assertFalse(plan['createdJob'])
                    self.assertEqual(plan['readiness'],'metadata_only')
                    self.assertEqual(plan['range'],{'startFrame':fps,'endFrameExclusive':fps+1,
                                                   'frameCount':1,'duration':{'numerator':1,'denominator':fps}})
                    self.assertEqual(plan['output'],{'preset':fmt,'extension':ext,'mimeType':mime,
                                                    'videoCodec':v,'audioCodec':a,'hasAlpha':False,
                                                    'fps':fps,'width':1280,'height':720})
                    self.assertEqual((plan['potentialClipCount'],plan['potentialVisualClipCount'],
                                      plan['potentialAudioClipCount']),(1,1,1))
                    self.assertEqual(current,ctrl)
                    self.assertNotIn('PRIVATE',str(plan))
                    self.assertNotIn('picture',str(plan))

    def test_bad_requests_stale_unsupported_empty_and_bounds(self):
        p=shot_project()
        q=for_range(p,30,31)
        for bounds in [(True,31),(30.0,31),('30',31)]:
            self.reason(p,q|{'startFrame':bounds[0],'endFrameExclusive':bounds[1]},'BAD_REQUEST')
        for K in ('filePath','command','verified_asset_ids','outputFolder','url'):
            self.reason(p,q|{K:'PRIVATE'},'BAD_REQUEST')
        for preset in ('hevc','prores4444Alpha','png','PRIVATE_CMD'):
            self.reason(p,q|{'preset':preset},'UNSUPPORTED_PRESET')
        for start,end in [(-1,0),(30,30),(32,31),(119,121)]:
            self.reason(p,q|{'startFrame':start,'endFrameExclusive':end},'INVALID_RANGE')
        self.reason(p,q|{'startFrame':60,'endFrameExclusive':61},'EMPTY_RANGE')  # Half-open: video ends exactly here.
        self.reason(p,q|{'startFrame':29,'endFrameExclusive':30},'EMPTY_RANGE')  # Video begins at the exclusive endpoint.
        self.reason(p,q|{'startFrame':65,'endFrameExclusive':70},'EMPTY_RANGE')
        self.reason(p|{'tracks': [{'id':'v1','type':'visual','muted':True},{'id':'a1','type':'audio'}]},q,'STALE_REVISION')
        wrong=shot_project();wrong['name']='PRIVATE_EDITED'
        self.reason(wrong,q,'STALE_REVISION')
        self.reason(p,q|{'projectId':'other'},'PROJECT_MISMATCH')
        bad=shot_project();bad['fps']=29
        self.reason(bad,for_range(bad,29,30),'BAD_SNAPSHOT')
        bad['fps']=30
        bad['clips'][0]['start']=0.1234
        self.reason(bad,for_range(bad,29,30),'BAD_SNAPSHOT')
        empty=shot_project();empty['clips']=[];empty['assets']=[]
        self.reason(empty,for_range(empty,0,1),'EMPTY_RANGE')

    def test_source_checks_and_no_file_or_process_calls(self):
        p=shot_project();q=for_range(p,30,31)
        self.reason(p,q,'SOURCE_VERIFICATION_REQUIRED')
        self.reason(p,q,'MISSING_SOURCE',verified_asset_ids=set())
        self.reason(p,q,'BAD_SOURCE_ATTESTATION',verified_asset_ids={'picture','PRIVATE_EXTRA'})
        self.reason(p,q,'BAD_SOURCE_ATTESTATION',verified_asset_ids=['/PRIVATE_FILE'])
        p['clips'][0]['assetId']='unknown'
        self.reason(p,for_range(p,30,31),'MISSING_SOURCE',verified_asset_ids={'picture'})
        p=shot_project();p['clips'][0]['sourceIn']=1.5
        self.reason(p,for_range(p,30,31),'SOURCE_WINDOW_INVALID',verified_asset_ids={'picture'})
        p=shot_project();p['assets'].append({'id':'unused','type':'image'})
        self.reason(p,for_range(p,30,31),'MISSING_SOURCE',verified_asset_ids={'picture'})
        p=shot_project();q=for_range(p,30,31)
        with (mock.patch('builtins.open',side_effect=AssertionError('no file reads')),
              mock.patch.object(Path,'open',side_effect=AssertionError('no path access')),
              mock.patch.object(os,'open',side_effect=AssertionError('no low-level file access')),
              mock.patch.object(subprocess,'Popen',side_effect=AssertionError('no process allowed'))):
            self.assertTrue(plan_range_render(p,q,verified_asset_ids={'picture'})['ok'])

    def test_malformed_transition_returns_fixed_error(self):
        for value in (None, [], '/PRIVATE_PATH',
                      {'kind': ['pushLeft'], 'fromId': 'cut1', 'duration': 1},
                      {'kind': 'pushLeft', 'fromId': ['/PRIVATE'], 'duration': 1},
                      {'kind': 'pushLeft', 'fromId': 'cut1', 'duration': {'seconds': 1}},
                      {'kind': 'pushLeft', 'fromId': 'cut1', 'duration': 10**400}):
            with self.subTest(value=type(value), text=str(value)[:50]):
                p=shot_project()
                p['clips'][0]['transition']=value
                self.reason(p,for_range(p,30,31),'BAD_SNAPSHOT',verified_asset_ids={'picture'})

    def test_silent_muted_text_only_and_spatial_limitation(self):
        p=shot_project();p['clips'][0]['opacity']=0;p['clips'][0]['volume']=0
        self.reason(p,for_range(p,30,31),'EMPTY_RANGE')
        text=shot_project();text['clips']=text['clips'][1:];text['assets']=[]
        self.assertTrue(plan_range_render(text,for_range(text,90,91))['ok'])
        muted=shot_project();muted['tracks'][0]['muted']=True
        self.reason(muted,for_range(muted,30,31),'EMPTY_RANGE')
        p=shot_project();p['clips'][0]['lutId']='a-local-cube'
        self.reason(p,for_range(p,30,31),'UNSUPPORTED_CLIP_FEATURE',verified_asset_ids={'picture'})

        p=shot_project();p['tracks'].insert(0,{'id':'below','type':'visual'})
        p['assets'].append({'id':'still','type':'image'})
        p['clips'].extend([{'id':'in','kind':'image','trackId':'v1','start':1.5,'duration':1,'assetId':'still',
                           'transition':{'kind':'pushLeft','fromId':'cut1','duration':.5}},
                          {'id':'background','kind':'text','trackId':'below','start':1.5,'duration':.5,'text':'PRIVATE'}])
        self.reason(p,for_range(p,45,46),'UNSUPPORTED_TRANSITION_LAYOUT',
                    verified_asset_ids={'picture','still'})
        self.assertTrue(plan_range_render(p,for_range(p,31,32),verified_asset_ids={'picture','still'})['ok'])


if __name__=='__main__':
    unittest.main()
