"""Exact native FCP7 sequence NDF origin / loss refusal; no host or media."""

import copy
from pathlib import Path
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import aaf_export
import exchange
from mcp_approved_fcp7 import RELINK,_projection,render_relink_xml
from mcp_approved_fcp7_import import _canonical
from mcp_read_store import ReadFault
from qa.test_exchange import fixture,read_asset


def metadata(fps):
    # Owned synthetic metadata only, no paths are opened.
    return {
        'v':({'id':'v','name':'Synthetic still-free picture.mp4','type':'video','duration':5.0,
              'width':1280,'height':720,'hasAudio':False,'rgbVideoSource':{'fps':fps,'frames':5*fps}},
             Path('/NEVER-OPEN-XML-SOURCE/picture.mp4')),
        'a':({'id':'a','name':'Synthetic silent PCM.wav','type':'audio','duration':5.0,
              'width':0,'height':0,'hasAudio':True,'aafPcmSource':{'samples':240000},'aafMonoSource':True},
             Path('/NEVER-OPEN-XML-SOURCE/silent.wav')),
    }


def spec(fps,origin):
    return {'version':1,'name':'Synthetic NDF sequence','width':1280,'height':720,'fps':fps,
            'tracks':[{'id':'v','name':'Picture','type':'visual'},{'id':'a','name':'Sound','type':'audio'}],
            'assets':[{'id':'v'},{'id':'a'}],
            'clips':[dict(id='cv',trackId='v',kind='video',assetId='v',start=1/fps,sourceIn=2/fps,duration=5/fps),
                     dict(id='ca',trackId='a',kind='audio',assetId='a',start=1,sourceIn=2/fps,duration=4/fps)],
            **({'aafTimecode':{'fps':fps,'startFrame':origin}} if origin else {})}


def changed(raw,fn):
    root=ET.fromstring(raw)
    fn(root)
    return ET.tostring(root,encoding='unicode')


def mutate(path,value):
    return lambda root:setattr(root.find(path),'text',value)


def duplicate(path,name):
    return lambda root:root.find(path).append(copy.deepcopy(root.find(path+'/'+name)))


