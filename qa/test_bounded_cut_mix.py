"""Guard tests; no subprocess or user media."""
import copy
import unittest
from bounded_cut_mix import candidate,stream_signature,graph_filters,untagged_opaque_signature
from rec709_export import NEUTRAL


def fixture():
    clips=[];assets=[]
    for i in range(3):
        ident=f'a{i}'
        clips.append(dict(NEUTRAL,id=f'c{i}',trackId='v1',assetId=ident,kind='video',start=i,duration=1,sourceIn=0))
        assets.append(dict(id=ident,type='video',duration=1,width=320,height=180,hasAudio=True,
                           nativeAacSamples=48000,reverseSource={'fps':30,'frames':30}))
    return dict(version=1,id='fixture',name='fixture',width=1280,height=720,fps=30,clips=clips,assets=assets,
                tracks=[dict(id='v1',type='visual',muted=False)])


class BoundedHardCutTest(unittest.TestCase):
    def test_strict_profile(self):
        p=fixture()
        self.assertEqual(candidate(p),(p['clips'],(320,180)))
        # Reverse JSON array order may not change chronological order.
        p['clips'].reverse()
        self.assertEqual([c['start'] for c in candidate(p)[0]],[0,1,2])

    def test_reject_other_timing_and_effect_profiles(self):
        edits=[
            ('clips',1,'start',1.1),('clips',1,'start',0.9),
            ('clips',1,'sourceIn',.1),('clips',1,'duration',.5),
            ('clips',1,'x',.3),('clips',1,'opacity',.9),('clips',1,'brightness',.1),
            ('clips',1,'effects',[{'type':'photoGray','enabled':True}]),
            ('clips',1,'ratePercent',200),('clips',1,'freezeAt',0),('clips',1,'audioDetached',True),
            ('clips',1,'audioFadeOut',.1),('clips',1,'assetId','a0'),
            ('assets',1,'width',640),('assets',1,'height',181),
            ('assets',1,'hasAudio',False),('assets',1,'nativeAacSamples',47999),
            ('assets',1,'reverseSource',{'fps':25,'frames':25}),
            ('assets',1,'colorConversion',{'mode':'hdr'}),('tracks',0,'muted',True),
            ('tracks',0,'audioGainDb',1),('tracks',0,'audioSolo',True),
        ]
        for key,i,field,value in edits:
            with self.subTest(key=key,field=field,value=value):
                p=fixture();p[key][i][field]=value;self.assertIsNone(candidate(p))
        for changes in ({'fps':25},{'trackAdjustment':{}},{'trackColorAdjustment':{}},{'clips':fixture()['clips'][:2]}):
            self.assertIsNone(candidate(fixture()|changes))

    def test_packet_and_decoded_frame_clock_color(self):
        row=dict(pix_fmt='yuv420p',sample_aspect_ratio='1:1',color_range='tv',color_space='bt709',
                 color_transfer='bt709',color_primaries='bt709',chroma_location='left',width=320,height=180)
        d=dict(streams=[row|dict(codec_name='h264',field_order='progressive',avg_frame_rate='30/1',
            r_frame_rate='30/1',start_pts=0,time_base='1/30')],packets=[dict(pts=i,duration=1) for i in range(30)],
            frames=[row|dict(best_effort_timestamp=i,interlaced_frame=0) for i in range(30)])
        self.assertIsNotNone(stream_signature(d,30,(320,180)))
        for key,field,value in [('packets','duration',2),('packets','pts',0),
                                ('frames','best_effort_timestamp',1),('frames','pix_fmt','yuvj420p'),
                                ('frames','color_range','pc'),('frames','interlaced_frame',1)]:
            x=copy.deepcopy(d);x[key][5][field]=value;self.assertIsNone(stream_signature(x,30,(320,180)))

    def test_graph_has_single_scaled_overlay_no_delay_ring(self):
        p=fixture();g=[];graph_filters(p['clips'],(320,180),1280,720,[2,3,4],g)
        text=';'.join(g)
        self.assertEqual(text.count('scale='),1)
        self.assertEqual(text.count('overlay='),1)
        self.assertNotIn('adelay=',text)
        self.assertEqual(text.count('atrim=end_sample=48000'),3)

    def test_opaque_bypass_rejects_any_tagged_color_field(self):
        signature=('yuv420p',None,None,None,None,'left','1:1')
        self.assertTrue(untagged_opaque_signature(signature))
        for i,value in zip(range(1,5),('tv','bt709','bt709','bt709')):
            tagged=list(signature);tagged[i]=value
            self.assertFalse(untagged_opaque_signature(tagged))

    def test_opaque_bypass_requires_verified_metadata_and_exact_aspect(self):
        p=fixture()
        for permitted,dims,w,h,wanted in (
            (True,(320,180),1280,720,True),
            (False,(320,180),1280,720,False),
            (True,(320,180),720,720,False),
            (True,(320,180),1282,720,False)):
            g=[]
            self.assertEqual(graph_filters(p['clips'],dims,w,h,[2,3,4],g,direct_opaque=permitted),wanted)
            text=';'.join(g)
            self.assertEqual('overlay=' in text,not wanted)
            self.assertEqual('colorchannelmixer=' in text,not wanted)
            self.assertEqual(text.count('scale='),1)


if __name__=='__main__':unittest.main()
