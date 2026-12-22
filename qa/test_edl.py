import pathlib,sys,unittest,re
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import edl

DATA={
 'a':({'id':'a','type':'video','name':'카메라 A.mp4','duration':60,'hasAudio':True},pathlib.Path('/tmp/a.mp4')),
 'a_copy':({'id':'a_copy','type':'video','name':'카메라 A.mp4','duration':60,'hasAudio':False},pathlib.Path('/tmp/a_copy.mp4')),
 'b':({'id':'b','type':'video','name':'Camera B.mp4','duration':60,'hasAudio':False},pathlib.Path('/tmp/b.mp4')),
 'tone':({'id':'tone','type':'audio','name':'Tone.wav','duration':8,'hasAudio':True},pathlib.Path('/tmp/tone.wav')),
}
read=DATA.__getitem__
asset_ids=['a','b','tone']
def clip(i,track,kind,aid,start,dur,source=0):
    return {'id':i,'trackId':track,'kind':kind,'assetId':aid,'start':start,'duration':dur,'sourceIn':source}
def fixture():
    return {'version':1,'name':'한글 EDL validation','fps':25,'width':1280,'height':720,
        'tracks':[{'id':'v','type':'visual','muted':False},{'id':'v2','type':'visual','muted':True},
                  {'id':'a','type':'audio','muted':False}],
        'clips':[
            clip('1','v','video','a',.08,1.24,2.12),clip('2','v','video','b',2.,.76,7.0),
            clip('3','v','video','a',3.8,1.2,.12),clip('4','a','audio','tone',0,2.),
            clip('5','v2','video','b',5,1.),clip('6','v','text',None,0,1.)]}
def imp(text,**overrides):
    payload={'edl':text,'fps':25,'width':1280,'height':720,'assetIds':asset_ids}|overrides
    return edl.import_edl(payload,read,lambda p:p)
def foreign(*events):
    return 'TITLE: Import review\nFCM: NON-DROP FRAME\n\n'+'\n'.join(events)
