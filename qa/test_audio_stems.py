import unittest
from audio_stems import plan, append_mix, LIMIT, NO_TRACKS, REVERSE


def fixture(tracks=3, clips=1):
    return {'fps':25,'assets':[{'id':'wav','hasAudio':True},{'id':'plain','hasAudio':False}],
            'tracks':[{'id':f'a-{i}','name':'Track/label','muted':i==1} for i in range(tracks)],
            'clips':[{'id':f'c-{i}-{j}','assetId':'wav','kind':'audio','trackId':f'a-{i}'}
                     for i in range(tracks) for j in range(clips)]}


class StemsPlan(unittest.TestCase):
    def test_range_samples_fixed_names_and_same_track_mapping(self):
        project=fixture()
        project['tracks'][2]['audioSolo']=True
        item=plan(project,(4,10),20)
        self.assertEqual((item.start_sample,item.end_sample,item.extent),(7680,19200,11520))
        self.assertEqual([x.routing for x in item.stems],['excludedBySolo','muted','preserved'])
        self.assertEqual([x.filename for x in item.stems],['track-01.wav','track-02.wav','track-03.wav'])
        graph=[]
        append_mix(graph,item,{'a-0':[],'a-1':[],'a-2':['a2']})
        self.assertTrue(graph[0].startswith('[0:a]asplit=3'))
        self.assertIn('[stemzero2][a2]amix=inputs=2:duration=first:normalize=0',graph[-1])
        self.assertIn('atrim=start_sample=7680:end_sample=19200',graph[-1])
        self.assertNotIn('alimiter',';'.join(graph))

    def test_bounds_and_explicit_refusals(self):
        cases=[(fixture(7),None,25,LIMIT),(fixture(6,5),None,25,LIMIT),(fixture(),None,751,LIMIT),
               (fixture(),(2,2),25,LIMIT),(fixture(),(0,26),25,LIMIT)]
        blank=fixture()
        for clip in blank['clips']:clip['assetId']='plain'
        reverse=fixture();reverse['clips'][0]['reverseAudio']=True
        cases.extend([(blank,None,25,NO_TRACKS),(reverse,None,25,REVERSE)])
        for project,region,end,message in cases:
            with self.subTest(region=region,end=end),self.assertRaisesRegex(ValueError,message):
                plan(project,region,end)


if __name__=='__main__':
    unittest.main()
