"""Synthetic data-only FCP7 migration checks; no media paths opened."""
import copy
import unittest
import xml.etree.ElementTree as ET

import exchange
from qa.test_exchange import fixture,read_asset
from mcp_approved_fcp7 import RELINK,_projection,render_relink_xml
from mcp_approved_fcp7_import import _canonical
from mcp_read_store import ReadFault


class Fcp7LossGuards(unittest.TestCase):
    def setUp(self):
        self.wire=exchange.export_xml(fixture(),read_asset)['xml']
        self.ids=['cam1','photo','sound','plain']

    def changed(self,edit):
        doc=ET.fromstring(self.wire)
        edit(doc)
        return ET.tostring(doc,encoding='unicode')

    def load(self,xml=None,read=read_asset,validate=lambda p:p,separate=False):
        return exchange.import_xml({'xml':xml or self.wire,'assetIds':self.ids,
                                    'preserveLinkedAudio':separate},read,validate)

    def test_explicit_in_out_mismatch_and_invalid_out_refused(self):
        for value in ('0','44','999','-1','garbage',''):
            with self.subTest(out=value):
                def edit(doc):
                    doc.find(".//clipitem[@id='cut-voc']/out").text=value
                with self.assertRaisesRegex(ValueError,'원본 인·아웃'):
                    self.load(self.changed(edit))
        def duplicate(doc):
            node=doc.find(".//clipitem[@id='cut-voc']")
            node.append(copy.deepcopy(node.find('out')))
        with self.assertRaisesRegex(ValueError,'원본 인·아웃'):
            self.load(self.changed(duplicate))

    def test_ambiguous_source_clock_fields_are_refused(self):
        def duplicate(doc,field):
            node=doc.find(".//clipitem[@id='cut-voc']")
            node.append(copy.deepcopy(node.find(field)))
        for field in ('start','end','in'):
            with self.subTest(field=field),self.assertRaisesRegex(ValueError,'원본 인·아웃'):
                self.load(self.changed(lambda doc:duplicate(doc,field)))
        with self.assertRaisesRegex(ValueError,'프레임 속도'):
            self.load(self.changed(lambda doc:duplicate(doc,'rate')))
        def malformed(doc):
            doc.find(".//clipitem[@id='cut-voc']/rate/ntsc").text='unknown'
        with self.assertRaisesRegex(ValueError,'프레임 속도'):
            self.load(self.changed(malformed))

    def test_standalone_and_embedded_audio_explicit_out(self):
        for identifier in ('cut-ac','source-audio-v1c'):
            def edit(doc):
                end=doc.find(".//clipitem[@id='%s']/out"%identifier)
                end.text=str(int(end.text)+1)
            with self.subTest(id=identifier),self.assertRaisesRegex(ValueError,'원본 인·아웃'):
                self.load(self.changed(edit))

    def test_still_and_legacy_missing_out_compatible(self):
        def edit(doc):
            moving=doc.find(".//clipitem[@id='cut-voc']")
            moving.remove(moving.find('out'))
            # Source-time conventions on stills do not describe native media frames.
            doc.find(".//clipitem[@id='cut-v2c']/out").text='999'
        actual=self.load(self.changed(edit))['project']
        baseline=self.load()['project']
        fields=('assetId','trackId','kind','start','duration','sourceIn')
        self.assertEqual([tuple(c[k] for k in fields) for c in actual['clips']],
                         [tuple(c[k] for k in fields) for c in baseline['clips']])

    def test_mixed_declared_rate_exact_seconds_and_fractional_start(self):
        def edit(doc,start=30,end=90):
            # One second of a 60 fps source in a 30 fps project.
            node=doc.find(".//clipitem[@id='cut-voc']")
            node.find('rate/timebase').text='60'
            node.find('in').text=str(start)
            node.find('out').text=str(end)
            for rate in ('file/rate/timebase','file/media/video/samplecharacteristics/rate/timebase'):
                node.find(rate).text='60'
        ok=self.load(self.changed(edit))['project']
        clip=next(c for c in ok['clips'] if c['assetId']=='plain')
        self.assertEqual((clip['sourceIn'],clip['duration']),(.5,1.))
        with self.assertRaisesRegex(ValueError,'정확히 표현'):
            self.load(self.changed(lambda doc:edit(doc,31,91)))
        with self.assertRaisesRegex(ValueError,'원본 인·아웃'):
            self.load(self.changed(lambda doc:edit(doc,30,60)))

    def test_exact_registered_video_bound_in_seconds_not_xml_units(self):
        # Native exporter writes sequence-rate source coordinate units. This
        # source actually advertises 60 fps, but its exact seconds still fit.
        def registered(frames,key='reverseSource'):
            def read(uid):
                row,path=read_asset(uid)
                return (dict(row,**{key:{'fps':60,'frames':frames}}),path) if uid=='plain' else (row,path)
            return read
        self.load(read=registered(90))
        for key in ('reverseSource','rgbVideoSource'):
            with self.subTest(key=key):
                self.load(read=registered(90,key))
                # Declared container duration remains six seconds; known video
                # frame bound is one frame shorter than the XML's exact end.
                with self.assertRaisesRegex(ValueError,'프레임 또는 샘플 범위'):
                    self.load(read=registered(89,key))
        def unknown_or_malformed(uid):
            row,p=read_asset(uid)
            return (dict(row,reverseSource={'fps':60,'frames':True}),p) if uid=='plain' else (row,p)
        with self.assertRaisesRegex(ValueError,'프레임 또는 샘플 범위'):
            self.load(read=unknown_or_malformed)

    def test_exact_registered_audio_bound_and_unknown_legacy(self):
        self.load()  # old source registration does not prove sample count
        def registered(n):
            def read(uid):
                row,p=read_asset(uid)
                return (dict(row,nativeWavSamples=n),p) if uid=='sound' else (row,p)
            return read
        self.load(read=registered(72000))
        with self.assertRaisesRegex(ValueError,'프레임 또는 샘플 범위'):
            self.load(read=registered(71999))

    def test_relink_name_path_conflict_refused_but_unknown_hint_preserved(self):
        def edit(doc,path):
            doc.find(".//file[@id='cs-plain']/pathurl").text=path
        # Both hints match known but different registered asset IDs.
        with self.assertRaisesRegex(ValueError,'서로 다른 등록 파일'):
            self.load(self.changed(lambda doc:edit(doc,'file:///not-opened/cam1.mp4')))
        # Unknown external URL remains a name hint, never opened.
        ok=self.load(self.changed(lambda doc:edit(doc,'https://never-contact.invalid/old-name.mp4')))['project']
        self.assertIn('plain',{c['assetId'] for c in ok['clips']})

    def test_explicit_equal_duration_timeremap_is_not_an_ordinary_cut(self):
        def edit(doc):
            item=doc.find(".//clipitem[@id='cut-voc']")
            ET.SubElement(ET.SubElement(ET.SubElement(item,'filter'),'effect'),'effectid').text='timeremap'
        with self.assertRaisesRegex(ValueError,'시간 리매핑'):
            self.load(self.changed(edit))

    def test_validator_cannot_clamp_remove_or_reassign_cut(self):
        for field,value in (('duration',.5),('sourceIn',.25),('start',0.),
                            ('assetId','cam1'),('trackId','a1'),('kind','audio')):
            def validate(project):
                # This intentionally mutates the raw argument in place.
                next(c for c in project['clips'] if c['assetId']=='plain')[field]=value
                return project
            with self.subTest(field=field),self.assertRaisesRegex(ValueError,'정확히 유지'):
                self.load(validate=validate)
        def drop(project):
            project['clips'].pop()
            return project
        with self.assertRaisesRegex(ValueError,'정확히 유지'):
            self.load(validate=drop)
        # Order itself is not a timing loss.
        def reorder(project):
            project['clips'].reverse()
            return project
        self.assertEqual(len(self.load(validate=reorder)['project']['clips']),4)

    def test_mock_validator_clamps_legacy_rounding_at_media_end(self):
        def read(uid):
            item,p=read_asset(uid)
            # 1.49 seconds is within the former 1-frame tolerance. The real
            # ordinary validator floors the end to frame 44 and clips length.
            return (dict(item,duration=1.49),p) if uid=='plain' else (item,p)
        def native_timing_model(p):
            item=next(c for c in p['clips'] if c['assetId']=='plain')
            item['duration']=(44-15)/30
            return p
        with self.assertRaisesRegex(ValueError,'정확히 유지'):
            self.load(read=read,validate=native_timing_model)

    def test_existing_mcp_canonical_import_projection_remains_exact(self):
        # The real approved MCP route first reserializes a canonical strict
        # bounded XML, then uses this same native parser. Exercise both pure
        # entry points without file I/O, SDK, or probing an actual source.
        asset={'id':'ownedclip','name':RELINK.name,'type':'video','duration':1.,
               'width':1280,'height':720,'hasAudio':True}
        project={'width':1280,'height':720,'fps':30,
                 'tracks':[{'id':'v1','name':'Video','type':'visual'}],
                 'assets':[{'id':'ownedclip'}],
                 'clips':[{'id':'v1c','trackId':'v1','kind':'video','assetId':'ownedclip',
                           'start':0.,'sourceIn':1/30,'duration':2/30},
                          {'id':'v2c','trackId':'v1','kind':'video','assetId':'ownedclip',
                           'start':3/30,'sourceIn':4/30,'duration':3/30}]}
        body=render_relink_xml(_projection(project,'ownedclip',30),asset,30)
        xml,expected=_canonical(body,asset,30)
        def mapped(a):
            self.assertEqual(a,'ownedclip')
            return asset,RELINK
        def linked(a,fps):
            self.assertEqual((a,fps),('ownedclip',30))
        result=exchange.import_xml({'xml':xml,'assetIds':['ownedclip'],'preserveLinkedAudio':True},
                                   mapped,lambda p:p,linked)
        self.assertEqual(result['ignoredFeatures'],0)
        clips={c['id']:c for c in result['project']['clips']}
        video=sorted((c for c in clips.values() if c['kind']=='video'),key=lambda c:c['start'])
        self.assertEqual(len(video),len(expected))
        for c,want in zip(video,expected,strict=True):
            a=clips[c['avPeerId']]
            self.assertEqual(a['avOriginId'],c['id'])
            for k in ('start','sourceIn','duration'):
                self.assertEqual((c[k],a[k]),(want[k],want[k]))
        bad=body.replace(b'<out>3</out>',b'<out>4</out>',1)
        self.assertNotEqual(bad,body)
        with self.assertRaises(ReadFault):
            _canonical(bad,asset,30)


if __name__=='__main__':
    unittest.main()
