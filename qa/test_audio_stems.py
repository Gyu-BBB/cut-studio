import json
import tempfile
from pathlib import Path
import unittest
import zipfile
from audio_stems import plan, append_mix, pack, selected, LIMIT, NO_TRACKS, ZIP_WRITE_CHUNK, SELECT_TRACK, TRACK_OPTION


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
        cases.append((blank,None,25,NO_TRACKS))
        for project,region,end,message in cases:
            with self.subTest(region=region,end=end),self.assertRaisesRegex(ValueError,message):
                plan(project,region,end)

    def test_selected_preserves_original_output_name_and_route(self):
        project=fixture()
        project['tracks'][2]['audioSolo']=True
        original=plan(project,(1,9),25)
        track=selected(original,'a-0')
        self.assertEqual((track.stems[0].filename,track.stems[0].routing,track.extent),
                         ('track-01.wav','excludedBySolo',15360))
        self.assertEqual(len(original.stems),3)
        with self.assertRaisesRegex(ValueError,SELECT_TRACK):
            selected(original,'unavailable')
        with self.assertRaisesRegex(ValueError,TRACK_OPTION):
            selected(plan(project,None,25,True),'a-0')

    def test_cancellation_checks_before_each_archive_chunk(self):
        item=plan(fixture(1),None,25)
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            samples=b'\x01'* (item.extent*8)
            (folder/'track-01.wav').write_bytes(samples)
            result=folder/'staging.zip'
            def probe(_):
                return json.dumps({'streams':[{'codec_type':'audio','codec_name':'pcm_f32le',
                    'sample_rate':'48000','channels':2,'time_base':'1/48000','duration_ts':item.extent}]}).encode()
            checks=[]
            def cancel(pct):
                checks.append(pct)
                return len(checks)<4
            self.assertFalse(pack('ffprobe',folder,result,item,cancel,probe))
            self.assertEqual(checks,[91]*4)
            with zipfile.ZipFile(result) as archive:
                self.assertEqual(archive.namelist(),['track-01.wav'])
                self.assertEqual(archive.read('track-01.wav'),samples[:ZIP_WRITE_CHUNK])


if __name__=='__main__':
    unittest.main()
