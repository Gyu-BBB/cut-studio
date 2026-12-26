"""Prepared pure tests; never invoke real FFprobe here."""
import unittest
from contextlib import contextmanager
import source_profile_suggestion as s
ID='a'*32

def asset(w=1920,h=1080,fps='25/1'):
    return {'id':ID,'type':'video','hasAudio':False,'width':w,'height':h,
        'sourceTechnical':{'container':'mp4','videoCodec':'h264','videoProfile':'high','declaredRate':fps,
                           'clockStatus':'timescale_reported','audioTrackCount':0,'audioCodecs':[]}}

class Profile(unittest.TestCase):
    def test_exact_supported_scope(self):
        self.assertEqual(s.candidate(asset()),(1920,1080,25))
        self.assertEqual(s.candidate(asset(720,1280,'50/1')),(720,1280,50))
        for a in (asset(720,1280,'25/1'),asset(1920,1080,'25000/1001'),asset(1920,1080,'25/2'),
                  asset(True,1080),dict(asset(),hasAudio=True),dict(asset(),type='image'),
                  dict(asset(),sourceTechnical={**asset()['sourceTechnical'],'clockStatus':'unknown'}),
                  dict(asset(),sourceTechnical={**asset()['sourceTechnical'],'audioTrackCount':1,'audioCodecs':['aac']})):
            with self.assertRaises(ValueError):s.candidate(a)
    def test_request_and_proof(self):
        a=asset();called=[]
        @contextmanager
        def registry(media,ids,ffprobe,validate,probe):
            self.assertEqual(ids,[ID])
            def verify(aid,fps,dims):
                called.append((aid,fps,dims));return {'streams':[{'codec_name':'h264'}],'format':{}}
            yield lambda _: (a,None),None,None,verify,None
        self.assertEqual(s.suggest({'assetId':ID},None,None,None,registry=registry),
                         {'assetId':ID,'profile':{'width':1920,'height':1080,'fps':25}})
        self.assertEqual(called,[(ID,25,(1920,1080))])
        for req in ({'assetId':ID,'fps':25},{'assetId':'../bad'}, {'assetId':[ID]}):
            with self.assertRaises(ValueError):s.suggest(req,None,None,None,registry=registry)
    def test_verifier_failure_and_postcheck_refuse(self):
        for reason in ('verify','side','post','rotate','rotation','matrix','codec','formatTags'):
            @contextmanager
            def registry(*_):
                def verify(*_):
                    if reason=='verify':raise ValueError('unknown')
                    stream={'codec_name':'h264'};fmt={}
                    if reason=='side':stream['side_data_list']=[{'rotation':90}]
                    if reason=='rotate':stream['tags']={'RoTaTe':'0'}
                    if reason=='rotation':fmt['tags']={'ROTATION':'90'}
                    if reason=='matrix':stream['tags']={'Display Matrix':''}
                    if reason=='codec':stream['codec_name']='prores'
                    if reason=='formatTags':fmt['tags']=['rotation']
                    return {'streams':[stream],'format':fmt}
                yield lambda _:(asset(),None),None,None,verify,None
                if reason=='post':raise ValueError('changed')
            with self.assertRaisesRegex(ValueError,s.ERROR):s.suggest({'assetId':ID},None,None,None,registry=registry)
if __name__=='__main__':unittest.main()