class Fcp7SequenceScope(unittest.TestCase):
    def setUp(self):
        self.wire=exchange.export_xml(fixture(),read_asset)['xml']
        self.ids=['cam1','photo','sound','plain']

    def load(self,xml=None,validate=lambda d:d,reader=read_asset):
        return exchange.import_xml({'xml':xml or self.wire,'assetIds':self.ids},reader,validate)

    def test_exact_native_roundtrip_with_nondrop_origin_and_aaf_plan(self):
        from server import validate
        for fps in (24,25,30):
            with self.subTest(fps=fps):
                origin=3723*fps+7
                assets=metadata(fps)
                native=lambda raw:validate(raw,isolated_assets=assets)
                wanted=native(spec(fps,origin))
                exported=exchange.export_xml(wanted,assets.__getitem__)
                self.assertFalse(exported['omittedItems'])
                root=ET.fromstring(exported['xml'])
                self.assertEqual(root.findtext('sequence/timecode/string'),'01:02:03:07')
                self.assertEqual(root.findtext('sequence/timecode/frame'),str(origin))
                result=exchange.import_xml({'xml':exported['xml'],'assetIds':['v','a']},assets.__getitem__,native)
                back=result['project']
                self.assertFalse(result['omittedItems'])
                self.assertEqual(back['aafTimecode'],{'fps':fps,'startFrame':origin})
                fields=('assetId','kind','start','duration','sourceIn','volume')
                self.assertEqual(sorted(tuple(c[k] for k in fields) for c in wanted['clips']),
                                 sorted(tuple(c[k] for k in fields) for c in back['clips']))
                reopened=native(back)
                self.assertEqual(reopened,back)
                again=ET.fromstring(exchange.export_xml(reopened,assets.__getitem__)['xml'])
                self.assertEqual(again.findtext('sequence/timecode/string'),'01:02:03:07')
                self.assertEqual(again.findtext('sequence/timecode/frame'),str(origin))
                # The established AAF native plan consumes the same existing
                # stored clock metadata. No physical media or AAF worker runs.
                plan=aaf_export.ready(reopened,native)
                self.assertEqual(plan['compositionStartFrame'],origin)
                u=48000//fps
                self.assertEqual(plan['tracks']['video']['cuts'],[[1,2,5,0]])
                self.assertEqual(plan['tracks']['audio']['cuts'],[[48000,2*u,4*u,0]])

    def test_zero_and_absent_legacy_metadata_still_allowed(self):
        original=self.load()
        self.assertNotIn('aafTimecode',original['project'])
        def absent(root):
            seq=root.find('sequence')
            seq.remove(seq.find('timecode'))
            seq.remove(seq.find('rate'))
            fmt=seq.find('media/video/format/samplecharacteristics')
            for tag in ('rate','anamorphic','pixelaspectratio','fielddominance'):
                fmt.remove(fmt.find(tag))
        legacy=self.load(changed(self.wire,absent))
        self.assertNotIn('aafTimecode',legacy['project'])
        self.assertEqual(legacy['ignoredFeatures'],original['ignoredFeatures'])
        fields=('kind','assetId','trackId','start','duration','sourceIn')
        self.assertEqual([tuple(c[k] for k in fields) for c in legacy['project']['clips']],
                         [tuple(c[k] for k in fields) for c in original['project']['clips']])

    def test_invalid_explicit_sequence_clock_geometry_never_relinks(self):
        rate='sequence/rate';fmt='sequence/media/video/format/samplecharacteristics'
        cases=[(mutate(rate+'/ntsc','broken'),exchange.SEQUENCE_CLOCK_ERROR),
               (mutate(rate+'/timebase','not-a-number'),exchange.SEQUENCE_CLOCK_ERROR),
               (duplicate('sequence','rate'),exchange.SEQUENCE_CLOCK_ERROR),
               (duplicate(rate,'timebase'),exchange.SEQUENCE_CLOCK_ERROR),
               (mutate(fmt+'/rate/timebase','25'),exchange.SEQUENCE_CLOCK_ERROR),
               (mutate(fmt+'/rate/ntsc','TRUE'),exchange.SEQUENCE_CLOCK_ERROR),
               (mutate(fmt+'/width','not-a-number'),exchange.SEQUENCE_GEOMETRY_ERROR),
               (mutate(fmt+'/height','720'),exchange.SEQUENCE_GEOMETRY_ERROR),
               (mutate(fmt+'/anamorphic','TRUE'),exchange.SEQUENCE_GEOMETRY_ERROR),
               (mutate(fmt+'/pixelaspectratio','NTSC-CCIR 601'),exchange.SEQUENCE_GEOMETRY_ERROR),
               (mutate(fmt+'/fielddominance','upper'),exchange.SEQUENCE_GEOMETRY_ERROR),
               (duplicate(fmt,'width'),exchange.SEQUENCE_GEOMETRY_ERROR),
               (duplicate('sequence/media/video','format'),exchange.SEQUENCE_GEOMETRY_ERROR)]
        with patch('builtins.open',side_effect=AssertionError('no media open')):
            for change,message in cases:
                with self.subTest(message=message),self.assertRaisesRegex(ValueError,message):
                    self.load(changed(self.wire,change),reader=lambda aid:self.fail('sequence preflight must precede relink'))

    def test_invalid_origin_rate_display_string_and_frame_refused(self):
        tc='sequence/timecode'
        cases=[mutate(tc+'/frame','1'),mutate(tc+'/frame','-1'),
               mutate(tc+'/frame','bogus'),mutate(tc+'/string','00:00:00;00'),
               mutate(tc+'/displayformat','DF'),mutate(tc+'/rate/timebase','25'),
               mutate(tc+'/rate/ntsc','TRUE'),duplicate('sequence','timecode'),
               duplicate(tc,'string'),duplicate(tc+'/rate','ntsc'),
               lambda root:root.find(tc).remove(root.find(tc+'/frame'))]
        for change in cases:
            with self.subTest(change=change),self.assertRaisesRegex(ValueError,exchange.SEQUENCE_ORIGIN_ERROR):
                self.load(changed(self.wire,change),reader=lambda aid:self.fail('bad timecode looked up media'))

    def test_nonzero_high_rate_and_24_hour_wrap_are_refused(self):
        assets=metadata(50)
        wire=exchange.export_xml(spec(50,0),assets.__getitem__)['xml']
        self.assertNotIn('aafTimecode',exchange.import_xml({'xml':wire,'assetIds':['v','a']},assets.__getitem__,lambda x:x)['project'])
        def origin(root,label,frame):
            tc=root.find('sequence/timecode')
            tc.find('frame').text=str(frame);tc.find('string').text=label
        with self.assertRaisesRegex(ValueError,exchange.SEQUENCE_ORIGIN_ERROR):
            exchange.import_xml({'xml':changed(wire,lambda r:origin(r,'00:00:01:00',50)),'assetIds':['v','a']},
                                lambda aid:self.fail('unrepresentable origin looked up media'),lambda x:x)
        with self.assertRaisesRegex(ValueError,exchange.SEQUENCE_LENGTH_ERROR):
            self.load(changed(self.wire,lambda r:origin(r,'23:59:59:29',86400*30-1)))

    def test_declared_duration_loss_cannot_be_hidden(self):
        with self.assertRaisesRegex(ValueError,exchange.SEQUENCE_LENGTH_ERROR):
            self.load(changed(self.wire,mutate('sequence/duration','1')))
        with self.assertRaisesRegex(ValueError,exchange.SEQUENCE_LENGTH_ERROR):
            self.load(changed(self.wire,mutate('sequence/duration','garbage')))
        changed_tail=self.load(changed(self.wire,mutate('sequence/duration','120')))
        self.assertEqual(changed_tail['omittedItems'],{'xml-sequence-tail':1})
        def tail_with_origin(root):
            root.find('sequence/duration').text='120'
            root.find('sequence/timecode/frame').text='30'
            root.find('sequence/timecode/string').text='00:00:01:00'
        with self.assertRaisesRegex(ValueError,exchange.SEQUENCE_LENGTH_ERROR):
            self.load(changed(self.wire,tail_with_origin))

    def test_validated_origin_cannot_be_removed_or_changed(self):
        p=fixture();p['aafTimecode']={'fps':30,'startFrame':1}
        wire=exchange.export_xml(p,read_asset)['xml']
        for replacement in (None,{'fps':30,'startFrame':2},{'fps':30,'startFrame':True}):
            def validate(raw):
                raw.pop('aafTimecode')
                if replacement is not None:raw['aafTimecode']=replacement
                return raw
            with self.subTest(replacement=replacement),self.assertRaisesRegex(ValueError,exchange.SEQUENCE_ORIGIN_ERROR):
                self.load(wire,validate)
        for bad in ({'fps':25,'startFrame':1},{'fps':30,'startFrame':True},
                    {'fps':30,'startFrame':0},{'fps':30,'startFrame':86400*30-1}):
            with self.subTest(bad=bad),self.assertRaisesRegex(ValueError,exchange.SEQUENCE_ORIGIN_ERROR):
                exchange.export_xml({**fixture(),'aafTimecode':bad},read_asset)

    def test_other_native_exchange_scope_cannot_reset_existing_origin(self):
        import server
        assets=metadata(30);raw=spec(30,30)
        # Real ordinary validator with explicit synthetic metadata, no I/O;
        # patch only native asset lookup, not the exchange-project gate.
        with patch.object(server,'read_asset',side_effect=assets.__getitem__):
            self.assertEqual(server.exchange_project(raw,preserve_ndf_origin=True)['aafTimecode'],raw['aafTimecode'])
            with self.assertRaisesRegex(ValueError,exchange.ORIGIN_EXPORT_OTHER_ERROR):
                server.exchange_project(raw)
            for form in ('edl','fcpxml','fcpxml-with-wav','otio'):
                with self.subTest(form=form),self.assertRaisesRegex(ValueError,exchange.ORIGIN_EXPORT_OTHER_ERROR):
                    server.run_exchange_export(form,raw)

    def test_existing_mcp_approval_remains_zero_origin(self):
        asset={'id':'owned','name':RELINK.name,'type':'video','duration':1.,'width':1280,'height':720,'hasAudio':True}
        project={'width':1280,'height':720,'fps':30,'tracks':[dict(id='v1',type='visual',name='Video')],
                 'assets':[dict(id='owned')],'clips':[dict(id='c',kind='video',assetId='owned',
                    trackId='v1',start=0.,sourceIn=1/30,duration=2/30)]}
        projected=_projection(project,'owned',30)
        body=render_relink_xml(projected,asset,30)
        _canonical(body,asset,30)
        with self.assertRaises(ReadFault):
            _projection({**project,'aafTimecode':{'fps':30,'startFrame':30}},'owned',30)
        changed_body=render_relink_xml({**projected,'aafTimecode':{'fps':30,'startFrame':30}},asset,30)
        self.assertNotEqual(body,changed_body)
        with self.assertRaises(ReadFault):_canonical(changed_body,asset,30)


if __name__=='__main__':unittest.main()
