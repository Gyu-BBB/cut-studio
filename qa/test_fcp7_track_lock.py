"""Pure independent xmeml lock fixture and ordinary native JSON validation."""
import copy
import json
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import Mock

import exchange
from qa.test_exchange import fixture,read_asset,FILES
from qa.test_fcp7_sequence_origin import metadata

# Independently authored Apple xmeml shape, not the native writer's result.
WIRE='''<xmeml version="5"><sequence id="external"><name>Locks</name><duration>14</duration><rate><timebase>25</timebase><ntsc>FALSE</ntsc></rate>
<timecode><rate><timebase>25</timebase><ntsc>FALSE</ntsc></rate><string>01:00:54:07</string><frame>91357</frame><displayformat>NDF</displayformat></timecode>
<media><video><format><samplecharacteristics><width>1280</width><height>720</height></samplecharacteristics></format>
<track><name>Picture</name><enabled>TRUE</enabled><locked>TRUE</locked><clipitem><name>picture.mp4</name><start>3</start><end>8</end><in>2</in><out>7</out><file><name>picture.mp4</name><pathurl>file:///NEVER-OPEN-XML-SOURCE/picture.mp4</pathurl></file></clipitem></track></video>
<audio><track><name>Sound</name><enabled>FALSE</enabled><locked>FALSE</locked><clipitem><name>silent.wav</name><start>10</start><end>14</end><in>1</in><out>5</out><file><name>silent.wav</name><pathurl>file:///NEVER-OPEN-XML-SOURCE/silent.wav</pathurl></file></clipitem></track></audio></media>
<marker><name>Cut marker</name><in>3</in><out>-1</out></marker></sequence></xmeml>'''


def change(wire,fn):
    root=ET.fromstring(wire);fn(root);return ET.tostring(root,encoding='unicode')


def native(fps=25):
    from server import validate
    records=metadata(fps)
    return records,lambda raw:validate(raw,isolated_assets=records)