class EdlTest(unittest.TestCase):
    def test_timecode(self):
        for fps in edl.RATES:
            for i in (0,1,fps-1,fps,fps*60-1,12987,23*3600*fps):
                self.assertEqual(edl.tc_parse(edl.tc(i,fps),fps),i)
        for bad in ('00:60:00:00','24:00:00:00','00:00:00:25','03:02:01;00'):
            with self.assertRaises(ValueError):edl.tc_parse(bad,25)
    def test_real_round_trip_timing_and_warnings(self):
        p=fixture();p['clips'][0]['maskKeys']=[{'t':0}];p['markers']=[{'time':1}];p['exportRange']={'in':.5,'out':2}
        reply=edl.export_edl(p,read);d=imp(reply['edl'])['project']
        self.assertEqual(d['name'],p['name'])
        self.assertEqual(d['fps'],25);self.assertEqual(d['width'],1280)
        self.assertEqual((reply['cuts'],reply['omittedClips'],reply['omittedEffects'],reply['omittedSourceAudio'],reply['omittedMarkers'],reply['ignoredRange']),(3,3,1,2,1,True))
        self.assertEqual([(c['assetId'],c['start'],c['duration'],c['sourceIn']) for c in d['clips']],
                         [(c['assetId'],c['start'],c['duration'],c['sourceIn']) for c in p['clips'][:3]])
        self.assertTrue(all(not c['volume'] for c in d['clips']))
        self.assertEqual(reply['edl'].count('R0000001 V'),2)
        self.assertNotIn('/tmp',reply['edl'])
    def test_foreign_nonzero_timecode_and_no_open(self):
        text=foreign('001 TAPE0001 V C 10:00:00:12 10:00:01:12 01:00:00:09 01:00:01:09',
                     '* FROM FILE: Z:\\unreadable\\Camera B.mp4')
        with self.assertRaisesRegex(ValueError,'시작'):imp(text)
        result=imp(text,recordOrigin='01:00:00:00',sourceOrigin='10:00:00:00')['project']['clips'][0]
        self.assertEqual((result['assetId'],result['start'],result['duration'],result['sourceIn']),('b',.36,1.,.48))
    def test_ambiguity_and_missing(self):
        text=edl.export_edl(fixture(),read)['edl']
        with self.assertRaisesRegex(ValueError,'여러'):imp(text,assetIds=['a','b','a_copy'])
        with self.assertRaisesRegex(ValueError,'먼저'):imp(text,assetIds=['b'])
        with self.assertRaisesRegex(ValueError,'달라'):imp(text,fps=24)
    def test_manual_reel_resolution_of_ambiguous_or_renamed_sources(self):
        for fps in edl.RATES:
            text=foreign('001 TAPE0001 V C 00:00:00:03 00:00:00:08 00:00:00:02 00:00:00:07',
                         '* FROM CLIP NAME: 카메라 A.mp4')
            self.assertEqual(edl.inspect_reels({'edl':text}),{'reels':[{'reel':'TAPE0001','cuts':1}]})
            for selected in ('a','a_copy'):
                result=imp(text,assetIds=['a','a_copy','b'],fps=fps,reelAssets={'TAPE0001':selected})['project']
                self.assertEqual(result['clips'][0]['assetId'],selected)
                self.assertEqual(result['clips'][0]['sourceIn'],3/fps)
                self.assertEqual(result['clips'][0]['duration'],5/fps)
            with self.assertRaisesRegex(ValueError,'릴과 일치'):
                imp(text,assetIds=['a','a_copy','b'],fps=fps,reelAssets={'TAPE0001':'b'})
            with self.assertRaisesRegex(ValueError,'등록 영상'):
                imp(text,fps=fps,reelAssets={'TAPE0001':'tone'})
            renamed=text.replace('카메라 A.mp4','foreign-unregistered.mp4')
            self.assertEqual(imp(renamed,fps=fps,reelAssets={'TAPE0001':'b'})['project']['clips'][0]['assetId'],'b')

    def test_black_gap_and_end(self):
        first='001 BL V C 00:00:00:00 00:00:00:20 00:00:00:00 00:00:00:20'
        video='002 REEL0001 V C 00:00:01:00 00:00:02:00 00:00:00:20 00:00:01:20'
        result=imp(foreign(first,video,'* FROM CLIP NAME: Camera B.mp4'))
        self.assertEqual(result['blackGaps'],1);self.assertEqual(result['project']['clips'][0]['start'],.8)
        with self.assertRaisesRegex(ValueError,'마지막'):
            imp(foreign(video,'* FROM CLIP NAME: Camera B.mp4','003 BL V C 00:00:00:00 00:00:00:10 00:00:01:20 00:00:02:05'))
    def test_deliberate_rejections(self):
        good=edl.export_edl(fixture(),read)['edl']
        variants=[good.replace('NON-DROP FRAME','DROP FRAME'),good.replace(' V     C ',' A     C ',1),
                  good.replace(' V     C ',' V     D 008 ',1),good.replace('FCM: NON-DROP FRAME',''),
                  good.replace('00:00:00:02', '00:00:00:27',1),good+'\x00',good+'\nM2 CAMERA 50 00:00:00:00',
                  good+'\n'+'a'*220000]
        for xml in variants:
            with self.subTest(text=repr(xml[:50])):
                with self.assertRaises(ValueError):imp(xml)
        p=fixture();p['tracks'][1]['muted']=False
        with self.assertRaisesRegex(ValueError,'트랙 하나'):edl.export_edl(p,read)
        p=fixture();p['clips'][1]['start']=.4
        with self.assertRaisesRegex(ValueError,'겹친'):edl.export_edl(p,read)
        p=fixture();p['clips'][1]['assetId']='a_copy'
        with self.assertRaisesRegex(ValueError,'이름이 같'):edl.export_edl(p,read)

if __name__=='__main__':unittest.main()
