"""Pure independent wire and native roundtrip witnesses; no media or host execution."""
import base64,copy,json,unittest,xml.etree.ElementTree as ET
from unittest.mock import Mock
from qa.test_mlt_elementary_import import calls,payload,enc,ROWS
import mlt_elementary_import as reader
import mlt_elementary_export as writer

def body():
    read,probe,packets,validate=calls()
    project=reader.preview(enc(payload(preview=True)),read,probe,packets,validate)['project']
    return {'profile':reader.PROFILE,'project':project,'mapping':[{'assetId':'chosen-A','resource':'selectedA.mp4'},{'assetId':'chosen-B','resource':'selectedB.mp4'}],'acknowledged':True}

class ElementaryMltExport(unittest.TestCase):
    def test_wire_and_native_roundtrip(self):
        request=body();read,probe,packets,validate=calls();before=copy.deepcopy(request)
        result=writer.export(enc(request),read,probe,packets);self.assertEqual(before,request)
        xml=result['xml'];root=ET.fromstring(xml)
        self.assertEqual(root.tag,'mlt');self.assertFalse(root.attrib)
        self.assertEqual([x.tag for x in root],['profile','producer','producer','playlist'])
        self.assertEqual(root[0].attrib,{'width':'1280','height':'720','progressive':'1','sample_aspect_num':'1','sample_aspect_den':'1','display_aspect_num':'16','display_aspect_den':'9','frame_rate_num':'30','frame_rate_den':'1','colorspace':'709'})
        self.assertEqual([{p.attrib['name']:p.text for p in s} for s in root[1:-1]],[{'resource':'selectedA.mp4','mlt_service':'avformat','length':'12','audio_index':'-1','video_index':'0'},{'resource':'selectedB.mp4','mlt_service':'avformat','length':'18','audio_index':'-1','video_index':'0'}])
        self.assertEqual([(el.tag,el.attrib) for el in root[-1]],[('blank',{'length':'3'}),('entry',{'producer':'source1','in':'2','out':'5'}),('blank',{'length':'3'}),('entry',{'producer':'source2','in':'1','out':'3'}),('entry',{'producer':'source1','in':'7','out':'8'})])
        self.assertEqual((result['cuts'],result['gapCount'],result['frames'],result['sourceCount']),(3,2,15,2))
        self.assertTrue(result['selectedSourceClockVerified']);self.assertFalse(result['originalPathsUsed'] or result['hostVerified'] or result['renderParityVerified'] or result['projectSaved'])
        for bad in ('chosen-A','chosen-B','not-read-owner-registry','privateA','privateB'):self.assertNotIn(bad,xml)
        self.assertEqual(read.call_count,2);self.assertEqual(probe.call_count,2);self.assertEqual(packets.call_count,2)
        returned=reader.preview(enc(payload(xml.encode(),True)),*calls())['project']
        got=[(1 if c['assetId']=='chosen-A' else 2,round(c['start']*30),round((c['start']+c['duration'])*30),round(c['sourceIn']*30),round((c['sourceIn']+c['duration'])*30)) for c in returned['clips']]
        self.assertEqual(got,list(ROWS))
    def test_refuses_shape_and_loss_before_any_registry_read(self):
        mutations=[
         lambda b:b.update(acknowledged=False),lambda b:b.update(extra=1),
         lambda b:b['mapping'][0].update(resource='../private.mp4'),lambda b:b['mapping'][0].update(resource='https://private.mp4'),
         lambda b:b['mapping'][1].update(resource='SELECTEDA.MP4'),lambda b:b['mapping'][0].update(assetId='unknown'),
         lambda b:b['mapping'].pop(),lambda b:b['project'].update(aafTimecode={'fps':30,'startFrame':1}),
         lambda b:b['project'].update(markers=[{}]),lambda b:b['project'].update(exportRange={'in':0}),
         lambda b:b['project']['tracks'][0].update(locked=True),lambda b:b['project']['tracks'][0].update(muted=True),
         lambda b:b['project']['tracks'][0].update(syncRipple=True),lambda b:b['project']['tracks'][0].update(audioGainDb=1),
         lambda b:b['project']['tracks'].append({'id':'v2','type':'visual'}),lambda b:b['project']['assets'].append({'id':'unused'}),
         lambda b:b['project']['clips'][0].update(start=.101),lambda b:b['project']['clips'][0].update(duration=0),
         lambda b:b['project']['clips'][0].update(start=.4),lambda b:b['project']['clips'][0].update(x=.7),
         lambda b:b['project']['clips'][0].update(effects=[]),lambda b:b['project']['clips'][0].update(transition={}),
         lambda b:b['project']['clips'][0].update(kind='audio'),lambda b:b['project'].update(width=3840),
         lambda b:b['project']['clips'][0].update(maskInvert=0),lambda b:b['project']['clips'][1].update(id=b['project']['clips'][0]['id'])]
        for i,change in enumerate(mutations):
            b=body();change(b);read,probe,packets,_=calls()
            with self.subTest(case=i),self.assertRaisesRegex(ValueError,writer.ERROR):writer.export(enc(b),read,probe,packets)
            read.assert_not_called();probe.assert_not_called();packets.assert_not_called()
    def test_registration_clock_source_bounds_and_gate_refuse(self):
        for why in ('audio','suffix','overrun','mismatch','stale'):
            b=body();read,probe,packets,_=calls()
            if why=='suffix':b['mapping'][0]['resource']='other.mov'
            elif why=='overrun':b['project']['clips'][0]['sourceIn']=11/30
            elif why=='audio':
                orig=probe.side_effect;probe.side_effect=lambda p:{'streams':orig(p)['streams']+[{'codec_type':'audio'}]}
            elif why=='mismatch':
                orig=packets.side_effect;packets.side_effect=lambda p:orig(p).replace(b'1000,1000',b'1001,1000',1)
            else:
                orig=read.side_effect;read.side_effect=lambda aid:({'id':'wrong'},orig(aid)[1])
            with self.subTest(why=why),self.assertRaisesRegex(ValueError,writer.ERROR):writer.export(enc(b),read,probe,packets)
        b=body();self.assertTrue(reader._SCAN.acquire(blocking=False))
        try:
            read,probe,packets,_=calls()
            with self.assertRaisesRegex(ValueError,writer.ERROR):writer.export(enc(b),read,probe,packets)
            read.assert_not_called()
        finally:reader._SCAN.release()
    def test_route_and_ui_explicit_contract(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1];src=(root/'server.py').read_text();ui=(root/'static/exchange.js').read_text()
        route=src.split("if self.path=='/api/exchange/mlt-elementary/export':",1)[1].split("if self.path=='/api/exchange/mlt-elementary/inspect':",1)[0]
        self.assertIn('writer.export(self.data(writer.MAX_REQUEST),read_asset',route);self.assertNotIn('validate(',route);self.assertNotIn('write_json',route)
        self.assertIn('mlt.stream_probe(path,FFPROBE,deadline)',route);self.assertIn('mlt.packet_probe(path,FFPROBE,deadline)',route)
        section=ui.split('const mltExport=',1)[1].split('const premiere=',1)[0]
        for phrase in ('window.prompt','window.confirm','acknowledged:true','!current()','picture-cuts.mlt','hostVerified!==false'):self.assertIn(phrase,section)
        self.assertNotIn('/api/save',section)
if __name__=='__main__':unittest.main()