class TrackLockQA(unittest.TestCase):
    def test_independent_native_json_roundtrip_nonzero_origin(self):
        records,validate=native()
        imported=exchange.import_xml({'xml':WIRE,'assetIds':['v','a']},records.__getitem__,validate)
        self.assertEqual(imported['omittedItems'],{})
        p=imported['project'];self.assertEqual(p['aafTimecode'],{'fps':25,'startFrame':91357})
        self.assertEqual({t['name']:(t['locked'],t['muted']) for t in p['tracks']},{'Picture':(True,False),'Sound':(False,True)})
        self.assertEqual({c['assetId']:tuple(round(c[k]*25) for k in ('start','duration','sourceIn')) for c in p['clips']},{'v':(3,5,2),'a':(10,4,1)})
        self.assertEqual([(m['name'],round(m['time']*25)) for m in p['markers']],[('Cut marker',3)])
        reopened=validate(json.loads(json.dumps(p)));self.assertEqual(reopened,p)
        wire=exchange.export_xml(reopened,records.__getitem__);self.assertEqual(wire['omittedItems'],{})
        out=ET.fromstring(wire['xml']);self.assertEqual(out.findtext('sequence/media/video/track/locked'),'TRUE');self.assertEqual(out.findtext('sequence/media/audio/track/locked'),'FALSE')
        again=exchange.import_xml({'xml':wire['xml'],'assetIds':['v','a']},records.__getitem__,validate)['project']
        self.assertEqual({t['name']:(t['locked'],t['muted']) for t in again['tracks']},{'Picture':(True,False),'Sound':(False,True)})
        self.assertEqual(again['aafTimecode'],p['aafTimecode'])

    def test_absent_default_and_ambiguous_before_registry(self):
        records,validate=native()
        p='sequence/media/video/track'
        no_lock=change(WIRE,lambda root:root.find(p).remove(root.find(p+'/locked')))
        back=exchange.import_xml({'xml':no_lock,'assetIds':['v','a']},records.__getitem__,validate)['project']
        self.assertIs(next(t for t in back['tracks'] if t['name']=='Picture')['locked'],False)
        def nested(root):
            track=root.find(p);lock=track.find('locked');track.remove(lock)
            ET.SubElement(track,'unknown').append(lock)
        def nested_extra(root):
            ET.SubElement(ET.SubElement(root.find(p+'/clipitem/file'),'track'),'locked').text='TRUE'
        for alter in (nested,nested_extra,lambda root:ET.SubElement(root.find(p),'locked'),lambda root:setattr(root.find(p+'/locked'),'text','NO'),
                      lambda root:root.find(p+'/locked').set('meaning','TRUE'),lambda root:ET.SubElement(root.find(p+'/locked'),'unknown'),
                      lambda root:setattr(root.find(p+'/locked'),'text',''),lambda root:setattr(root.find(p+'/locked'),'text','falſe'),
                      lambda root:setattr(root.find(p+'/locked'),'tag','{urn:unknown}locked'),lambda root:setattr(root.find(p+'/locked'),'tag','LOCKED'),
                      lambda root:setattr(root.find(p+'/locked'),'tail','unexpected')):
            reader=Mock(side_effect=AssertionError('registry must not be reached'))
            with self.assertRaisesRegex(ValueError,exchange.TRACK_LOCK_ERROR):
                exchange.import_xml({'xml':change(WIRE,alter),'assetIds':['v','a']},reader,validate)
            reader.assert_not_called()

    def test_folded_source_audio_matches_inherited_picture_lock(self):
        raw=fixture();raw['tracks'][0]['locked']=True;before=copy.deepcopy(raw)
        wire=exchange.export_xml(raw,read_asset)['xml'];self.assertEqual(raw,before)
        out=ET.fromstring(wire)
        audio=next(t for t in out.findall('sequence/media/audio/track') if t.findtext('name').endswith('Source audio'))
        self.assertEqual(audio.findtext('locked'),'TRUE')
        req={'xml':wire,'assetIds':['cam1','photo','sound','plain']}
        folded=exchange.import_xml(req,read_asset,lambda p:p)
        self.assertEqual(folded['omittedItems'],{});self.assertTrue(next(t for t in folded['project']['tracks'] if t['name']=='Bottom')['locked'])
        audio.find('locked').text='FALSE';conflict=ET.tostring(out,encoding='unicode')
        with self.assertRaisesRegex(ValueError,exchange.TRACK_LOCK_ERROR):exchange.import_xml({**req,'xml':conflict},read_asset,lambda p:p)
        # In separate-linked mode audio has its own editable track, so differing
        # lock flags are representable; no change to existing peer relationship.
        from server import validate
        validated=exchange.import_xml({**req,'xml':conflict,'preserveLinkedAudio':True},read_asset,lambda p:validate(p,isolated_assets=FILES))['project']
        linked=next(c for c in validated['clips'] if c.get('audioFromVideo'))
        picture=next(c for c in validated['clips'] if c['id']==linked['avPeerId'])
        locks={t['id']:t['locked'] for t in validated['tracks']}
        self.assertTrue(locks[picture['trackId']]);self.assertFalse(locks[linked['trackId']]);self.assertEqual(picture['avPeerId'],linked['id'])

    def test_unretained_lock_and_normalizer_loss_are_refused(self):
        records,validate=native()
        def empty(root):
            t=ET.SubElement(root.find('sequence/media/video'),'track');ET.SubElement(t,'locked').text='TRUE'
        with self.assertRaisesRegex(ValueError,exchange.TRACK_LOCK_ERROR):exchange.import_xml({'xml':change(WIRE,empty),'assetIds':['v','a']},records.__getitem__,validate)
        def lose(p):
            result=validate(p);next(t for t in result['tracks'] if t['name']=='Picture')['locked']=False;return result
        with self.assertRaisesRegex(ValueError,exchange.TRACK_LOCK_ERROR):exchange.import_xml({'xml':WIRE,'assetIds':['v','a']},records.__getitem__,lose)
        raw=fixture();raw['tracks'].append({'id':'empty','type':'visual','name':'Empty','locked':True})
        with self.assertRaisesRegex(ValueError,exchange.TRACK_LOCK_ERROR):exchange.export_xml(raw,read_asset)
        raw['tracks'].pop();raw['tracks'][0]['locked']='TRUE'
        with self.assertRaisesRegex(ValueError,exchange.TRACK_LOCK_ERROR):exchange.export_xml(raw,read_asset)


if __name__=='__main__':unittest.main()
